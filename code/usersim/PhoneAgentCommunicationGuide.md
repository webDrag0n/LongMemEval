# BlueClaw 手机 Agent 通信指南

> 本文档详细描述如何通过 ADB 连接手机上的 BlueClaw（蓝龙虾）Agent 程序，并发送命令进行交互。
> 适用于外部系统（自动化测试框架、评测平台、CI/CD 管道等）与设备端 Agent 的集成。

---

## 1. 通信架构

```
外部系统 (PC / WSL2 / 容器)
     │
     │  HTTP  localhost:{port}
     │
     ▼  ← adb forward tcp:{port} tcp:{port}
手机端 BlueClaw App
     │  内置 HTTP Server (127.0.0.1:{port})
     │  读取本机数据 / 调用系统 tool / 执行 GUI 操作
     ▼
  Android 真机
```

### 1.1 两个 HTTP 端口

BlueClaw 设备端运行两个独立的 HTTP Server，提供不同层级的 API：

| 端口 | 服务名 | 用途 | 脚本入口 |
|------|--------|------|----------|
| **18080** | TaskBusWebServer | 完整评测 API（chat/session/memory/tools 等） | `claw.sh` |
| **8081** | AgentQueryServer | 轻量 Agent 查询（status/agent/run/tool/search） | `agent_query.py` |

### 1.2 基础约定

| 项目 | 值 |
|------|-----|
| 监听地址 | `127.0.0.1:{port}`（仅本地回环，不暴露外网） |
| 协议 | HTTP/1.1 |
| 内容格式 | `Content-Type: application/json; charset=utf-8` |
| 编码 | UTF-8 |
| 认证 | 无（仅 localhost 访问，通过 adb forward 隧道） |

---

## 2. 环境准备

### 2.1 前置条件

1. **USB 连接的 Android 设备**，已开启 ADB 调试
2. **BlueClaw App 已安装**（包名：`com.vivo.ai.gptagent`）
3. **本地工具依赖**：`adb`、`curl`、`jq`

### 2.2 WSL2 环境特殊配置

WSL2 运行在 Hyper-V 虚拟机中，无法直接访问 USB 设备和 Windows 的 `127.0.0.1` 端口。需要额外配置：

#### 2.2.1 安装 Windows 版 ADB

```bash
# 下载 Windows platform-tools
curl -L -o /mnt/c/Users/$USER/platform-tools.zip \
  "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
unzip -o /mnt/c/Users/$USER/platform-tools.zip -d /mnt/c/Users/$USER/
```

#### 2.2.2 创建 ADB 包装器

```bash
# ~/.local/bin/adb
#!/bin/bash
WIN_ADB="/mnt/c/Users/$USER/platform-tools/adb.exe"
exec "$WIN_ADB" "$@"
```

```bash
chmod +x ~/.local/bin/adb
# 确保 ~/.local/bin 在 PATH 中（~/.bashrc 通常已配置）
export PATH="$HOME/.local/bin:$PATH"
```

#### 2.2.3 创建 curl 包装器（可选，供 claw.sh 使用）

```bash
# ~/.local/bin/curl
#!/bin/bash
exec /mnt/c/Windows/System32/curl.exe "$@"
```

```bash
chmod +x ~/.local/bin/curl
```

#### 2.2.4 设置 Windows 端口代理

`adb forward` 绑定在 Windows 的 `127.0.0.1`，WSL2 无法直接访问。需通过 `netsh portproxy` 转发：

```bash
# 在 Windows 侧执行（可从 WSL2 调用 cmd.exe）
cmd.exe /c "netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=18080 connectaddress=127.0.0.1 connectport=18080"
cmd.exe /c "netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=8081 connectaddress=127.0.0.1 connectport=8081"
```

#### 2.2.5 获取 Windows 宿主机 IP

```bash
# WSL2 的默认网关即为 Windows 宿主机 IP
WIN_HOST=$(ip route show default | awk '{print $3}')
echo $WIN_HOST  # 例如：172.23.160.1
```

> **注意**：WSL2 中 `agent_query.py` 已修改为自动获取宿主机 IP，无需手动指定。

---

## 3. 连接建立流程

### 3.1 标准连接流程（5 步）

