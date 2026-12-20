# Local Agent — 本地 llama.cpp 大模型轻量智能体

本地运行 Gemma 等 GGUF 模型（llama.cpp / llama-server），通过「龙虾 OS」的 47 个工具操控电脑的轻量智能体。包含命令行版与 Web 聊天界面。

> 本仓库**不含任何密钥、聊天记录或模型文件**。密钥、数据库、日志均被 `.gitignore` 排除。

## 结构

| 文件 | 说明 |
|---|---|
| `local_agent.py` | 命令行智能体 v3.1.0：直连 llama-server（零 MCP 开销），工具 JSON 调用 |
| `web_agent.py` | Web 聊天界面 v2.0.0：FastAPI + WebSocket，SQLite 多对话持久化 |
| `llama-server-start.bat` | 启动推理引擎（带 `--api-key`，从 `llama-api-key.txt` 读取） |
| `启动Gemma并打开网页.bat` | 启动模型 + 打开 llama.cpp 自带 Web UI |
| `启动Agent网页.bat` | 启动模型 + 本智能体 Web 界面（8081） |
| `llama-api-key.example.txt` | 密钥文件模板，复制为 `llama-api-key.txt` 后填入 |

## 快速开始

1. 安装 llama.cpp 的 `llama-server.exe`，准备 GGUF 模型。
2. `cp llama-api-key.example.txt llama-api-key.txt`，填入你的 `sk-...` 密钥。
3. 编辑 bat 脚本顶部的路径变量，指向你的实际安装位置：
   - `LLAMA_DIR` — llama-server.exe 所在目录
   - `MODEL` — GGUF 模型路径
   - `AGENT_DIR` — 本仓库目录
   - `VENV` — Python 虚拟环境的 python.exe
4. 运行 `启动Agent网页.bat`，浏览器打开 `http://127.0.0.1:8081`。

## 依赖

- Python 3.11+
- `fastapi`、`uvicorn`、`websocket-client`
- 龙虾 OS（工具库；`web_agent.py` 顶部的 `AGENT_DIR` / `LONGXIA_PATH` 指向其目录）
- llama-server（OpenAI 兼容端点 `http://127.0.0.1:8080/v1/chat/completions`）

## 安全说明

- 密钥只从本地 `llama-api-key.txt` 读取（已被忽略），或运行时从 Web 界面输入，不落代码。
- `chat_history.db` 含对话记录，已被忽略，不会上传。
