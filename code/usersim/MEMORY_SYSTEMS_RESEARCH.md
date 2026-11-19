# 6 种记忆系统集成调研报告

> 调研日期：2026-09-15 | 背景：UserSim 长程手机助手 benchmark，被测 agent 为 openclaw（外部 Node.js CLI 整机接入），所有 LLM 调用须走 vmic 端点。

## 0. 关键约束（调研中验证）

| 约束 | 状态 | 影响 |
|---|---|---|
| vmic 端点 `/v1/chat/completions` | ✅ 可用（model `deepseek-v4-flash-0731-auto` 上游解析为 `volc/deepseek-v4-flash-0731`） | 所有系统 chat LLM 均可走此端点 |
| vmic 端点 `/v1/embeddings` | ❌ 404 Route Not Found（route 缺失，非模型名问题） | 需要向量检索的系统必须改用**本地嵌入模型**（sentence-transformers）或独立 embedding provider |
| vmic 端点 `/v1/models` | ❌ 404 | 部分系统自动拉模型列表会失败，需显式指定 model 名 |

**结论：6 个系统均可配自定义 base_url + 自定义 model 名指向 vmic 端点；embeddings 缺失问题对 6 个系统均可绕过（本地嵌入）。**

---

## 1. 系统对比总表

| 系统 | 仓库 | License | LLM 端点可配 | Embeddings 方案（绕过 404） | 外部依赖 | openclaw 原生适配器 | 形态 |
|---|---|---|---|---|---|---|---|
| **mem0** | mem0ai/mem0 | Apache-2.0 | ✅ `openai_base_url` | ✅ `embedder.provider="huggingface"`（本地 sentence-transformers，384维） | Qdrant 嵌入式（本地文件，无 server） | ❌（MCP server 用云，不兼容） | 纯 Python 库 |
| **MemOS** | MemTensor/MemOS | Apache-2.0 | ✅ `api_base`（源码验证） | ✅ `embedder.backend="sentence_transformer"` 或 local plugin | Qdrant（general_text）/ 无（naive_text）/ Neo4j（tree_text） | ✅ **`@memtensor/memos-local-plugin`**（100% 本地） | Python 库 + MCP + REST + 插件 |
| **memU** | NevaMind-AI/MemU | Apache-2.0 | ✅ `LLMConfig.base_url`（源码验证） | ✅ 独立 embedding profile（memu-cli 的 MemoryService 不做 chat，仅 embedding） | SQLite/postgres/inmemory | ✅ **`memu-openclaw` 适配器**（原生） | Python 库 + CLI sidecar |
| **SimpleMem** | aiming-lab/SimpleMem | MIT | ✅ `base_url` in config | ✅ **本地 sentence-transformers 默认**（不走 API） | LanceDB 嵌入式 + Tantivy FTS | ❌（MCP/lib） | Python 库 + MCP |
| **Zep/Graphiti** | getzep/graphiti | Apache-2.0 | ✅ `OpenAIGenericClient`+`LLMConfig.base_url` | ✅ 本地 sentence-transformers（`graphiti-core[sentence-transformers]`） | 图数据库容器（FalkorDB 最轻 / Neo4j） | ❌（REST/MCP，无 TS SDK） | Python 库 + REST server + MCP |
| **A-Mem** | agiresearch/A-mem (概念) / DiaaAj/a-mem-mcp | MIT | ✅ `OPENAI_BASE_URL` env（实测验证） | ✅ **本地 sentence-transformers `all-MiniLM-L6-v2` 默认**（不走 API） | ChromaDB 嵌入式（本地） | ❌（MCP/lib） | 纯 Python 库 + MCP |

## 2. 集成可行性矩阵（按 openclaw 集成难度排序）

| 系统 | 推荐方案 | 工作量 | 关键说明 |
|---|---|---|---|
| **MemOS** | A：装 `@memtensor/memos-local-plugin` | 1-2h | 官方 openclaw 插件，100% 本地（SQLite + 本地嵌入），recall/save 自动化 |
| **memU** | A：`memu-openclaw` sidecar | 低 | 官方 openclaw 适配器，读 openclaw session 日志 → 蒸馏记忆 → 注入 AGENTS.md |
| **mem0** | A：usersim Python harness 内嵌 SDK | 低-中 | `mem0ai` pip 安装，Qdrant 嵌入式，huggingface 本地嵌入；openclaw 不感知记忆，usersim 注入上下文 |
| **A-Mem** | A：usersim Python harness 内嵌 SDK | 中 | ChromaDB 嵌入式，本地嵌入默认；`OPENAI_BASE_URL` env 指向 vmic |
| **SimpleMem** | A：usersim Python harness 内嵌 SDK | 中 | LanceDB 嵌入式，本地嵌入默认；3 阶段压缩管线 |
| **Zep/Graphiti** | A：usersim Python harness 内嵌 SDK + FalkorDB 容器 | 中-高 | 需常驻图库容器；时序知识图谱质量高但 LLM 调用放大（每条消息 3-8 次抽取） |

## 3. 统一集成架构（建议）

由于 6 个系统中只有 memU/MemOS 有原生 openclaw 适配器，其余 4 个为 Python 库，且 openclaw 是 Node CLI（记忆在其内部、不可从外部替换），最公平且统一的集成方式是：