```
Step 1: 检查设备        → adb devices
Step 2: 启动 Activity   → adb shell am start -n {ACTIVITY}
Step 3: 端口转发        → adb forward tcp:{port} tcp:{port}
Step 4: 启动 WebServer  → adb shell am broadcast -a {ACTION} -p {PACKAGE}
Step 5: 健康检查        → curl http://localhost:{port}/api/health
```

### 3.2 关键参数

| 参数 | 值 |
|------|-----|
| 包名 (PACKAGE) | `com.vivo.ai.gptagent` |
| Activity | `com.vivo.ai.gptagent/.blueclaw.main.activity.BlueClawActivity` |
| 启动广播 | `com.vivo.ai.gptagent.action.START_WEB_SERVER` |
| 停止广播 | `com.vivo.ai.gptagent.action.STOP_WEB_SERVER` |

### 3.3 完整连接脚本

```bash
#!/bin/bash
# connect_agent.sh — 建立与 BlueClaw Agent 的连接

PACKAGE="com.vivo.ai.gptagent"
ACTIVITY="${PACKAGE}/.blueclaw.main.activity.BlueClawActivity"
PORT=18080

# Step 1: 检查设备
echo "Checking device..."
DEVICES=$(adb devices | grep -w "device" | grep -v "List")
if [ -z "$DEVICES" ]; then
    echo "ERROR: No device connected"
    exit 1
fi
echo "Device: connected"

# Step 2: 启动 Activity
echo "Starting Activity..."
adb shell am start -n "${ACTIVITY}" > /dev/null 2>&1
sleep 3

# Step 3: 端口转发
echo "Setting up port forward..."
adb forward tcp:${PORT} tcp:${PORT} > /dev/null 2>&1

# Step 4: 启动 WebServer
echo "Starting WebServer..."
adb shell am broadcast \
    -a "com.vivo.ai.gptagent.action.START_WEB_SERVER" \
    -p "${PACKAGE}" > /dev/null 2>&1
sleep 3

# Step 5: 健康检查
echo "Health check..."
RESP=$(curl -s --connect-timeout 5 http://localhost:${PORT}/api/health)
if [ -n "$RESP" ]; then
    echo "Server: available"
    echo "$RESP" | jq .
else
    echo "ERROR: Server not reachable"
    exit 1
fi
```

### 3.4 WSL2 连接脚本

```bash
#!/bin/bash
# connect_agent_wsl2.sh — WSL2 环境连接脚本

export PATH="$HOME/.local/bin:$PATH"
WIN_HOST=$(ip route show default | awk '{print $3}')
PACKAGE="com.vivo.ai.gptagent"
ACTIVITY="${PACKAGE}/.blueclaw.main.activity.BlueClawActivity"

# 检查设备
adb devices | grep -w "device" | grep -v "List" || { echo "No device"; exit 1; }

# 启动 Activity
adb shell am start -n "${ACTIVITY}" > /dev/null 2>&1
sleep 3

# 端口转发（adb.exe 绑定在 Windows 127.0.0.1）
adb forward tcp:18080 tcp:18080 > /dev/null 2>&1
adb forward tcp:8081 tcp:8081 > /dev/null 2>&1

# 启动 WebServer
adb shell am broadcast -a "com.vivo.ai.gptagent.action.START_WEB_SERVER" -p "${PACKAGE}" > /dev/null 2>&1
sleep 3

# 设置端口代理（首次需要，重复执行无害）
cmd.exe /c "netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=18080 connectaddress=127.0.0.1 connectport=18080" 2>/dev/null
cmd.exe /c "netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=8081 connectaddress=127.0.0.1 connectport=8081" 2>/dev/null

# 健康检查（通过 Windows 宿主机 IP 访问）
echo "Health check (port 18080)..."
curl -s --connect-timeout 5 "http://${WIN_HOST}:18080/api/health" | jq .

echo "Status check (port 8081)..."
curl -s --connect-timeout 5 "http://${WIN_HOST}:8081/api/status" | jq .
```

---

## 4. API 接口定义

### 4.1 端口 18080 — 完整评测 API

#### 4.1.1 GET /api/health — 健康检查

```bash
curl http://localhost:18080/api/health
```

**Response:**
```json
{
    "status": "ok",
    "version": "1.0.0",
    "app": "blueclaw",
    "device_info": {
        "model": "V2436A",
        "android_version": "17",
        "sdk_version": 37
    }
}
```

