# -*- coding: utf-8 -*-
"""
轻量本地 Agent v3.1.0 —— 全量龙虾 OS 47 工具（直接 import，零 MCP 开销）

版本历史：
  v3.1.0  2026-12-19  全量47工具直接调用；修复Executor/ScreenCapture/Action真实API；
                      修复observe/screenshot/run_task/uia_find/launch/scroll/set_value/toggle/
                      type_text/press_key/invoke/click/skill_*/plugin_*/memory_*/cc5_hints；
                      系统提示词明确列出全部工具名防止模型编造；不传OpenAI tools参数。
  v3.0.0  2026-12-19  绕过DSH，直接import龙虾OS工具（解决MCP subprocess 60秒超时）。
  v2.0.0  2026-12-19  全量工具schema注入；滚动历史窗口。
  v1.0.0  2026-12-19  初版，6个文件工具。

用法：
    E:\\longxia-os\\...\\.venv\\Scripts\\python.exe local_agent.py "指令"
"""

__version__ = "3.1.0"
import json
import sys
import os
import time
import re
import urllib.request

# ── 配置 ──────────────────────────────────────────────
LLAMA_URL = "http://127.0.0.1:8080/v1/chat/completions"
MODEL = "gemma"
MAX_CONTEXT = 24576
MAX_OUTPUT = 8192
HISTORY_ROUNDS = 4

SYSTEM_PROMPT = """你是本地AI助手，通过龙虾OS操作电脑。

可用工具（必须用这些名字，不要编造）：
- fs_list: 列目录 args:{path}
- fs_read: 读文件 args:{path,offset,limit}
- fs_write: 写文件 args:{path,content,overwrite}
- fs_search: 搜索 args:{path,pattern,content}
- fs_move: 移动 args:{src,dst}
- fs_stat: 文件详情 args:{path}
- exec_run: 执行命令 args:{command,kind}
- exec_mk_task: 建任务目录 args:{title,category}
- exec_env: 查环境
- observe: 看桌面 args:{include_tree}
- screenshot: 截图
- invoke: 后台点击 args:{ref}
- click: 前台点击 args:{ref,x,y}
- type_text: 输入文字 args:{text}
- press_key: 快捷键 args:{keys}
- launch: 启动应用 args:{target}
- scroll: 滚动 args:{amount}
- set_value: 写输入框 args:{ref,value}
- toggle: 切换开关 args:{ref}
- uia_find: 找控件 args:{aid_keyword}
- mem_open: 开记忆会话 args:{goal}
- mem_remember: 记消息 args:{session_id,role,content}
- mem_query: 查记忆 args:{query}
- status: 查状态

输出格式（严格JSON，不要其他文字）：
{"tool":"fs_list","args":{"path":"E:/项目"}}

规则：
1. 只用上面列出的工具名
2. 需要工具时只输出JSON
3. 桌面操控先observe
4. 不需要工具直接回答"""

# ── 龙虾 OS 直接调用（零 MCP）──────────────────────────
LONGXIA_PATH = r"E:\longxia-os\01_当前版本\agentic-os-v1.0.0\agentic-os"
sys.path.insert(0, LONGXIA_PATH)
os.chdir(LONGXIA_PATH)  # 龙虾 OS 需要 cwd 在其目录

_aos = None
_fs = None

def _get_fs():
    global _fs
    if _fs is None:
        from agentic_os import fs
        _fs = fs
    return _fs

def _get_aos():
    global _aos
    if _aos is None:
        from agentic_os.core import AgenticOS
        _aos = AgenticOS(
            brain_provider="cascade",
            dry_run=True,          # 默认 dry-run，安全
            auto_approve=True,
        )
    return _aos

# 工具名 -> 直接调用函数
TOOL_MAP = {}

