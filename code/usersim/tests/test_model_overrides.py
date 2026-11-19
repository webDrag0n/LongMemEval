"""按 run/bench 的模型覆盖与模型发现（0 token，不打真实网络）。

链路：StartRunRequest 的 "provider/model" → llm_overrides → load_impl_llm 末级合并 /
cli harness 的 {model} 占位符；bench 侧 BenchSpec.models 与 groups 做笛卡尔积。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from usersim.agents.cli_agent import CliHarness
from usersim.agents.config import load_impl, load_impl_llm
from usersim.bench.suite import BenchSpec, EpisodeSpec, _episode_overrides
from usersim.config import ConfigError
from usersim.llm import discovery


# ---------------------------------------------------------------
# load_impl_llm：run 级 overrides 末级合并
# ---------------------------------------------------------------

class TestLoadImplLlmOverrides:
    def test_override_model_only(self):
        spec = load_impl("assistant", "reference")
        llm = load_impl_llm("assistant", spec, {"model": "deepseek-v4-pro"})
        assert llm.model == "deepseek-v4-pro"
        assert llm.provider == "deepseek"  # 未覆盖的键保持角色/impl 解析结果

    def test_override_provider_and_model(self):
        spec = load_impl("assistant", "reference")
        llm = load_impl_llm("assistant", spec,
                            {"provider": "moonshot", "model": "kimi-k2-0905-preview"})
        assert llm.provider == "moonshot"
        assert llm.model == "kimi-k2-0905-preview"
        assert "moonshot" in llm.base_url

    def test_no_override_unchanged(self):
        spec = load_impl("assistant", "reference")
        assert load_impl_llm("assistant", spec).model == "deepseek-v4-flash"
        assert load_impl_llm("assistant", spec, None).model == "deepseek-v4-flash"


# ---------------------------------------------------------------
# CliHarness 的 {model} 占位符：覆盖 / 默认 / 无默认报错
# ---------------------------------------------------------------

def _cli_spec(argv_model: bool = True, default: str | None = None) -> dict:
    argv = ["chat", "-q", "{message}"]
    if argv_model:
        argv += ["-m", "{model}"]
    cli: dict = {"command": "x", "argv": argv}
    if default:
        cli["model"] = default
    return {"name": "t", "type": "cli", "cli": cli}


class TestCliModelPlaceholder:
    def test_override_wins_over_default(self):
        h = CliHarness(_cli_spec(default="deepseek/deepseek-v4-flash"), None,
                       model_override="moonshot/kimi-k2-0905-preview")
        argv = h._render(h.argv_tpl, "你好")
        assert argv[argv.index("-m") + 1] == "moonshot/kimi-k2-0905-preview"

    def test_default_used_without_override(self):
        h = CliHarness(_cli_spec(default="deepseek/deepseek-v4-flash"), None)
        argv = h._render(h.argv_tpl, "你好")
        assert argv[argv.index("-m") + 1] == "deepseek/deepseek-v4-flash"

    def test_no_default_no_override_rejected(self):
        # 不把字面 {model} 传给子进程：构造期（spawn 前）报错
        with pytest.raises(ConfigError, match="model"):
            CliHarness(_cli_spec(default=None), None)

    def test_no_placeholder_is_fine(self):
        h = CliHarness(_cli_spec(argv_model=False), None)
        assert h._render(h.argv_tpl, "你好") == ["chat", "-q", "你好"]

    def test_real_profiles_with_placeholder_have_default(self):
        # CLI profile 的 argv 一旦含 {model}，就必须给 [cli] model 默认值
        from usersim.agents.config import list_impls

        for name, spec in list_impls("assistant").items():
            if spec.get("type") != "cli":
                continue
            argv = (spec.get("cli") or {}).get("argv") or []
            if any("{model}" in str(a) for a in argv):
                assert (spec.get("cli") or {}).get("model"), f"{name} 缺 [cli] model 默认值"


# ---------------------------------------------------------------
# BenchSpec：模型笛卡尔积与组键命名
# ---------------------------------------------------------------

class TestBenchModelGroups:
    def test_cartesian_with_models(self):
        spec = BenchSpec(seeds=[1, 2], days=3, groups=["reference"],
                         models=[None, "deepseek/deepseek-v4-flash"])
        eps = spec.episodes()
        assert len(eps) == 4  # 1 组 × 2 助手模型 × 1 职业(auto) × 2 seeds
        assert {e.group for e in eps} == {"reference", "reference@deepseek-v4-flash"}
        ep = next(e for e in eps if e.model is not None)
        assert ep.harness == "reference"          # harness 名不带后缀（registry 查找用）
        assert ep.model == "deepseek/deepseek-v4-flash"
        assert ep.label.startswith("reference@deepseek-v4-flash/")

    def test_default_models_keeps_group_names(self):
        spec = BenchSpec(seeds=[1], days=3, groups=["reference", "reference_nomem"])
        assert {e.group for e in spec.episodes()} == {"reference", "reference_nomem"}

    def test_user_models_join_cartesian(self):
        # 用户模型作为正交维度加入笛卡尔积：1 组 × 2 用户模型 × 1 seed
        spec = BenchSpec(seeds=[1], days=3, groups=["reference"],
                         user_models=[None, "deepseek/Ali-DeepSeek-V4-Pro"])
        eps = spec.episodes()
        assert len(eps) == 2
        # user_model 覆盖的 group 标签含 @u- 前缀（与助手模型 @<model> 区分）
        with_u = next(e for e in eps if e.user_model is not None)
        assert with_u.group == "reference@u-Ali-DeepSeek-V4-Pro"
        assert with_u.user_model == "deepseek/Ali-DeepSeek-V4-Pro"
        # 无覆盖的 episode group 不含 @u-
        assert next(e for e in eps if e.user_model is None).group == "reference"

    def test_memory_systems_expand_memory_harness(self):
        # memory_harness 按 memory_systems 展开为多组；其余 harness 不展开
        spec = BenchSpec(seeds=[1], days=3, groups=["memory_harness"],
                         memory_systems=["mem0", "none"])
        eps = spec.episodes()
        assert len(eps) == 2  # 2 记忆系统 × 1 seed
        assert {e.group for e in eps} == {"memory_harness@mem0", "memory_harness@none"}
        by_group = {e.group: e for e in eps}
        assert by_group["memory_harness@mem0"].mem_system == "mem0"
        assert by_group["memory_harness@none"].mem_system == "none"
        # 非 memory_harness 组的 mem_system 恒为 None（记忆维度不生效）
        spec2 = BenchSpec(seeds=[1], days=3, groups=["reference"],
                          memory_systems=["mem0"])
        assert all(e.mem_system is None for e in spec2.episodes())

    def test_full_cartesian_all_dimensions(self):
        # memory_harness × 1 记忆 × 2 助手 × 2 用户 × 2 seeds = 8
        spec = BenchSpec(seeds=[1, 2], days=3, groups=["memory_harness"],
                         memory_systems=["mem0"],
                         models=[None, "deepseek/deepseek-v4-pro"],
                         user_models=[None, "deepseek/Ali-DeepSeek-V4-Pro"])
        eps = spec.episodes()
        assert len(eps) == 8
        # 断点续跑键 (group, archetype, seed) 唯一
        keys = {(e.group, str(e.archetype), e.seed) for e in eps}
        assert len(keys) == 8

    def test_episode_overrides_package_splits_provider(self):
        ep = EpisodeSpec(seed=1, days=3, group="reference@kimi", harness="reference",
                         model="moonshot/kimi-k2-0905-preview",
                         user_model="deepseek/deepseek-v4-pro")
        ov = _episode_overrides(ep)
        assert ov == {"assistant": {"provider": "moonshot", "model": "kimi-k2-0905-preview"},
                      "user": {"provider": "deepseek", "model": "deepseek-v4-pro"}}

    def test_episode_overrides_cli_uses_full_string(self):
        ep = EpisodeSpec(seed=1, days=3, group="openclaw@flash", harness="openclaw",
                         model="deepseek/deepseek-v4-flash")
        ov = _episode_overrides(ep)
        assert ov == {"assistant": {"model": "deepseek/deepseek-v4-flash"}}

    def test_episode_overrides_none(self):
        ep = EpisodeSpec(seed=1, days=3, group="reference", harness="reference")
        assert _episode_overrides(ep) is None


# ---------------------------------------------------------------
# 模型发现：输出结构（mock OpenAI，不打真实网络）
# ---------------------------------------------------------------

class _FakeModels:
    def list(self):
        return [SimpleNamespace(id="m2"), SimpleNamespace(id="m1")]


class _FakeOpenAI:
    def __init__(self, base_url=None, api_key=None, timeout=None):
        if api_key == "sk-bad":
            raise RuntimeError("boom")
        self.models = _FakeModels()


_LLM_TOML = """
[providers.good]
base_url = "http://x/v1"
api_key = "sk-real"
model = "m-default"