#### 4.1.2 GET /api/tools — 查询可用工具列表

```bash
curl http://localhost:18080/api/tools
```

返回 Agent 当前支持的所有 tool 及其描述、参数 schema。

#### 4.1.3 POST /api/chat — 发送对话指令（核心接口）

**请求参数：**

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `message` | string \| ContentPart[] | **是** | 用户指令。string 为纯文本；数组为多模态内容 |
| `session_id` | string | 否 | 会话 ID。首次不传由服务端生成；多轮对话传入以共享上下文 |
| `wait_complete` | bool | 否 | 默认 `true`。同步等待完成 |
| `stream` | bool | 否 | 默认 `false`。SSE 流式返回 |
| `sync_ui` | bool | 否 | 默认 `false`。UI 同步模式（前台 Activity 驱动，手机屏幕可见交互） |
| `channel` | string | 否 | 来源标识：`eval`/`autotest`/`user`，默认 `eval` |
| `timeout_ms` | int | 否 | 最大等待时间（毫秒），默认 `120000` |

**四种执行模式对比：**

| 特性 | `wait_complete=true` | `wait_complete=false` | `stream=true` | `sync_ui=true` |
|------|---------------------|----------------------|---------------|----------------|
| 执行层 | 后台 Agent 引擎 | 后台 Agent 引擎 | 后台 Agent 引擎 | **前台 Activity UI** |
| 手机屏幕可见 | ❌ | ❌ | ❌ | ✅ 完整 UI 交互 |
| 响应方式 | 同步 JSON | 立即返回 + 轮询 | SSE 实时推送 | 同步 JSON |
| 适用场景 | 批量评测 | 长耗时任务 | 实时调试 | 演示/录屏 |

**同步模式示例：**

```bash
# 首次调用（新建会话）
curl -s -X POST http://localhost:18080/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "帮我查一下明天的天气",
    "wait_complete": true,
    "timeout_ms": 60000
  }'

# 多轮对话（传入 session_id）
curl -s -X POST http://localhost:18080/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "550e8400-e29b-41d4-a716-446655440000",
    "message": "只看明天的就行",
    "wait_complete": true
  }'
```

**流式模式示例：**

```bash
curl -N -X POST http://localhost:18080/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "帮我搜索最近的快递短信", "stream": true}'
```

**多模态请求（带图片）：**

```bash
# 先推送图片到设备
adb push ./photo.jpg /sdcard/eval_assets/photo.jpg

# 发送带图片的请求
curl -s -X POST http://localhost:18080/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": [
      {"type": "text", "text": "帮我看看这张照片里的验证码"},
      {"type": "image_url", "image_url": {"url": "file:///sdcard/eval_assets/photo.jpg"}}
    ],
    "wait_complete": true
  }'
```

**Response（同步模式）：**

```json
{
    "session_id": "550e8400-e29b-41d4-a716-446655440000",
    "message_id": "msg-uuid-001",
    "status": "completed",
    "reply": "明天北京天气晴，气温 18-26°C...",
    "tool_calls": [
        {
            "tool": "search_weather",
            "params": {"city": "北京", "date": "tomorrow"},
            "result_summary": "晴，18-26°C",
            "duration_ms": 950
        }
    ],
    "trajectory": [
        {"step": 1, "type": "thinking", "model": "vivo-blue-7b-chat", "content": "用户想查明天的天气..."},
        {"step": 2, "type": "tool_call", "model": "vivo-blue-7b-chat", "tool": "search_weather", "params": {"city": "北京"}, "result": "晴，18-26°C", "duration_ms": 950},
        {"step": 3, "type": "answer", "model": "vivo-blue-7b-chat", "content": "明天北京天气晴..."}
    ],
    "duration_ms": 5200,
    "input_tokens": 980,
    "output_tokens": 150,
    "cache_read": 512,
    "cost": 0.0071,
    "error": null
}
```

**status 枚举值：**

| 值 | 含义 |
|-----|------|
| `completed` | 执行完毕 |
| `executing` | 仍在执行中（仅 `wait_complete=false`） |
| `timeout` | 超时，返回已有部分结果 |
| `error` | 执行出错 |

#### 4.1.4 SSE 流式事件类型