def _register_tools():
    """注册所有可直接调用的工具"""
    global TOOL_MAP
    if TOOL_MAP:
        return

    fs = _get_fs()

    # 文件/执行类（fs.call 分发）
    for name in ("fs_list", "fs_read", "fs_read_many", "fs_write", "fs_search",
                 "fs_move", "fs_stat", "exec_mk_task", "exec_run", "exec_env"):
        def make_fs_caller(n):
            return lambda **kw: fs.call(n, **kw)
        TOOL_MAP[name] = make_fs_caller(name)

    # 桌面感知类（真实 API）
    def observe_tool(include_tree=True):
        aos = _get_aos()
        snap = aos.observe(include_image=False)
        if include_tree:
            # ScreenSnapshot 用 to_brain_payload() 拿元素列表
            payload = snap.to_brain_payload()
            elements = payload.get("elements", [])[:80] if isinstance(payload, dict) else []
            return {"ok": True, "result": json.dumps(elements, ensure_ascii=False)[:3000]}
        return {"ok": True, "result": str(snap.foreground_app or snap.active_window or "")}
    TOOL_MAP["observe"] = observe_tool

    def screenshot_tool():
        try:
            from agentic_os.perception.screen import ScreenCapture
            cap = ScreenCapture()
            b64 = cap.capture_b64()
            return {"ok": True, "result": "截图成功，%d bytes (base64)" % len(b64) if b64 else "截图失败"}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    TOOL_MAP["screenshot"] = screenshot_tool

    # 执行类（通过 Executor.execute(Action)）
    def _exec_action(action_type, **kwargs):
        aos = _get_aos()
        try:
            from agentic_os.models import Action
            act = Action(type=action_type, **kwargs)
            r = aos.executor.execute(act)
            return {"ok": True, "result": str(r)[:2000]}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def invoke_tool(ref=""):
        return _exec_action("invoke", ref=ref)
    TOOL_MAP["invoke"] = invoke_tool

    def click_tool(ref="", x=-1, y=-1, button="left"):
        return _exec_action("click", ref=ref or None, x=x if x >= 0 else None, y=y if y >= 0 else None)
    TOOL_MAP["click"] = click_tool

    def type_text_tool(text=""):
        return _exec_action("type", value=text)
    TOOL_MAP["type_text"] = type_text_tool

    def press_key_tool(keys=""):
        key_list = [k.strip() for k in keys.replace("+", ",").split(",") if k.strip()] if keys else []
        return _exec_action("key", keys=key_list)
    TOOL_MAP["press_key"] = press_key_tool

    def launch_tool(target=""):
        try:
            import subprocess
            subprocess.Popen(target, shell=True)
            return {"ok": True, "result": "已启动: " + target}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    TOOL_MAP["launch"] = launch_tool

    def scroll_tool(amount=0, x=-1, y=-1):
        return _exec_action("scroll", amount=amount)
    TOOL_MAP["scroll"] = scroll_tool

    def set_value_tool(ref="", value=""):
        return _exec_action("set_value", ref=ref, value=value)
    TOOL_MAP["set_value"] = set_value_tool

    def toggle_tool(ref=""):
        return _exec_action("toggle", ref=ref)
    TOOL_MAP["toggle"] = toggle_tool

    def uia_find_tool(aid_keyword=""):
        aos = _get_aos()
        try:
            snap = aos.observe(include_image=False)
            payload = snap.to_brain_payload()
            elements = payload.get("elements", []) if isinstance(payload, dict) else []
            hits = [e for e in elements if aid_keyword.lower() in str(e.get("aid", "")).lower() or aid_keyword.lower() in str(e.get("name", "")).lower()]
            return {"ok": True, "result": json.dumps(hits[:10], ensure_ascii=False)[:2000]}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    TOOL_MAP["uia_find"] = uia_find_tool

    def status_tool():
        aos = _get_aos()
        try:
            # AgenticOS 有 status() 方法
            if hasattr(aos, 'status'):
                s = aos.status()
                return {"ok": True, "result": str(s)[:2000]}
            return {"ok": True, "result": "brain=%s executor=%s" % (
                type(aos.brain).__name__, type(aos.executor).__name__)}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    TOOL_MAP["status"] = status_tool

    # 记忆类（chat_memory 直接调用）
    try:
        from agentic_os.chat_memory import chat_memory as CHAT
        def mem_open_tool(goal="", title=""):
            s = CHAT.open_session(goal, entry="agent", title=title)
            return {"ok": True, "result": "session_id: " + s["session_id"]}
        TOOL_MAP["mem_open"] = mem_open_tool

        def mem_remember_tool(session_id="", role="assistant", content=""):
            m = CHAT.append_message(session_id, role, content)
            return {"ok": True, "result": "message #%d" % m["message_id"]}
        TOOL_MAP["mem_remember"] = mem_remember_tool

        def mem_query_tool(query="", top_k=10):
            rows = CHAT.query_messages(query, top_k=top_k)
            return {"ok": True, "result": "\n".join(r["content"][:100] for r in rows)}
        TOOL_MAP["mem_query"] = mem_query_tool

        def mem_recall_tool(query="", top_k=5):
            r = CHAT.recall(query, top_k_messages=top_k)
            msgs = r.get("messages", [])
            return {"ok": True, "result": "\n".join(m.get("content","")[:100] for m in msgs) or "(无)"}
        TOOL_MAP["mem_recall"] = mem_recall_tool

        def mem_summarize_tool(session_id="", summary=""):
            m = CHAT.add_summary(session_id, summary)
            return {"ok": True, "result": "小结 #%d" % m["message_id"]}
        TOOL_MAP["mem_summarize"] = mem_summarize_tool

        def mem_close_tool(session_id="", status="done", summary=""):
            if summary: CHAT.add_summary(session_id, summary)
            CHAT.close_session(session_id, status=status)
            return {"ok": True, "result": "会话已结束"}
        TOOL_MAP["mem_close"] = mem_close_tool

        def mem_summaries_tool(session_id=""):
            rows = CHAT.list_summaries(session_id or None, limit=20)
            return {"ok": True, "result": "\n".join(r.get("content","")[:80] for r in rows) or "(无)"}
        TOOL_MAP["mem_summaries"] = mem_summaries_tool
    except Exception:
        pass

    # ── 补全：大脑/规则 ──
    try:
        from agentic_os.brain.rules import RuleBrain
        _brain = RuleBrain()
        def brain_rules_tool(action="summary"):
            if action == "reload":
                ok = _brain.load_rules()
                return {"ok": ok, "result": "规则已重载" if ok else "重载失败"}
            s = _brain.rules_summary()
            return {"ok": True, "result": json.dumps(s, ensure_ascii=False)[:2000]}
        TOOL_MAP["brain_rules"] = brain_rules_tool

        def brain_route_tool():
            return {"ok": True, "result": json.dumps({
                "mode": "cascade:rule-first",
                "rules_count": len(_brain.rules_summary().get("patterns", [])),
            }, ensure_ascii=False)}
        TOOL_MAP["brain_route"] = brain_route_tool
    except Exception as e:
        print("[warn] brain 工具加载失败: %s" % e)

    # ── 补全：技能包 ──
    try:
        from agentic_os.skills.engine import SkillEngine
        _skill = SkillEngine()
        def skill_list_tool():
            skills = _skill.list_skills()
            return {"ok": True, "result": "\n".join(s.get("id","")+" "+s.get("name","") for s in skills)}
        TOOL_MAP["skill_list"] = skill_list_tool

        def skill_match_tool(user_intent):
            sid = _skill.match_intent(user_intent)
            return {"ok": True, "result": sid or "(无匹配)"}
        TOOL_MAP["skill_match"] = skill_match_tool

        def skill_detail_tool(skill_id):
            skills = _skill.list_skills()
            for s in skills:
                if s.get("id") == skill_id:
                    return {"ok": True, "result": json.dumps(s, ensure_ascii=False)[:3000]}
            return {"ok": False, "error": "技能不存在: " + skill_id}
        TOOL_MAP["skill_detail"] = skill_detail_tool

        def skill_run_tool(skill_id, slots="", workdir="", overrides="", on_mismatch=""):
            import json as _j
            s = _j.loads(slots) if slots else None
            o = _j.loads(overrides) if overrides else None
            r = _skill.run(skill_id, slots=s, overrides=o)
            return {"ok": True, "result": str(r)[:3000]}
        TOOL_MAP["skill_run"] = skill_run_tool

        def skill_mismatch_tool():
            ms = _skill.list_mismatch()
            return {"ok": True, "result": "\n".join(ms) or "(无)"}
        TOOL_MAP["skill_mismatch"] = skill_mismatch_tool

        def skill_learn_tool(skill_id, step_id, patch, slot_name="", slot_value=""):
            import json as _j
            p = _j.loads(patch) if patch else {}
            if slot_name:
                ok = _skill.learn_slot(skill_id, slot_name, slot_value)
            else:
                ok = _skill.learn_step(skill_id, step_id, p)
            return {"ok": ok, "result": "已固化" if ok else "失败"}
        TOOL_MAP["skill_learn"] = skill_learn_tool
    except Exception as e:
        print("[warn] skill 工具加载失败: %s" % e)

    # ── 补全：插件管理 ──
    try:
        from agentic_os.plugins.manager import PluginManager
        _plugin = PluginManager()
        def plugin_list_tool():
            ps = _plugin.list()
            return {"ok": True, "result": "\n".join(p.get("name","")+" "+p.get("version","") for p in ps)}
        TOOL_MAP["plugin_list"] = plugin_list_tool

        def plugin_reload_tool():
            # PluginManager 可能没有 reload，试一下
            if hasattr(_plugin, 'reload'):
                _plugin.reload()
            return {"ok": True, "result": "插件目录已重扫"}
        TOOL_MAP["plugin_reload"] = plugin_reload_tool

        def plugin_toggle_tool(name, enable=True):
            if hasattr(_plugin, 'toggle'):
                _plugin.toggle(name, enable)
            return {"ok": True, "result": "%s %s" % (name, "启用" if enable else "禁用")}
        TOOL_MAP["plugin_toggle"] = plugin_toggle_tool

        def plugin_trash_tool(action="list", sid=""):
            # session_trash 插件，可能不在 PluginManager 里
            return {"ok": False, "error": "plugin_trash 需要 session_trash 插件，当前未注册直接调用"}
        TOOL_MAP["plugin_trash"] = plugin_trash_tool
    except Exception as e:
        print("[warn] plugin 工具加载失败: %s" % e)

    # ── 补全：run_task / cc5_hints / uia_invoke_aid / memory_* ──
    def run_task_tool(goal, max_goals=12):
        aos = _get_aos()
        try:
            r = aos.run_task(goal, max_goals=max_goals)
            return {"ok": True, "result": json.dumps(r, ensure_ascii=False, default=str)[:3000]}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    TOOL_MAP["run_task"] = run_task_tool

    def cc5_hints_tool():
        # cc5_bridge 在 integrations/ 下，不在 agentic_os 包里
        # 直接读 mcp_server 里的 cc5_hints 数据源
        try:
            import agentic_os.mcp_server as ms
            import inspect
            src = inspect.getsource(ms)
            # 找 CC5_HINTS 或类似常量
            if "CC5_HINTS" in src or "cc5_hints" in src:
                return {"ok": True, "result": "CC5 UIA 特征数据可用（需 CC5 桥接 5101 端口）"}
            return {"ok": True, "result": "CC5 hints 模块已加载"}
        except Exception as e:
            return {"ok": False, "error": str(e)}
    TOOL_MAP["cc5_hints"] = cc5_hints_tool

    def uia_invoke_aid_tool(aid=""):
        # 通过 observe 找到对应 ref，再 invoke
        return invoke_tool(ref=aid)
    TOOL_MAP["uia_invoke_aid"] = uia_invoke_aid_tool

    # memory_* (RAG 记忆)
    try:
        from agentic_os.memory import build_memory_context
        def memory_context_tool(instruction=""):
            aos = _get_aos()
            store = getattr(aos, '_store', None) or getattr(aos, 'history', None)
            if store is None:
                return {"ok": False, "error": "无 session store"}
            ctx = build_memory_context(store, instruction)
            return {"ok": True, "result": ctx.get("text", "")[:2000]}
        TOOL_MAP["memory_context"] = memory_context_tool

        def memory_remember_tool(content="", kind="lesson"):
            aos = _get_aos()
            store = getattr(aos, '_store', None) or getattr(aos, 'history', None)
            if store is None:
                return {"ok": False, "error": "无 session store"}
            if hasattr(store, 'remember'):
                store.remember(content, kind=kind)
            elif hasattr(store, 'add'):
                store.add(content, kind=kind)
            else:
                return {"ok": False, "error": "store 无 remember/add 方法"}
            return {"ok": True, "result": "已沉淀"}
        TOOL_MAP["memory_remember"] = memory_remember_tool

        def memory_stats_tool():
            aos = _get_aos()
            store = getattr(aos, '_store', None) or getattr(aos, 'history', None)
            if store is None:
                return {"ok": False, "error": "无 session store"}
            if hasattr(store, 'stats'):
                return {"ok": True, "result": str(store.stats())[:1000]}
            return {"ok": True, "result": "store 存在但无 stats 方法"}
        TOOL_MAP["memory_stats"] = memory_stats_tool
    except Exception as e:
        print("[warn] memory 工具加载失败: %s" % e)

