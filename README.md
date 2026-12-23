# Local Agent — 轻量本地智能体

gemma 本地模型 + 龙虾 OS 47 工具的轻量 Agent，绕过 DSH，自建对话循环。

## 文件

| 文件 | 作用 |
|---|---|
| `local_agent.py` | Agent 核心（47 工具直接调用龙虾 OS，零 MCP 开销） |
| `web_agent.py` | Web 聊天界面（FastAPI，多对话+SQLite 持久化+外观设置+朗读） |
| `start_agent.ps1` | 启动脚本（llama-server + web_agent + 开浏览器） |
| `start_agent.bat` | 启动脚本（bat 版） |
| `llama-server-start.bat` | 仅启动 llama-server |

## 依赖

- llama-server（gemma 模型，OpenAI 兼容端点 http://127.0.0.1:8080）
- 龙虾 OS（E:\longxia-os\...\agentic-os，提供 47 工具）
- Python venv（fastapi + uvicorn + httpx）

## 启动

```powershell
# 完整启动（llama + agent + 浏览器）
powershell -File start_agent.ps1

# 或仅 agent（llama 已跑）
E:\longxia-os\...\ .venv\Scripts\python.exe web_agent.py
```

访问 http://127.0.0.1:8081

## 功能

- 47 工具（文件/桌面操控/执行/记忆/技能包）
- 多对话管理（新建/切换/删除/重命名）
- SQLite 持久化（chat_history.db，本地生成不上传）
- 外观设置（字体/颜色 RGB 自定义）
- 复制 + 朗读按钮（Web Speech API）
- 停止生成按钮

## 隐私

`chat_history.db`（聊天记录）、`llama-api-key.txt`（密钥）均在 `.gitignore` 中，**不会上传**。