| 事件名 | 含义 | data 字段 |
|--------|------|-----------|
| `message_start` | 开始处理请求 | `session_id`、`message_id` |
| `thinking_delta` | 思考/推理增量 | `delta`（增量文本）、`message_id` |
| `text_delta` | 回复文本增量 | `delta`（增量文本）、`message_id` |
| `tool_use` | 开始调用工具 | `tool`、`params`、`message_id` |
| `tool_result` | 工具调用完成 | `tool`、`result_summary`、`duration_ms`、`message_id` |
| `interaction_request` | 需要用户交互确认 | `type`（confirm/selection/question）、`tool_call_id`、`title`、`message` |
| `message_end` | 全部完成 | `message_id`、`session_id`、`status`、`reply`、`duration_ms`、`input_tokens`、`output_tokens`、`cache_read`、`cost`、`error` |
| `error` | 执行出错或超时 | `message_id`、`message` |

#### 4.1.5 POST /api/chat/interact — 交互请求回复

当 Agent 执行过程中需要用户确认时，通过此接口回复：

```bash
# confirm 类型
curl -s -X POST http://localhost:18080/api/chat/interact \
  -H "Content-Type: application/json" \
  -d '{
    "tool_call_id": "call-uuid-001",
    "type": "confirm",
    "choice": "allow_once"
  }'

# selection 类型
curl -s -X POST http://localhost:18080/api/chat/interact \
  -H "Content-Type: application/json" \
  -d '{
    "tool_call_id": "call-uuid-002",
    "type": "selection",
    "selected_ids": ["option1", "option2"]
  }'

# cancel
curl -s -X POST http://localhost:18080/api/chat/interact \
  -H "Content-Type: application/json" \
  -d '{
    "tool_call_id": "call-uuid-003",
    "type": "cancelled"
  }'
```

交互类型说明：

| type | value 取值 |
|------|-----------|
| `confirm` | `allow_once` \| `allow_always` \| `denied` |
| `selection` | 逗号分隔的选项 ID |
| `cancel` | 无需 value |

#### 4.1.6 会话管理 API

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/sessions` | GET | 获取所有会话列表 |
| `/api/session/{session_id}` | GET | 查询指定会话的完整对话历史 |
| `/api/session/reset` | POST | 重置指定会话（body: `{"session_id": "..."}`) |
| `/api/session/reset_all` | POST | 全量重置（清除所有会话 + 记忆） |
| `/api/status/{message_id}` | GET | 查询异步执行状态（`wait_complete=false` 时使用） |
| `/api/newConversation` | POST | 新建会话（返回 `{session_key, status}`） |
| `/api/ui/session/new` | POST | UI 域新建会话 |
| `/api/ui/session/current` | GET | UI 域当前会话 |
| `/api/ui/session/history` | GET | UI 域会话历史 |
| `/api/ui/session/switch` | POST | UI 域切换会话 |

#### 4.1.7 记忆管理 API

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/memory/clear` | POST | 清除记忆（支持端侧/云侧/全部） |
| `/api/memory/status` | POST | 查询记忆状态 |

#### 4.1.8 其他 API

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/file/upload` | POST | 文件上传（multipart/form-data） |
| `/api/startRecordLog` | POST | 开始 logcat 录制 |
| `/api/stopRecordLog` | POST | 停止 logcat 录制 |
| `/api/build_initial_messages` | POST | 构建初始消息（复现端侧首轮 LLM 输入） |
| `/api/brief/step` | POST | Brief 探针（inspect/run dry-run） |

---

### 4.2 端口 8081 — 轻量 Agent 查询

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/status` | GET | 检查 Agent 可用性 |
| `/api/agent/run` | POST | 发送查询（支持 stream/sessionKey/agentId/attachments） |
| `/api/tool/search` | POST | 直接搜索工具库（绕过 Agent） |

#### 4.2.1 GET /api/status

```bash
curl http://localhost:8081/api/status
# {"serverRunning":true,"agentAvailable":true}
```

#### 4.2.2 POST /api/agent/run

```bash
curl -s -X POST http://localhost:8081/api/agent/run \
  -H "Content-Type: application/json" \
  -d '{
    "query": "你好，请简单介绍一下你自己",
    "stream": true
  }'
```