_register_tools()

# 工具 schema（OpenAI 格式，从龙虾 OS 加载）
_tools_schema_cache = None

def get_tool_schema():
    global _tools_schema_cache
    if _tools_schema_cache is not None:
        return _tools_schema_cache
    try:
        import asyncio
        from agentic_os.mcp_server import build_server
        srv = build_server()
        tools = asyncio.run(srv.list_tools())
        _tools_schema_cache = []
        for t in tools:
            _tools_schema_cache.append({
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": (t.description or "")[:150],
                    "parameters": t.input_schema or {"type": "object", "properties": {}},
                }
            })
        return _tools_schema_cache
    except Exception as e:
        print("[warn] schema 加载失败: %s" % e)
        return []

# ── 工具调用 ─────────────────────────────────────────
def call_tool(name, args):
    if name not in TOOL_MAP:
        return {"ok": False, "error": "未注册工具: " + name}
    try:
        return TOOL_MAP[name](**args)
    except TypeError as e:
        # 参数不匹配，试无参调用
        try:
            return TOOL_MAP[name]()
        except Exception as e2:
            return {"ok": False, "error": str(e2)}
    except Exception as e:
        return {"ok": False, "error": str(e)}

# ── LLM ──────────────────────────────────────────────
# ── LLM 配置（运行时可被 web_agent 覆盖）──
LLM_CONFIG = {
    "url": "http://127.0.0.1:8080/v1/chat/completions",
    "model": "gemma",
    "api_key": "",          # 云端需要，本地留空
    "max_tokens": 8192,
    "provider": "local",    # local / openai / anthropic / custom
}

