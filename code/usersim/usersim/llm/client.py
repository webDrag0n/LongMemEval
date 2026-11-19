"""LLM 客户端：OpenAI 兼容协议 + JSON 模式 + 重试。

唯一允许联网的包。密钥来自 config/llm.toml（或环境变量覆盖），禁止硬编码。
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

import httpx
from openai import OpenAI

from usersim.config import LLMRole, Namespace

# 永久性错误（重试多少次都不会变，立即抛出，避免实验卡死）：
# 鉴权失败(401)/禁止访问(403)/模型不存在(404)/参数错误(400)/不可处理(422)。
# 瞬时错误（429 限流 / 5xx / 超时 / 网络断开 / 空响应 / JSON 解析失败）走无限重试。
_PERMANENT_STATUS = {400, 401, 403, 404, 422}


def _is_permanent(exc: Exception) -> bool:
    """异常是否为永久性错误——这类错误重试无意义，立即抛出。

    判定优先级：
      1. openai 的状态错误类型（带 status_code 属性）→ 按 status_code 判；
      2. 兜底 getattr(exc, "status_code")（部分代理会把上游状态码挂在异常上）；
      3. APITimeoutError/APIConnectionError 无 status_code → 必为瞬时。
    ValueError（空响应预算耗尽）/ JSONDecodeError 也归为瞬时，由调用方重试。
    """
    code = getattr(exc, "status_code", None)
    if isinstance(code, int):
        return code in _PERMANENT_STATUS
    return False

# reported_models.json 的写锁：user/assistant 两个 demo agent 线程共享同一 run_dir
_REPORTED_LOCK = threading.Lock()

# 进程级 LLM 并发上限（惰性初始化，多 LLMClient 实例共享单例）：
# bench 默认全并发启动 episode，真正打到 provider 的并发由这里按
# llm.toml [runtime].concurrency 限流
_LLM_SEM: threading.BoundedSemaphore | None = None
_LLM_SEM_LOCK = threading.Lock()


def _llm_semaphore() -> threading.BoundedSemaphore:
    global _LLM_SEM
    if _LLM_SEM is None:
        with _LLM_SEM_LOCK:
            if _LLM_SEM is None:
                from usersim.config import load_llm_runtime
                try:
                    limit = int(load_llm_runtime().get("concurrency", 8))
                except Exception:  # noqa: BLE001 — 配置缺失时退回默认
                    limit = 8
                _LLM_SEM = threading.BoundedSemaphore(max(1, limit))
    return _LLM_SEM


class LLMError(Exception):
    pass


# 推理模型族：不接受 max_tokens（改用 max_completion_tokens），不接受 temperature（仅默认 1）。
# OpenAI GPT-5 系列是典型代表。其余模型（deepseek / claude / gemini / glm 等）均兼容旧参数。
_REASONING_PREFIXES = ("gpt-5", "o1", "o3", "o4")


def _is_reasoning_model(model_lower: str) -> bool:
    """模型是否属于推理模型族（需用 max_completion_tokens 且省略 temperature）。

    GPT-5 系列（gpt-5, gpt-5.4-nano, gpt-5.6-luna, gpt-5.6-terra 等）与 o 系列
    推理模型不接受 max_tokens / temperature 参数。
    """
    return any(model_lower.startswith(p) for p in _REASONING_PREFIXES)


def _extract_json(text: str) -> dict:
    """容错提取：优先直接解析，其次抓第一个 {...} 块。"""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise


class LLMClient:
    def __init__(self, role: LLMRole, runtime: Namespace):
        self.role = role
        self.client = OpenAI(
            base_url=role.base_url,
            api_key=role.api_key,
            timeout=float(runtime.get("timeout_s", 60)),
            http_client=httpx.Client(verify=False),
        )
        self.max_retries = int(runtime.get("max_retries", 3))
        # [runtime].log_prompts：调试用完整 prompt 落盘（体积大，默认关）
        self.log_prompts = bool(runtime.get("log_prompts", False))
        self._log_path: Path | None = None
        self._run_dir: Path | None = None
        # provider 实际应答的模型版本（滚动别名如 deepseek-chat 的真实落点），用于溯源
        self.reported_models: set[str] = set()

    def set_log_dir(self, run_dir: Path) -> None:
        """由 Runner 指定 run 目录：reported_models.json 总是落盘（溯源凭证），
        prompt 日志仍仅 log_prompts=true 时写。"""
        self._run_dir = run_dir
        if self.log_prompts:
            self._log_path = run_dir / "prompts.jsonl"

    def _record_reported_model(self, resp) -> None:
        """捕获响应里的实际模型名/指纹，与配置名不同也照记（provider 端漂移不进配置 hash）。"""
        model = getattr(resp, "model", None)
        fingerprint = getattr(resp, "system_fingerprint", None)
        changed = False
        for v in (model, fingerprint):
            if v and v not in self.reported_models:
                self.reported_models.add(v)
                changed = True
        if changed and self._run_dir is not None:
            try:
                path = self._run_dir / "reported_models.json"
                with _REPORTED_LOCK:  # 两个 agent 线程共享该文件，读-改-写需互斥
                    data = {}
                    if path.exists():
                        try:
                            data = json.loads(path.read_text(encoding="utf-8"))
                        except json.JSONDecodeError:
                            data = {}
                    key = f"{getattr(self.role, 'provider', '?')}/{self.role.model}"
                    entry = data.get(key, {"provider": getattr(self.role, "provider", "?"),
                                           "configured_model": self.role.model,
                                           "reported": []})
                    entry["reported"] = sorted(set(entry["reported"]) | self.reported_models)
                    data[key] = entry
                    path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
            except OSError:
                pass  # 溯源落盘失败不阻断 episode

    def _log(self, messages: list[dict], content: str) -> None:
        if not self.log_prompts or self._log_path is None:
            return
        rec = {
            "ts": time.time(),
            "role": getattr(self.role, "provider", "?"),
            "model": self.role.model,
            "messages": messages,
            "response": content,
        }
        with self._log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def chat_json(self, messages: list[dict], max_tokens: int | None = None) -> dict:
        """JSON 模式调用，瞬时错误指数退避无限重试，永久错误立即抛出。

        - 瞬时错误（429 限流 / 5xx / 超时 / 网络断开 / 空响应 / JSON 解析失败）→ 无限重试到成功；
          退避在信号量之外 sleep，不占并发额度，故不会与限流死锁。
        - 永久错误（401/403/404/400/422）→ 立即抛 LLMError（重试无意义，避免实验卡死）。
          抛出后被 harness 的 except 分支接住走 _fallback_turn、或被 Runner 记降级。
        max_retries 配置项不再封顶重试（仅保留字段以兼容旧配置），瞬时错误一律重试到底。

        参数自适应（_build_kwargs）：GPT-5 系列推理模型不接受 max_tokens / temperature，
        改用 max_completion_tokens 且省略 temperature（默认 1）；其余模型走原参数。
        """
        last_err: Exception | None = None
        budget = max_tokens or int(self.role.max_tokens)
        sem = _llm_semaphore()
        attempt = 0
        while True:
            try:
                kwargs = self._build_kwargs(messages, budget)
                with sem:  # 进程级 LLM 并发上限：只圈 HTTP 请求，退避等待不占额度
                    resp = self.client.chat.completions.create(**kwargs)
                content = resp.choices[0].message.content or ""
                if not content.strip():
                    # 推理模型（如 deepseek-v4-flash）会把 max_tokens 预算耗在
                    # reasoning_content 上，content 返回空串——预算翻倍重试（封顶 16k）
                    budget = min(budget * 2, 16384)
                    raise ValueError(f"空响应（推理预算耗尽？），max_tokens 提升至 {budget} 重试")
                self._record_reported_model(resp)
                self._log(messages, content)
                return _extract_json(content)
            except Exception as e:  # 网络错误 / 限流 / JSON 解析失败 / 空响应
                if _is_permanent(e):
                    # 鉴权/模型不存在/参数错误等——重试无意义，立即抛出
                    raise LLMError(f"LLM 永久错误（不重试）: {e}") from e
                last_err = e
                # 指数退避，封顶 60s：限流期避免密集重试压垮 provider
                time.sleep(min(2 ** attempt, 60))
                attempt += 1

    def _build_kwargs(self, messages: list[dict], budget: int) -> dict:
        """按模型族组装 API 参数。

        GPT-5 系列推理模型（gpt-5 / gpt-5.x-*）不接受 max_tokens 与 temperature，
        改用 max_completion_tokens 且省略 temperature（仅支持默认 1）。
        其余模型走原参数（max_tokens + temperature）。
        """
        model = (self.role.model or "").lower()
        if _is_reasoning_model(model):
            return {
                "model": self.role.model,
                "messages": messages,
                "max_completion_tokens": budget,
                "response_format": {"type": "json_object"},
            }
        return {
            "model": self.role.model,
            "messages": messages,
            "temperature": float(self.role.temperature),
            "max_tokens": budget,
            "response_format": {"type": "json_object"},
        }