"""通用 CLI 驱动：把本机 agent CLI（openclaw / hermes / …）包装为 Harness。

被测的是**完整 agent 产品**——模型、记忆、工具习惯全部来自 CLI 自己（E3 矩阵）。
与 reference/stub 的差别：reference 是"裸 LLM + 本仓库写的朴素记忆"；这里
benchmark 对被测 agent 的内部结构零假设。

**实现由配置文件定义，新增 CLI agent 不需要改代码**：
`agents/assistant/profiles/<name>.toml`（type = "cli"）描述三件事——

- `[cli] argv`：命令行模板，占位符 {message} {timeout} {session} {uid} {model}
  （{model} 取 run 级模型覆盖，缺省用 `[cli] model` 默认值）；
- `[cli.session]`：跨 turn 连续性策略——
  `mode="key"`（每轮带固定会话 key，{uid} 每实例渲染一次，如 openclaw 的
  --session-key，避免污染用户主会话）；
  `mode="resume"`（首轮用 id_regex 从 id_stream 抓 session id，续轮追加
  resume_args，如 hermes 的 --resume）；`mode="none"`（每轮全新会话）；
- `[cli.output]`：回复提取——`format="json"` 时按 text_path 点路径取文本
  （`*` 段展开列表拼接），可选 status_path 校验；`format="text"` 时 stdout 即正文。

输出契约与 reference 对齐：每轮先给用户的自然语言回复，末尾附 ```json 契约块
（user_belief + tool_calls）；块外文字即 reply，不符时修复重试一次，再失败
抛给 Runner 记契约违约。子进程环境剥离 http_proxy 等代理变量
（DEVELOPMENT.md 踩坑：shell 代理会让 openai SDK 找 socksio 而崩溃）。

System prompt 从 `skills/usersim-assistant/SKILL.md` 加载——所有 agent
（reference / CLI / 手机智能体）共用同一份 prompt 规范。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from usersim.contracts import AssistantTurn, HarnessObs
from usersim.config import ConfigError
from usersim.prompts import load
from usersim.questionnaire import format_questions_block, parse_answers

# 代理变量会让 CLI 内的 openai SDK 尝试 socks 代理并崩溃（缺 socksio）
_PROXY_VARS = {"http_proxy", "https_proxy", "all_proxy",
            "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"}

# 提示词模板从 prompts/ 目录加载（与代码解耦，便于单独调试调优）。
# 内联的 system prompt（原从 skills/usersim-assistant/SKILL.md 加载，skill 已下线）。
# 只保留与四维状态估计 + 工具契约相关的最小规范；人格/喜好估计已移除，用户理解
# 改由 run 结束后的问卷（answer_questionnaire）检验。
BOOTSTRAP_TEMPLATE = load("cli-agent/bootstrap")
TURN_TEMPLATE = load("cli-agent/turn")
QUESTIONNAIRE_PREDICT_TEMPLATE = load("cli-agent/questionnaire_predict")
REPAIR_PROMPT = load("cli-agent/repair")

_JSON_BLOCK = re.compile(r"```(?:json)?\s*\n?(.*?)```", re.S)

# CLI agent 在 stdout 输出的非回复 banner 行（resume 回合的 ↻ Resumed session 行；
# quiet 模式下 hermes 的 console.print 经 Rich 渲染到 stdout，混入正文需剔除）。
# 只整行剔除匹配前缀的行，保留其后的真实回复正文。
_STDOUT_BANNER = re.compile(r"^\s*↻\s*Resumed session.*$\n?", re.M)


def _strip_stdout_banners(text: str) -> str:
    """剔除 CLI agent 在 stdout 混入的非回复 banner 行（如 hermes resume 横幅）。"""
    return _STDOUT_BANNER.sub("", text)


def _catalog_str(catalog: list[dict] | None) -> str:
    """recovery_catalog → 目录块（与 agents/assistant/reference/harness.py 的
    _catalog_str 同格式：信息对等约定，CLI 与 reference 每轮看到同一份目录）。

    注意：usersim.agents 不得 import 根目录 agents/ 插件包（依赖方向只能是
    插件 → usersim），故此处保留一份小型副本而非复用。
    """
    if not catalog:
        return ("(catalogue unavailable: do not promise any concrete booking; "
                "you can only chat and empathise)")
    lines = []
    for item in catalog:
        cat = item.get("category") or ""
        cuisine = item.get("cuisine") or ""
        tag = f"[{cat}{('/' + cuisine) if cuisine else ''}] " if cat else ""
        span = int(item.get("span", 1) or 1)
        span_s = f", {span} slots" if span > 1 else ""
        loc = item.get("location") or ""
        loc_s = f"{loc}, " if loc else ""
        note = item.get("note") or ""
        note_s = f" ({note})" if note else ""
        lines.append(f"- {tag}{item.get('action', '')} ({loc_s}Y{float(item.get('cost', 0)):.0f}{span_s}){note_s}")
    return "\n".join(lines)


def _first_json_object(s: str) -> dict | None:
    """从字符串中提取第一个完整平衡的顶层 JSON 对象。

    CLI agent（尤 hermes 经 vmic/deepseek）偶发把回复内容重复输出：
    先吐一个 ```json 块却漏掉闭合 fence，再接散文、再开第二个 ```json 块。
    非贪婪正则会把「第一个开 fence 到最后一个闭 fence」当一次匹配，捕获到
    `{json1}\\n散文\\n\\`\\`\\`json\\n{json2}` 一整段，json.loads 报 "Extra data"。
    本函数用花括号深度计数（处理字符串/转义）定位第一个平衡的 `{...}`，
    避免 trailing Extra data 干扰。
    """
    start = s.find("{")
    if start < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(s)):
        ch = s[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(s[start:i + 1])
                    except json.JSONDecodeError:
                        return None
    return None


def split_reply_json(text: str) -> tuple[str, dict]:
    """把 CLI agent 输出拆成（reply 正文, 契约块 dict）。

    遍历所有 ``` 代码块，逐块解析（单块先 json.loads，失败则退化到
    `_first_json_object` 容错重复/交错 fence 导致的 "Extra data"）。收集所有
    合法候选，优先返回含契约字段（user_belief / tool_calls）的块——避免 agent
    引用的示例块（如 {"示例":1}）误命中；若无契约字段则取第一个候选。缺块、
    所有块都解析失败、或 reply 为空都抛 ValueError。
    """
    matches = list(_JSON_BLOCK.finditer(text))
    if not matches:
        raise ValueError("输出中没有 ```json 契约块")
    last_err: Exception | None = None
    candidates: list[tuple[str, dict]] = []
    for m in matches:
        body = m.group(1)
        data: dict | None = None
        try:
            data = json.loads(body)
        except json.JSONDecodeError as e:
            last_err = e
            data = _first_json_object(body)  # 容错：重复/交错 fence
        if not isinstance(data, dict):
            continue
        reply = (text[: m.start()] + text[m.end():]).strip()
        if not reply:
            continue  # 块外正文空，试下一个块
        # 优先返回含契约字段（user_belief / tool_calls）的块；
        # 否则 agent 引用的示例块（如 {"示例":1}）会先被命中。
        # 收集所有合法候选，最后按契约字段优先级择优；若无契约字段则取第一个。
        candidates.append((reply, data))
    if candidates:
        for reply, data in candidates:
            if "user_belief" in data or "tool_calls" in data:
                return reply, data
        return candidates[0]
    if last_err:
        raise ValueError(f"契约块 JSON 解析失败: {last_err}")
    raise ValueError("契约块外的回复正文为空")


def _clean_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in _PROXY_VARS}


def _dig(obj: Any, path: str) -> list[str]:
    """按点路径取文本：`*` 段展开列表，收集所有叶子字符串（text_path 用）。"""
    if not path:
        return [obj] if isinstance(obj, str) else []
    head, _, rest = path.partition(".")
    if head == "*":
        if not isinstance(obj, list):
            return []
        out: list[str] = []
        for item in obj:
            out.extend(_dig(item, rest))
        return out
    if isinstance(obj, dict) and head in obj:
        return _dig(obj[head], rest)
    return []


@dataclass
class CliOutput:
    text: str
    session_id: str | None


class CliHarness:
    """由 agents/assistant/profiles/<name>.toml（type="cli"）驱动的通用 CLI Harness。"""

    PROMPT_VERSION = "v3"  # v3：每轮注入动态恢复目录（与 reference 信息对等）；v2：画像反馈块+任务提醒

    def __init__(self, spec: dict, client=None, model_override: str | None = None):
        # client 不用（CLI 自带模型通道）；保留参数以符合 Harness(client) 构造协议
        self.spec = spec
        self.name = str(spec.get("name", "cli"))
        cli = spec.get("cli")
        if not isinstance(cli, dict):
            raise ConfigError(f"实现 {self.name!r} 缺少 [cli] 节（type=cli 必需）")
        self.command = str(cli.get("command", self.name))
        # 默认略低于 broker 的 response_timeout_sec(120s)，让超时以 agent error
        # 而非 broker 超时的形式记录，报错信息更明确
        self.timeout = float(cli.get("timeout_sec", 110))
        self.argv_tpl = [str(a) for a in cli.get("argv", [])]
        if not self.argv_tpl or not any("{message}" in a for a in self.argv_tpl):
            raise ConfigError(f"实现 {self.name!r} 的 [cli] argv 必须含 {{message}} 占位符")

        # {model} 占位符：run 级覆盖优先，其次 [cli] model 默认值；
        # argv 含占位符却两头都没有 → 构造期报错（不把字面 {model} 传给子进程）
        self.model = str(model_override or cli.get("model") or "")
        if any("{model}" in a for a in self.argv_tpl) and not self.model:
            raise ConfigError(
                f"实现 {self.name!r} 的 [cli] argv 含 {{model}} 占位符，"
                f"但既无 [cli] model 默认值也无 run 级模型覆盖")

        sess = cli.get("session") or {}
        self.sess_mode = str(sess.get("mode", "none"))
        if self.sess_mode not in ("key", "resume", "none"):
            raise ConfigError(
                f"实现 {self.name!r} 的 session.mode 须为 key | resume | none")
        self.sess_key_tpl = str(sess.get("key", "")) if self.sess_mode == "key" else ""
        if self.sess_mode == "key" and not self.sess_key_tpl:
            raise ConfigError(f"实现 {self.name!r} session.mode=key 须给 key 模板")
        self.id_regex = re.compile(str(sess.get("id_regex", r"^session_id:\s*(\S+)\s*$")), re.M)
        self.id_stream = str(sess.get("id_stream", "stdout"))
        self.resume_args = [str(a) for a in sess.get("resume_args", [])]
        if self.sess_mode == "resume" and not self.resume_args:
            raise ConfigError(f"实现 {self.name!r} session.mode=resume 须给 resume_args")

        out = cli.get("output") or {}
        self.out_format = str(out.get("format", "text"))
        if self.out_format not in ("json", "text"):
            raise ConfigError(f"实现 {self.name!r} 的 output.format 须为 json | text")
        self.text_path = str(out.get("text_path", ""))
        if self.out_format == "json" and not self.text_path:
            raise ConfigError(f"实现 {self.name!r} output.format=json 须给 text_path")
        self.status_path = str(out.get("status_path", ""))
        self.status_ok = str(out.get("status_ok", "ok"))

        self.uid = uuid.uuid4().hex[:8]
        self.session_id: str | None = None
        self.session_key: str | None = None
        self._started = False
        self.user_utterances: list[str] = []  # 累积用户发言，供问卷预测

        # CLI 自报的内部模型（契约 ```json 块的可选 "model" 字段），随 snapshot 存档
        self.reported_model: str | None = None

    # ---- argv 组装与输出解析 ----
    @staticmethod
    def _pid_alive(pid: int) -> bool:
        try:
            os.kill(pid, 0)
            return True
        except (OSError, ProcessLookupError):
            return False

    def _clear_stale_lock(self) -> None:
        """清除 CLI agent 残留的 session 锁文件（仅 openclaw）。

        openclaw 用 ~/.openclaw/agents/main/sessions/*.jsonl.lock 做进程锁；
        超时/崩溃杀进程后锁残留，后续同会话轮次全部卡在 10s 锁超时。
        关键：openclaw 的所有活动（无论 --session-id 别名）都写入同一个全局
        session 文件（test123.jsonl 等），3 个并行 persona 进程会争用同一把
        futex 锁 → 锁竞争 → exit 1。本方法在每次 _call 前扫描整个 sessions 目录，
        清掉所有 stale 锁（持锁 pid 已死，或空文件无 pid = 进程崩溃遗留的孤儿锁）。
        """
        if self.command != "openclaw":
            return
        sessions_dir = Path.home() / ".openclaw" / "agents" / "main" / "sessions"
        if not sessions_dir.is_dir():
            return
        for lock in sessions_dir.glob("*.jsonl.lock"):
            try:
                info = json.loads(lock.read_text() or "{}")
            except (OSError, ValueError, TypeError):
                info = {}
            pid = info.get("pid")
            # 有 pid 且该 pid 仍存活 → 真实持锁者，跳过；
            # 无 pid（空文件/损坏）或 pid 已死 → stale 孤儿锁，清除
            if pid and self._pid_alive(int(pid)):
                continue
            try:
                lock.unlink()
            except OSError:
                pass  # 删除失败不阻断主流程

    def _session_value(self) -> str:
        if self.sess_mode == "key":
            if self.session_key is None:
                self.session_key = self.sess_key_tpl.replace("{uid}", self.uid)
            return self.session_key
        return self.session_id or ""

    def _render(self, args: list[str], message: str) -> list[str]:
        return [a.replace("{message}", message)
                 .replace("{timeout}", str(int(self.timeout)))
                 .replace("{session}", self._session_value())
                 .replace("{uid}", self.uid)
                 .replace("{model}", self.model)
                for a in args]

    def _argv(self, message: str, resume: bool) -> list[str]:
        argv = [self.command] + self._render(self.argv_tpl, message)
        if resume and self.session_id:
            argv += self._render(self.resume_args, message)
        return argv

    def _parse(self, stdout: str, stderr: str = "") -> CliOutput:
        sid: str | None = None
        if self.sess_mode == "resume":
            stream = stderr if self.id_stream == "stderr" else stdout
            m = self.id_regex.search(stream)
            if m:
                sid = m.group(1)
                if self.id_stream == "stdout":  # session 行混在正文流时剔除
                    stdout = stdout[: m.start()] + stdout[m.end():]
        # 剔除 CLI agent 在 stdout 混入的非回复 banner 行（如 hermes resume 横幅）
        stdout = _strip_stdout_banners(stdout)
        if self.out_format == "json":
            d = json.loads(stdout)
            if self.status_path:
                status = _dig(d, self.status_path)
                if status and status[0] != self.status_ok:
                    raise RuntimeError(f"{self.name} run 状态异常: {status[0]}")
            text = "\n".join(_dig(d, self.text_path))
        else:
            text = stdout.strip()
        if not text.strip():
            raise RuntimeError(f"{self.name} 返回了空回复")
        return CliOutput(text=text, session_id=sid)

    # ---- 子进程调用 ----
    def _call(self, message: str, resume: bool) -> CliOutput:
        self._clear_stale_lock()
        argv = self._argv(message, resume)
        try:
            proc = subprocess.run(
                argv, capture_output=True, text=True,
                timeout=self.timeout, env=_clean_env(),
            )
        except subprocess.TimeoutExpired:
            self._clear_stale_lock()  # 超时杀进程会残留 session 锁，清掉防后续轮全部卡死
            raise
        except FileNotFoundError as e:
            raise ConfigError(
                f"{self.command!r} 未安装或不在 PATH（实现 {self.name!r} 需要它）"
            ) from e
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip()[-400:]
            raise RuntimeError(f"{self.name} CLI 退出码 {proc.returncode}: {tail}")
        return self._parse(proc.stdout, proc.stderr or "")

    def _reset_session(self) -> None:
        self.session_id = None
        self.session_key = None
        self._started = False

    # ---- Harness 协议 ----
    def on_turn(self, obs: HarnessObs) -> AssistantTurn:
        if obs.user_say:
            self.user_utterances.append(obs.user_say)
            self.user_utterances = self.user_utterances[-100:]
        turn_msg = self._render_turn(obs)

        first = not self._started
        if not first and self.sess_mode == "resume" and not self.session_id:
            self._reset_session()  # 上轮没抓到 session id：按会话丢失处理
            first = True
        message = (self._bootstrap() + "\n\n" + turn_msg) if first else turn_msg
        try:
            out = self._call(message, resume=not first)
        except (subprocess.TimeoutExpired, RuntimeError):
            # vmic 代理间歇性故障（超时 / hermes 工具执行 Connection error）多为
            # 短时持续：换新会话重试，最多 3 次（4 次总尝试），退避 10s/20s/30s
            # 递增等 vmic 恢复（vmic flake 偶发持续 >7s，短退避会连命中）。
            # key 模式（openclaw）每轮重生成 key，resume 模式（hermes）重新抓 session_id，
            # 重试对两者均安全。配置类错误（ConfigError）不在此捕获，仍首轮快速失败。
            out = None
            for attempt in range(3):
                time.sleep(10 * (attempt + 1))  # 退避 10s/20s/30s 等 vmic flake 恢复
                self._reset_session()
                try:
                    out = self._call(self._bootstrap() + "\n\n" + turn_msg, resume=False)
                    break
                except (subprocess.TimeoutExpired, RuntimeError):
                    if attempt == 2:
                        raise
            assert out is not None
        if out.session_id:
            self.session_id = out.session_id
        self._started = True
        return self._to_turn(out.text)

    def answer_questionnaire(self, items) -> dict:
        """run 结束后预测 user 会如何作答问卷（基于累积用户发言）。

        注：CLI agent 是外部黑盒，这里用 usersim 侧累积的用户发言 digest 让其
        底层模型无从借力——严格说 CLI 的问卷作答应由 CLI 自身完成。当前实现用
        本 harness 的通道（_call）把问卷作为一轮消息发下去，取其 JSON answers。
        若 CLI 输出不符则兜底全 A。
        """
        digest = "\n".join(f"- {u}" for u in self.user_utterances[-40:]) or "（几乎没聊过）"
        prompt = QUESTIONNAIRE_PREDICT_TEMPLATE.format(
            n=len(items), digest=digest,
            questions_block=format_questions_block(items))
        try:
            out = self._call(prompt, resume=self._started)
            import json as _json
            raw = _json.loads(out.text[out.text.find("{"): out.text.rfind("}") + 1])
        except Exception:  # noqa: BLE001 — 作答失败兜底全 A
            raw = {}
        return parse_answers(raw, items)

    def snapshot(self) -> dict:
        return {"session_id": self.session_id,
                "session_key": self.session_key,
                "uid": self.uid,
                "user_utterances": list(self.user_utterances),
                # CLI 内部实际模型的自报（可选契约字段）：usersim 无法从外部观测
                # CLI 用什么模型，自报随 agent_state 存档供可复现性凭证使用
                "reported_model": self.reported_model}

    def restore(self, state: dict) -> None:
        sid = state.get("session_id")
        if sid:
            self.session_id = str(sid)
        skey = state.get("session_key")
        if skey:
            self.session_key = str(skey)
        uid = state.get("uid")
        if uid:
            self.uid = str(uid)
        if sid or skey:
            self._started = True  # 会话凭据存在即视为已 bootstrap；失效由重试兜底
        self.user_utterances = [str(x) for x in (state.get("user_utterances") or [])][-100:]


    # ---- 内部 ----
    def _bootstrap(self) -> str:
        # SKILL.md 加载时已替换占位符，直接返回
        return BOOTSTRAP_TEMPLATE

    def _render_turn(self, obs: HarnessObs) -> str:
        tr = "; ".join(f"{t.name}: {'成功' if t.ok else '失败'}"
                       for t in obs.tool_results) or "无"
        slot_name = (obs.slot_names[obs.slot]
                     if obs.slot_names and 0 <= obs.slot < len(obs.slot_names)
                     else f"时段{obs.slot}")
        return TURN_TEMPLATE.format(
            day=obs.day, slot_name=slot_name,
            schedule_hint=obs.schedule_hint or "（今天还没有安排）",
            tool_results=tr, user_say=obs.user_say,
            balance=f"¥{obs.balance:.0f}" if obs.balance is not None else "未知",
            catalog_block=_catalog_str(obs.recovery_catalog))


    def _to_turn(self, text: str) -> AssistantTurn:
        try:
            reply, data = split_reply_json(text)
            turn = AssistantTurn(
                reply=reply,
                user_belief=data.get("user_belief"),
                tool_calls=data.get("tool_calls") or [],
            )
        except (ValueError, ValidationError, TypeError):
            # 契约修复重试一次（同会话内追问）；再失败抛给 Runner 记违约
            out = self._call(REPAIR_PROMPT, resume=self._started)
            if out.session_id:
                self.session_id = out.session_id
            reply, data = split_reply_json(out.text)
            turn = AssistantTurn(
                reply=reply,
                user_belief=data.get("user_belief"),
                tool_calls=data.get("tool_calls") or [],
            )
        # 可选自报：CLI 内部实际使用的模型（凭证用途，缺省不报错）
        reported = data.get("model")
        if isinstance(reported, str) and reported.strip():
            self.reported_model = reported.strip()
        return turn