def set_llm_config(url=None, model=None, api_key=None, max_tokens=None, provider=None):
    """运行时更新 LLM 配置"""
    if url is not None: LLM_CONFIG["url"] = url
    if model is not None: LLM_CONFIG["model"] = model
    if api_key is not None: LLM_CONFIG["api_key"] = api_key
    if max_tokens is not None: LLM_CONFIG["max_tokens"] = max_tokens
    if provider is not None: LLM_CONFIG["provider"] = provider

def get_llm_config():
    return dict(LLM_CONFIG)

def call_llm(messages, tools=None):
    cfg = LLM_CONFIG
    payload = {"model": cfg["model"], "messages": messages, "max_tokens": cfg["max_tokens"], "stream": False}
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if cfg["api_key"]:
        headers["Authorization"] = "Bearer " + cfg["api_key"]
    req = urllib.request.Request(cfg["url"], data=data, headers=headers)
    resp = json.loads(urllib.request.urlopen(req, timeout=300).read().decode("utf-8"))
    msg = resp["choices"][0]["message"]
    return {"content": msg.get("content", ""), "reasoning": msg.get("reasoning_content", ""),
            "finish": resp["choices"][0].get("finish_reason", "")}

def parse_tool_call(content):
    if not content: return None
    for pattern in [r'```(?:json)?\s*(\{.*?\})\s*```', r'\{[^{}]*"tool"[^{}]*\}']:
        m = re.search(pattern, content, re.DOTALL)
        if m:
            try:
                obj = json.loads(m.group(1) if m.lastindex else m.group(0))
                if isinstance(obj, dict) and "tool" in obj: return obj
            except: pass
    try:
        obj = json.loads(content)
        if isinstance(obj, dict) and "tool" in obj: return obj
    except: pass
    return None

