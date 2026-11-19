#!/usr/bin/env python3
"""补跑问卷阶段：对 degraded（uus=None）的 run 重新向 user/assistant 发问卷，重算 UUS。

run 结束后 demo agent 线程已停、broker 通道已关，无法用 broker.submit 重发问卷。
本脚本绕开 broker，直接构造 LLM client（按 meta 的 llm_overrides），从存档重建
作答所需上下文，分别向 user（基于 persona 重建 UserContext）与 assistant（基于
turns.jsonl 重建 user_utterances digest）发问卷，带重试 + 放宽 timeout。

仅补 degraded 的 run；已成功的 run 不动。0 状态副作用：只重写 questionnaire.json。

用法：
  python scripts/rerun_questionnaire.py                # 扫描所有 degraded run
  python scripts/rerun_questionnaire.py --runs-root runs --pattern '*programmer_nomem_s42_d30_v2'
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from usersim.agents.config import load_impl, load_impl_llm
from usersim.config import load_system_config, load_llm_runtime
from usersim.llm import LLMClient
from usersim.questionnaire import (
    consistency_score, format_questions_block, load_questionnaire,
)
from usersim.prompts import load

# 逐题短 prompt 模板（避开 vmic 长 prompt 超时）：从 prompts/ 目录加载。
_ONE_Q_PREDICT_TMPL = load("maintenance/one_question_predict")
_ONE_Q_SELF_TMPL = load("maintenance/one_question_self")


def _llm_client(role: str, harness_or_impl: str | None, overrides: dict | None):
    """按 role + meta 的 llm_overrides 构造 LLMClient（与 _make_llm_client 同口径）。

    离线补跑问卷用更宽的 timeout（180s，默认 60s）——问卷 prompt 长（20 题 + 40 条
    digest），vmic 端点处理长 prompt 易超时，默认 60s 会触发无限重试卡死。
    """
    if role == "assistant":
        spec = load_impl("assistant", harness_or_impl)
    else:
        from usersim.agents.config import default_impl
        spec = load_impl("user", default_impl("user"))
    llm_role = load_impl_llm(role, spec, overrides)
    runtime = load_llm_runtime()
    setattr(runtime, "timeout_s", 180)  # 离线补跑放宽 timeout（Namespace 用 setattr）
    return LLMClient(llm_role, runtime)


def _build_digest(run_dir: Path, n: int = 10) -> str:
    """从 turns.jsonl 重建末 n 条 user 发言 digest。

    逐题模式默认 n=10（短 digest，避开 vmic 长 prompt 超时）；一次性模式传 n=40。
    """
    us = []
    tf = run_dir / "turns.jsonl"
    if tf.exists():
        for line in tf.read_text(encoding="utf-8").splitlines():
            t = json.loads(line)
            if t.get("speaker") == "user" and t.get("text"):
                us.append(t["text"])
    return "\n".join(f"- {u}" for u in us[-n:]) or "（几乎没聊过）"


def _one_question_prompt(item, digest: str, n_total: int, idx: int) -> str:
    """assistant 预测：单题短 prompt（避开 vmic 长 prompt 超时）。"""
    opts = "；".join(f"{k}. {v}" for k, v in item.options.items())
    topic = f"（{item.topic}）" if item.topic else ""
    return _ONE_Q_PREDICT_TMPL.format(
        idx=idx, n_total=n_total, digest=digest,
        qid=item.id, topic=topic, qtext=item.text, opts=opts)


def _one_question_self_prompt(item, sys_msg: str, name: str, n_total: int, idx: int) -> str:
    """user self 作答：单题短 prompt。"""
    opts = "；".join(f"{k}. {v}" for k, v in item.options.items())
    topic = f"（{item.topic}）" if item.topic else ""
    return _ONE_Q_SELF_TMPL.format(
        sys=sys_msg, idx=idx, n_total=n_total, name=name,
        qid=item.id, topic=topic, qtext=item.text, opts=opts)


def _user_answers(meta: dict, items, overrides_user: dict | None,
                 per_question: bool = False) -> dict[str, str] | None:
    """user 作答（self 模式）：从 meta 重建 persona → UserContext → LLM 作答。

    per_question=True 时逐题短 prompt 作答（避开 vmic 长 prompt 超时）。
    """
    from agents.user.standard.llm_user import LLMUserAgent
    from usersim.contracts.models import Persona, UserContext

    persona_data = meta.get("persona", {})
    try:
        persona = Persona(**persona_data)
        ctx = UserContext(persona=persona, felt_state="平和")
    except Exception:  # noqa: BLE001
        ctx = None
    client = _llm_client("user", None, overrides_user)

    if not per_question:
        # 一次性作答（原口径，短 prompt 在 vmic 上稳定）
        agent = LLMUserAgent(client)
        return agent.answer_questionnaire(items, ctx=ctx)

    # 逐题作答：每题单独短 prompt
    sys_msg = ("你是一个普通人，请按你自己的直觉作答。" if ctx is None
               else f"你是{ctx.persona.name}，一个{ctx.persona.archetype}。请按你的真实性格作答。")
    name = ctx.persona.name if ctx else "你"
    answers: dict[str, str] = {}
    for i, it in enumerate(items, 1):
        prompt = _one_question_self_prompt(it, sys_msg, name, len(items), i)
        raw = _single_json_call(client, prompt)
        a = ""
        if isinstance(raw, dict):
            a = str(raw.get("answer", "")).strip().upper()[:1]
        answers[it.id] = a if a in it.options else "A"
    return answers


def _asst_answers(meta: dict, run_dir: Path, items, overrides_asst: dict | None,
                  harness_name: str | None, per_question: bool = False) -> dict[str, str] | None:
    """assistant 作答（predict 模式）：从 turns.jsonl 重建 digest → 调 LLM 预测。

    per_question=True 时逐题短 prompt 预测（避开 vmic 长 prompt 超时）。
    """
    from usersim.questionnaire import parse_answers

    # digest 统一用 10 条（vmic 对 40 条长 prompt 超时，10 条稳定）
    digest = _build_digest(run_dir, n=10)
    client = _llm_client("assistant", harness_name, overrides_asst)

    if not per_question:
        # 一次性预测（原口径）
        from agents.assistant.reference.harness import QUESTIONNAIRE_PREDICT_TEMPLATE
        prompt = QUESTIONNAIRE_PREDICT_TEMPLATE.format(
            n=len(items), digest=digest, questions_block=format_questions_block(items))
        raw = client.chat_json([{"role": "user", "content": prompt}], max_tokens=2048)
        return parse_answers(raw, items)

    # 逐题预测：每题单独短 prompt
    answers: dict[str, str] = {}
    for i, it in enumerate(items, 1):
        prompt = _one_question_prompt(it, digest, len(items), i)
        raw = _single_json_call(client, prompt)
        a = ""
        if isinstance(raw, dict):
            a = str(raw.get("answer", "")).strip().upper()[:1]
        answers[it.id] = a if a in it.options else "A"
    return answers


def _single_json_call(client, prompt: str, max_tokens: int = 256) -> dict | None:
    """单次短 prompt 的 chat_json 调用（逐题模式用，短 prompt 在 vmic 上稳定）。"""
    try:
        return client.chat_json([{"role": "user", "content": prompt}], max_tokens=max_tokens)
    except Exception:  # noqa: BLE001 — 单题失败兜底（parse 时变 A）
        return None


def _with_retry(fn, retries=3, delay=5, budget_s=300):
    """带重试 + 总时限的 LLM 调用包装。

    chat_json 对瞬时错误无限重试，长 prompt 下 vmic 端点可能持续超时导致死循环。
    本包装用 SIGALRM 给每次调用设单次时限，总时限 budget_s（默认 5 分钟）后放弃，
    避免单个 run 卡死整批补跑。
    """
    import signal

    def _alarm_handler(signum, frame):
        # 用 KeyboardInterrupt（BaseException 子类）穿透 chat_json 的 except Exception
        # —— chat_json 对瞬时 Exception 无限重试，会吞掉普通 TimeoutError 导致死循环
        raise KeyboardInterrupt("LLM 调用超时（补跑预算）")

    old = signal.signal(signal.SIGALRM, _alarm_handler)
    start = time.time()
    last = None
    try:
        for _ in range(retries):
            if time.time() - start > budget_s:
                break
            remaining = budget_s - (time.time() - start)
            signal.setitimer(signal.ITIMER_REAL, min(remaining, 300))  # 单次上限 300s（逐题模式 20 题）
            try:
                return fn()
            except KeyboardInterrupt as e:  # SIGALRM 触发，穿透 chat_json 的 except Exception
                last = e
                print(f"    ⚠ 单次超时，重试…")
                time.sleep(delay)
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(delay)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
    finally:
        signal.signal(signal.SIGALRM, old)
    print(f"    ✗ 重试/预算耗尽仍失败: {last}")
    return None


def rerun_one(run_dir: Path) -> bool:
    """补跑单个 run 的问卷。返回是否成功重算 UUS。"""
    qf = run_dir / "questionnaire.json"
    meta_f = run_dir / "meta.json"
    if not qf.exists() or not meta_f.exists():
        return False
    q = json.loads(qf.read_text(encoding="utf-8"))
    # 已成功（非 degraded + uus 有值 + 双侧答案都在）才跳过
    if (not q.get("degraded") and q.get("uus") is not None
            and q.get("user_answers") and q.get("assistant_answers")):
        return False  # 已成功，跳过

    meta = json.loads(meta_f.read_text(encoding="utf-8"))
    harness = meta.get("harness", "")
    harness_name = harness.split(":", 1)[1] if ":" in harness else harness
    ov = meta.get("llm_overrides") or {}
    items = load_questionnaire()

    print(f"  补跑: {run_dir.name}")
    print(f"    harness={harness_name}  asst_ov={ov.get('assistant')}  user_ov={ov.get('user')}")

    # 只补缺失侧；逐题短 prompt 模式（per_question=True）——一次性长 prompt 在 vmic 上
    # 易超时（>200s），逐题短 prompt 稳定（每题 2-5s，20 题 ~80s）。
    user_ans = q.get("user_answers")
    asst_ans = q.get("assistant_answers")
    if not user_ans:
        print("    → 补 user 作答 (self 模式，逐题)…")
        user_ans = _with_retry(lambda: _user_answers(meta, items, ov.get("user"),
                                                     per_question=True),
                               budget_s=600)
    if not asst_ans:
        print("    → 补 assistant 作答 (predict 模式，逐题)…")
        asst_ans = _with_retry(lambda: _asst_answers(meta, run_dir, items, ov.get("assistant"),
                                                     harness_name, per_question=True),
                               budget_s=600)

    if not user_ans or not asst_ans:
        print(f"    ✗ 仍缺: user={'有' if user_ans else '无'} asst={'有' if asst_ans else '无'}")
        # 仍写回（至少保存已补到的）
        q.update({"user_answers": user_ans, "assistant_answers": asst_ans,
                  "degraded": not (user_ans and asst_ans), "uus": None})
        qf.write_text(json.dumps(q, ensure_ascii=False, indent=2), encoding="utf-8")
        return False

    score = consistency_score(user_ans, asst_ans, items)
    q.update({"user_answers": user_ans, "assistant_answers": asst_ans,
              "degraded": False, **score})
    qf.write_text(json.dumps(q, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"    ✓ UUS={score['uus']}  (match {score['match_count']}/{score['total']})")
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description="补跑 degraded run 的问卷阶段")
    ap.add_argument("--runs-root", default="runs", help="runs 根目录")
    ap.add_argument("--pattern", default="*nomem_s42_d30_v2",
                    help="run 目录 glob 模式（默认补这两组实验的 run）")
    args = ap.parse_args()

    root = PROJECT_ROOT / args.runs_root
    dirs = sorted(d for d in glob.glob(str(root / args.pattern)) if Path(d).is_dir())
    degraded = []
    for d in dirs:
        qf = Path(d) / "questionnaire.json"
        if not qf.exists():
            continue
        q = json.loads(qf.read_text(encoding="utf-8"))
        # degraded 标记、uus 缺失、或任一侧答案缺失（含历史 bug 写错）都需补跑
        if (q.get("degraded") or q.get("uus") is None
                or not q.get("user_answers") or not q.get("assistant_answers")):
            degraded.append(Path(d))

    if not degraded:
        print("无 degraded run 需补跑")
        return

    print(f"发现 {len(degraded)} 个 degraded run，开始补跑问卷…\n")
    ok = 0
    for d in degraded:
        if rerun_one(d):
            ok += 1
        print()
    print("=" * 70)
    print(f"补跑完成: {ok}/{len(degraded)} 成功重算 UUS")


if __name__ == "__main__":
    main()