请求参数：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `query` | string | **是** | 用户查询 |
| `sessionKey` | string | 否 | 多轮对话的会话 key |
| `agentId` | string | 否 | 指定 Agent ID 路由（如 `com.bbk.calendar`） |
| `stream` | bool | 否 | 是否流式返回 |
| `attachments` | array | 否 | 附件列表（base64 编码） |

---

## 5. 工具脚本使用

### 5.1 claw.sh（推荐，功能最全）

路径：`blue_claw/module_claw_execution/toolchain/claw/claw.sh`

```bash
# 检查连接状态
bash claw.sh status

# 发送自然语言指令（默认 sync_ui 模式）
bash claw.sh send "帮我打开微信" --json

# 新建会话后发送
bash claw.sh send "你好" --new-session --json

# 附加图片发送
bash claw.sh send "分析这张图" --attach ./photo.png --json

# 后台执行（不在设备 UI 显示）
bash claw.sh send "复杂任务" --no-ui --timeout 600000 --json

# 流式模式
bash claw.sh send "帮我搜索附近的餐厅" --no-ui --json

# 重置会话
bash claw.sh new-session

# 查看历史会话
bash claw.sh history

# 响应交互请求
bash claw.sh interact <tool_call_id> confirm allow_once
bash claw.sh interact <tool_call_id> selection 1,2
bash claw.sh interact <tool_call_id> cancel
```

**send 选项：**

| 选项 | 说明 |
|------|------|
| `--attach <file>` | 附加文件（图片自动 push 到设备） |
| `--new-session` | 发送前重置会话 |
| `--timeout <ms>` | 超时时间（默认 300000ms） |
| `--no-stream` | 禁用 SSE 流式，等待完整响应 |
| `--no-ui` | 后台执行，不在设备 UI 显示 |
| `--session <id>` | 指定会话 ID |
| `--json` | 输出完整 JSON |

### 5.2 agent_query.py（Python，流式友好）

路径：`scripts/agent_query.py`

```bash
# 基本查询（默认流式）
python3 scripts/agent_query.py "帮我搜索附近的餐厅"

# 多轮对话
python3 scripts/agent_query.py "继续" --session <session_key>

# Verbose 模式（显示 thinking 步骤）
python3 scripts/agent_query.py "复杂问题" -v

# 非流式模式
python3 scripts/agent_query.py "你好" --no-stream

# 直接搜索工具库（绕过 Agent）
python3 scripts/agent_query.py "日历" --search --mode vector --top-k 10

# 附加文件
python3 scripts/agent_query.py "分析图片" --attach ./photo.png

# 指定 Agent 路由
python3 scripts/agent_query.py "创建日程" --agent com.bbk.calendar
```

---

## 6. 集成示例

### 6.1 Python 集成