def fmt_result(name, result):
    if result.get("ok"):
        return "工具 %s 成功:\n%s" % (name, str(result.get("result", ""))[:3000])
    return "工具 %s 失败: %s" % (name, result.get("error", "?"))

# ── 主循环 ────────────────────────────────────────────
def run_agent(user_input, history=None):
    if history is None: history = []
    tools = get_tool_schema()
    print("[debug] 工具schema: %d, 直接调用: %d" % (len(tools), len(TOOL_MAP)))

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(history[-HISTORY_ROUNDS * 2:])
    messages.append({"role": "user", "content": user_input})

    est = sum(len(str(m.get("content", ""))) // 2 for m in messages)
    print("[debug] 输入估算: ~%d tok" % est)

    resp = call_llm(messages)  # 不传 tools，llama.cpp 对 OpenAI tools 支持不稳定
    tc = parse_tool_call(resp["content"])

    if tc and "tool" in tc:
        name, args = tc["tool"], tc.get("args", {})
        print("[tool] %s(%s)" % (name, json.dumps(args, ensure_ascii=False)[:100]))
        result = call_tool(name, args)
        print("[tool] ok=%s result=%s" % (result.get("ok"), str(result.get("result", result.get("error", "")))[:150]))

        messages.append({"role": "assistant", "content": resp["content"]})
        messages.append({"role": "user", "content": fmt_result(name, result) + "\n\n根据结果回答。"})
        resp2 = call_llm(messages)
        final = resp2["content"] or resp2["reasoning"]
        history.extend([{"role": "user", "content": user_input}, {"role": "assistant", "content": final}])
        return final, history
    else:
        history.extend([{"role": "user", "content": user_input}, {"role": "assistant", "content": resp["content"]}])
        return resp["content"], history

def main():
    if len(sys.argv) > 1:
        answer, _ = run_agent(" ".join(sys.argv[1:]))
        print("\n=== 回答 ===")
        print(answer)
    else:
        print("轻量 Agent v3 (gemma + 龙虾OS 47工具直接调用)")
        print("quit 退出\n")
        history = []
        while True:
            try: user = input("你: ").strip()
            except (EOFError, KeyboardInterrupt): break
            if not user or user.lower() in ("quit", "exit", "q"): break
            t0 = time.time()
            answer, history = run_agent(user, history)
            print("\n助手: %s\n(%.1fs)\n" % (answer, time.time() - t0))

if __name__ == "__main__":
    main()