[providers.placeholder]
base_url = "http://x/v1"
api_key = "sk-在此填入你的-Key"
model = "m-x"

[providers.nokey]
base_url = "http://x/v1"
api_key = ""

[providers.broken]
base_url = "http://x/v1"
api_key = "sk-bad"
"""


class TestDiscovery:
    def test_output_structure(self, tmp_path, monkeypatch):
        # 新语义：直接读 llm.toml 的 [providers.*].model 列为可用模型，不打网络
        # （vmic 等端点不支持 /v1/models）；openai.OpenAI 不再被调用
        monkeypatch.setattr("openai.OpenAI", _FakeOpenAI)
        monkeypatch.setattr(discovery, "_cache", None)
        path = tmp_path / "llm.toml"
        path.write_text(_LLM_TOML, encoding="utf-8")

        out = discovery.discover_models(refresh=True, path=path)
        providers = out["providers"]
        assert set(providers) == {"good", "placeholder", "nokey", "broken"}

        good = providers["good"]
        assert good["ok"] is True
        assert good["models"] == ["m-default"]  # 配置的 model 字段，非网络列举
        assert good["default_model"] == "m-default"
        assert good["error"] is None

        assert providers["placeholder"]["ok"] is False  # 占位密钥跳过
        assert providers["placeholder"]["error"]
        assert providers["nokey"]["ok"] is False  # 空 api_key 跳过
        # broken 有 key/base_url 但无 model → ok=False（未配置 model）
        broken = providers["broken"]
        assert broken["ok"] is False
        assert "model" in broken["error"]

    def test_cache_and_refresh(self, tmp_path, monkeypatch):
        monkeypatch.setattr("openai.OpenAI", _FakeOpenAI)
        monkeypatch.setattr(discovery, "_cache", None)
        path = tmp_path / "llm.toml"
        path.write_text(_LLM_TOML, encoding="utf-8")

        first = discovery.discover_models(path=path)
        assert discovery.discover_models(path=path) is first      # 命中缓存
        assert discovery.discover_models(refresh=True, path=path) is not first