```python
import requests
import json
import subprocess
import time

class BlueClawClient:
    """BlueClaw Agent 客户端"""

    def __init__(self, host="localhost", port=18080):
        self.base_url = f"http://{host}:{port}"
        self.session_id = None

    def ensure_connected(self):
        """确保设备连接和 WebServer 启动"""
        # 检查设备
        r = subprocess.run(["adb", "devices"], capture_output=True, text=True)
        if "device" not in r.stdout:
            raise RuntimeError("No device connected")

        # 启动 Activity
        subprocess.run([
            "adb", "shell", "am", "start", "-n",
            "com.vivo.ai.gptagent/.blueclaw.main.activity.BlueClawActivity"
        ], capture_output=True)
        time.sleep(3)

        # 端口转发
        subprocess.run([
            "adb", "forward", f"tcp:{self.base_url.split(':')[2]}",
            f"tcp:{self.base_url.split(':')[2]}"
        ], capture_output=True)

        # 启动 WebServer
        subprocess.run([
            "adb", "shell", "am", "broadcast",
            "-a", "com.vivo.ai.gptagent.action.START_WEB_SERVER",
            "-p", "com.vivo.ai.gptagent"
        ], capture_output=True)
        time.sleep(3)

        # 健康检查
        resp = requests.get(f"{self.base_url}/api/health", timeout=5)
        data = resp.json()
        if data.get("status") != "ok":
            raise RuntimeError(f"Server not ready: {data}")
        return True

    def send(self, message, wait_complete=True, timeout_ms=120000):
        """发送消息并等待回复"""
        body = {
            "message": message,
            "wait_complete": wait_complete,
            "timeout_ms": timeout_ms
        }
        if self.session_id:
            body["session_id"] = self.session_id

        resp = requests.post(
            f"{self.base_url}/api/chat",
            json=body,
            timeout=timeout_ms // 1000 + 10
        )
        data = resp.json()
        self.session_id = data.get("session_id")
        return data

    def send_stream(self, message, timeout_ms=120000):
        """流式发送消息，逐事件返回"""
        body = {
            "message": message,
            "stream": True,
            "timeout_ms": timeout_ms
        }
        if self.session_id:
            body["session_id"] = self.session_id

        resp = requests.post(
            f"{self.base_url}/api/chat",
            json=body,
            stream=True,
            timeout=timeout_ms // 1000 + 10
        )

        event_type = None
        for line in resp.iter_lines(decode_unicode=True):
            if not line:
                continue
            if line.startswith("event: "):
                event_type = line[7:]
            elif line.startswith("data:"):
                data = json.loads(line[6:])
                if event_type == "message_end":
                    self.session_id = data.get("session_id")
                yield event_type, data
                event_type = None

    def reset_session(self):
        """重置当前会话"""
        if self.session_id:
            requests.post(
                f"{self.base_url}/api/session/reset",
                json={"session_id": self.session_id}
            )
            self.session_id = None

    def get_history(self):
        """获取当前会话的完整历史"""
        if not self.session_id:
            return None
        resp = requests.get(
            f"{self.base_url}/api/session/{self.session_id}"
        )
        return resp.json()

    def interact(self, tool_call_id, interaction_type, value=None):
        """回复交互请求"""
        body = {"tool_call_id": tool_call_id, "type": interaction_type}
        if interaction_type == "confirm":
            body["choice"] = value or "allow_once"
        elif interaction_type == "selection":
            body["selected_ids"] = value.split(",") if isinstance(value, str) else value
        elif interaction_type == "cancelled":
            pass

        resp = requests.post(
            f"{self.base_url}/api/chat/interact",
            json=body
        )
        return resp.json()


# 使用示例
if __name__ == "__main__":
    client = BlueClawClient()
    client.ensure_connected()

    # 同步模式
    result = client.send("帮我查一下明天的天气")
    print(f"Reply: {result['reply']}")
    print(f"Duration: {result['duration_ms']}ms")
    print(f"Tokens: in={result.get('input_tokens')}, out={result.get('output_tokens')}")

    # 多轮对话
    result2 = client.send("只看明天的就行")
    print(f"Reply: {result2['reply']}")

    # 流式模式
    for event, data in client.send_stream("帮我搜索最近的快递短信"):
        if event == "thinking_delta":
            print(f"[thinking] {data['delta']}", end="")
        elif event == "text_delta":
            print(data["delta"], end="")
        elif event == "tool_use":
            print(f"\n[tool_call] {data['tool']}")
        elif event == "message_end":
            print(f"\n[done] {data['duration_ms']}ms")
```

### 6.2 Shell 脚本集成

```bash
#!/bin/bash
# automated_test.sh — 自动化测试示例

export PATH="$HOME/.local/bin:$PATH"
CLAW_SH="blue_claw/module_claw_execution/toolchain/claw/claw.sh"

# 1. 检查连接
bash $CLAW_SH status || { echo "Connection failed"; exit 1; }

# 2. 重置会话
bash $CLAW_SH new-session > /dev/null

# 3. 发送测试用例
TEST_CASES=(
    "帮我查一下今天的天气"
    "帮我设置一个明天早上7点的闹钟"
    "帮我搜索最近的快递短信"
)

for query in "${TEST_CASES[@]}"; do
    echo ">>> Query: $query"
    RESULT=$(bash $CLAW_SH send "$query" --json --no-ui --timeout 60000 2>/dev/null)
    REPLY=$(echo "$RESULT" | jq -r '.reply // empty')
    STATUS=$(echo "$RESULT" | jq -r '.status // "unknown"')
    DURATION=$(echo "$RESULT" | jq -r '.duration_ms // 0')
    echo "<<< Status: $STATUS, Duration: ${DURATION}ms"
    echo "<<< Reply: $REPLY"
    echo "---"
done
```

### 6.3 CI/CD 集成（WSL2 环境）