**在 usersim 侧用 `package` 型 harness 实现"openclaw 风格 assistant 逻辑 + 可插拔记忆层"**：
- 复用 `usersim/agents/cli_agent.py` 的 `BOOTSTRAP_TEMPLATE`/`TURN_TEMPLATE` prompt + 输出契约（```json 块）
- 记忆层作为可插拔组件（每个系统一个 adapter 类，实现统一接口 `add(turn)` / `retrieve(query) -> str`）
- 模型统一走 usersim 的 `LLMClient`（已配 vmic endpoint），记忆系统内部 LLM 也指向 vmic
- 本地嵌入统一用 `sentence-transformers`（一个共享嵌入服务，各系统按需对接）
- 6 个系统在同一 harness 框架下对比，记忆系统是被测变量，assistant 逻辑（prompt/契约）保持一致

> 此阶段为方案设计，不写集成代码。待用户确认方案后进入实现。

## 4. 各系统详细配置代码摘要

### mem0
```python
config = {
  "llm": {"provider":"openai","config":{"model":"deepseek-v4-flash-0731-auto",
           "api_key":"KEY","openai_base_url":"https://chatgpt-api-pre.vmic.xyz/v1"}},
  "embedder": {"provider":"huggingface","config":{"model":"multi-qa-MiniLM-L6-cos-v1"}},
  "vector_store": {"provider":"qdrant","config":{"path":"/tmp/qdrant_usersim","embedding_model_dims":384}}
}
m = Memory.from_config(config)
```
注意：`embedding_model_dims` 必须与嵌入模型维度一致（huggingface 默认 384，非 OpenAI 1536）。

### MemOS
```python
# embedder 用 sentence_transformer 后端绕过 /v1/embeddings 404
embedder = EmbedderConfigFactory(backend="sentence_transformer",
    config=SenTranEmbedderConfig(model_name_or_path="BAAI/bge-small-zh-v1.5", embedding_dims=512))
# LLM
llm = LLMConfigFactory(backend="openai",
    config=OpenAILLMConfig(model_name_or_path="deepseek-v4-flash-0731-auto", api_key="KEY",
                           api_base="https://chatgpt-api-pre.vmic.xyz/v1", remove_think_prefix=True))
```
或直接用 `@memtensor/memos-local-plugin`（openclaw 插件，零代码）。

### memU
```python
service = MemUService(llm_profiles={"default":{
    "base_url":"https://chatgpt-api-pre.vmic.xyz/v1","api_key":"KEY",
    "chat_model":"deepseek-v4-flash-0731-auto","client_backend":"sdk"}})
# embedding 需独立 profile（本地或第三方）
```
或用 `memu-openclaw` 适配器（memorize 走 agent 自有端点，仅 embedding 需配）。

### Zep/Graphiti
```python
llm_config = LLMConfig(api_key="KEY", model="deepseek-v4-flash-0731-auto",
                       small_model="deepseek-v4-flash-0731-auto",
                       base_url="https://chatgpt-api-pre.vmic.xyz/v1")
llm_client = OpenAIGenericClient(config=llm_config, structured_output_mode="json_object")
# embedder 用本地 sentence-transformers（pip install graphiti-core[sentence-transformers]）
graphiti = Graphiti("bolt://localhost:7687","neo4j","password", llm_client=llm_client, embedder=...)
```
必须用 `OpenAIGenericClient`（走 /chat/completions），不要用默认 `OpenAIClient`（走 OpenAI 专有 /responses）。

### A-Mem
```bash
export OPENAI_API_KEY="KEY"
export OPENAI_BASE_URL="https://chatgpt-api-pre.vmic.xyz/v1"
export LLM_MODEL="deepseek-v4-flash-0731-auto"
```
ChromaDB 嵌入式 + sentence-transformers 本地嵌入，零外部依赖，最易集成。

### SimpleMem
```python
system = SimpleMemSystem(api_key="KEY", model="deepseek-v4-flash-0731-auto",
                        base_url="https://chatgpt-api-pre.vmic.xyz/v1")
# embedding 本地 sentence-transformers（默认，不走 API）
```

## 5. 风险与待实测项

1. **本地嵌入模型下载**：sentence-transformers 首次需从 HuggingFace 下载（~100-600MB），WSL2 环境需确认网络可达。
2. **deepseek-v4-flash 结构化输出**：Graphiti/mem0/MemOS 依赖稳定 JSON 输出做实体抽取；flash 模型可能失败率偏高，需实测，必要时设 `structured_output_mode="json_object"` 或加修复重试。
3. **reasoning_content 字段**：vmic 端点 chat 响应含 `reasoning_content`（思考）；部分系统若直接取 `message.content` 不受影响，但需确认无污染。
4. **部署成本**：Zep 需常驻图库容器；其余 5 个嵌入式存储无外部服务。
5. **公平性**：若用"usersim harness 内嵌记忆"统一方案，测的是"记忆系统作为外部上下文注入"的效果，而非"openclaw 自主使用记忆"。若要测后者，仅 memU/MemOS 有原生 openclaw 适配器路径。需与用户确认评测语义。