```bash
#!/bin/bash
# ci_pipeline.sh — CI/CD 管道中的集成示例

export PATH="$HOME/.local/bin:$PATH"
WIN_HOST=$(ip route show default | awk '{print $3}')
API_BASE="http://${WIN_HOST}:18080"

# 1. 确保设备连接
adb devices | grep -w "device" | grep -v "List" || exit 1

# 2. 启动服务
adb shell am start -n "com.vivo.ai.gptagent/.blueclaw.main.activity.BlueClawActivity" > /dev/null 2>&1
sleep 3
adb forward tcp:18080 tcp:18080 > /dev/null 2>&1
adb shell am broadcast -a "com.vivo.ai.gptagent.action.START_WEB_SERVER" -p "com.vivo.ai.gptagent" > /dev/null 2>&1
sleep 3

# 3. 健康检查
curl -sf "${API_BASE}/api/health" | jq -e '.status == "ok"' || exit 1

# 4. 全量重置
curl -s -X POST "${API_BASE}/api/session/reset_all" -H "Content-Type: application/json" -d '{}' | jq .

# 5. 执行测试用例
curl -s -X POST "${API_BASE}/api/chat" \
    -H "Content-Type: application/json" \
    -d '{"message": "你好", "wait_complete": true, "timeout_ms": 60000}' \
    | jq '{status, reply, duration_ms, input_tokens, output_tokens}'
```

---

## 7. 错误处理

### 7.1 通用错误响应格式

```json
{
    "error": {
        "code": "INVALID_PARAM",
        "message": "message is required"
    }
}
```

HTTP 状态码：

| 状态码 | 含义 |
|--------|------|
| 200 | 成功（含 status=error 的业务级错误） |
| 400 | 请求参数错误 |
| 404 | 资源不存在 |
| 500 | 服务内部错误 |
| 503 | 服务未就绪 |

### 7.2 常见问题

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| `No USB device connected` | 设备未连接或未授权 | USB 连接设备，开启 ADB 调试，手机上点击"允许" |
| `Server unreachable` | WebServer 未启动 | 执行广播启动 WebServer |
| `Connection refused` (WSL2) | Windows ADB server 未运行 | 启动 Windows `adb.exe start-server` |
| `Connection refused` (端口) | 端口转发未建立或绑定在错误地址 | WSL2 需设置 `netsh portproxy` |
| Timeout | Agent 执行超时 | 增大 `timeout_ms` 参数 |
| `jq` not found | 缺少依赖 | `apt install jq` |
| `unauthorized` | 手机未授权 USB 调试 | 手机上点击"允许 USB 调试" |

### 7.3 WSL2 专属问题

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| `adb devices` 无设备 | WSL2 无法直接访问 USB | 使用 Windows `adb.exe` 包装器 |
| `curl localhost:port` 无响应 | WSL2 的 localhost 与 Windows 隔离 | 通过 Windows 宿主机 IP 访问 |
| `netsh portproxy` 不生效 | 需要管理员权限 | 以管理员身份运行 `cmd.exe` |
| WSL2 重启后 portproxy 丢失 | netsh 配置不持久 | 每次重启后重新设置，或加入启动脚本 |

---

## 8. API 版本历史

| 版本 | 日期 | 主要变更 |
|------|------|----------|
| v1.15.1 | 2026-08-04 | 恢复 `/api/newConversation` 端点；trajectory 新增 `model` 字段 |
| v1.14.1 | - | 新增 UI 域会话 API 4 端点；移除旧 `newConversation`（v1.15.1 已恢复） |
| v1.13.0 | - | Response 新增 `cache_read` 字段 |
| v1.12.1 | - | 新增 start_memory 评测端点群（8 个） |
| v1.12.0 | - | `build_initial_messages` 新增 `openid` 字段 |
| v1.11.0 | - | 补全注入 gap，新增 `skill_activated_tools` |
| v1.10.1 | - | sync_ui 模式 session 管理对齐 |
| v1.10.0 | - | Response 新增 `cost` 字段 |
| v1.9.2 | - | `/api/brief/step` 新增 `run` step |
| v1.9.0 | - | Response 新增 `input_tokens`/`output_tokens` |
| v1.8.0 | - | `build_initial_messages` 支持历史注入 |
| v1.7.0 | - | 新增初始消息构建 API |

> 完整 API 规范参见：`blue_claw/module_claw_acp/doc/blueclaw-eval-api-spec.md`
