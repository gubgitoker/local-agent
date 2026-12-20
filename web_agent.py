# -*- coding: utf-8 -*-
"""
Gemma Agent Web UI v2.0.0
SQLite 持久化 + 多对话 + 字体/背景调节 + 对话管理

启动：E:\\longxia-os\\...\\.venv\\Scripts\\python.exe web_agent.py
访问：http://127.0.0.1:8081
"""
import json, sys, os, time, re, uuid, sqlite3, subprocess
import urllib.request
import asyncio

AGENT_DIR = r"E:\program\local-agent"
LONGXIA_PATH = r"E:\longxia-os\01_当前版本\agentic-os-v1.0.0\agentic-os"
DB_PATH = os.path.join(AGENT_DIR, "chat_history.db")
sys.path.insert(0, AGENT_DIR)
os.chdir(LONGXIA_PATH)

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse
import uvicorn

app = FastAPI(title="Gemma Agent Web UI")

import importlib.util
spec = importlib.util.spec_from_file_location("la", os.path.join(AGENT_DIR, "local_agent.py"))
la = importlib.util.module_from_spec(spec)
spec.loader.exec_module(la)

__version__ = "2.0.0"

# ── SQLite 持久化 ──────────────────────────────────────
def init_db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS conversations (
        id TEXT PRIMARY KEY, title TEXT DEFAULT '新对话',
        created_at REAL, updated_at REAL, deleted INTEGER DEFAULT 0)""")
    con.execute("""CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id TEXT,
        role TEXT, content TEXT, tool_calls TEXT,
        created_at REAL, FOREIGN KEY(conv_id) REFERENCES conversations(id))""")
    con.execute("CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conv_id, created_at)")
    con.commit(); con.close()

def db_query(sql, params=(), one=False):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.execute(sql, params)
    rows = [dict(r) for r in cur.fetchall()]
    con.commit(); con.close()
    return (rows[0] if rows else None) if one else rows

def db_exec(sql, params=()):
    con = sqlite3.connect(DB_PATH); con.execute(sql, params); con.commit(); con.close()

init_db()

# ── HTML ───────────────────────────────────────────────
HTML_PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Gemma Agent</title>
<style>
:root {
  --font-size: 14px;
  --bg-main: #1a1a2e;
  --bg-panel: #16213e;
  --bg-msg-user: #0f3460;
  --bg-msg-ai: #16213e;
  --text: #eee;
  --accent: #e94560;
  --border: #0f3460;
}
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif; font-size:var(--font-size); background:var(--bg-main); color:var(--text); height:100vh; display:flex; overflow:hidden; }

/* ── 侧栏 ── */
.sidebar { width:260px; background:var(--bg-panel); border-right:1px solid var(--border); display:flex; flex-direction:column; flex-shrink:0; }
.sidebar-header { padding:12px; border-bottom:1px solid var(--border); display:flex; gap:8px; }
.sidebar-header button { flex:1; padding:8px; border:none; border-radius:6px; cursor:pointer; font-size:13px; }
.btn-new { background:var(--accent); color:#fff; }
.btn-new:hover { background:#c81e45; }
.conv-list { flex:1; overflow-y:auto; padding:8px; }
.conv-item { padding:10px 12px; border-radius:8px; cursor:pointer; margin-bottom:4px; display:flex; align-items:center; gap:8px; transition:background .15s; }
.conv-item:hover { background:rgba(255,255,255,.05); }
.conv-item.active { background:var(--bg-msg-user); }
.conv-item .title { flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:13px; }
.conv-item .time { font-size:10px; color:#666; }
.conv-item .actions { display:none; gap:4px; }
.conv-item:hover .actions { display:flex; }
.conv-item .actions button { background:none; border:none; color:#888; cursor:pointer; font-size:14px; padding:2px 4px; }
.conv-item .actions button:hover { color:var(--accent); }

/* ── 主区域 ── */
.main { flex:1; display:flex; flex-direction:column; min-width:0; }
.topbar { padding:10px 16px; background:var(--bg-panel); border-bottom:1px solid var(--border); display:flex; align-items:center; justify-content:space-between; }
.topbar h1 { font-size:16px; color:var(--accent); }
.topbar .info { font-size:11px; color:#888; }
.settings-btn { background:none; border:1px solid var(--border); border-radius:6px; color:#aaa; padding:4px 10px; cursor:pointer; font-size:12px; }
.settings-btn:hover { border-color:var(--accent); color:var(--accent); }

/* ── 聊天区 ── */
.chat { flex:1; overflow-y:auto; padding:16px; display:flex; flex-direction:column; gap:10px; }
.msg { max-width:85%; padding:10px 14px; border-radius:12px; line-height:1.6; white-space:pre-wrap; word-break:break-word; }
.msg.user { align-self:flex-end; background:var(--bg-msg-user); }
.msg.assistant { align-self:flex-start; background:var(--bg-msg-ai); border:1px solid var(--border); }
.msg.tool { align-self:flex-start; background:var(--bg-main); border:1px solid var(--accent); font-size:12px; color:#aaa; max-width:90%; }
.msg .label { font-size:10px; color:#666; margin-bottom:4px; }

/* ── 输入区 ── */
.input-area { padding:12px 16px; background:var(--bg-panel); border-top:1px solid var(--border); display:flex; gap:10px; }
.input-area textarea { flex:1; background:var(--bg-main); border:1px solid var(--border); border-radius:8px; padding:10px; color:var(--text); font-size:var(--font-size); resize:none; height:48px; font-family:inherit; }
.input-area textarea:focus { outline:none; border-color:var(--accent); }
.input-area button { background:var(--accent); border:none; border-radius:8px; padding:0 24px; color:#fff; font-size:14px; cursor:pointer; }
.input-area button:disabled { background:#555; cursor:not-allowed; }

/* ── 设置面板 ── */
.settings-panel { display:none; position:fixed; top:50px; right:16px; width:280px; background:var(--bg-panel); border:1px solid var(--border); border-radius:12px; padding:16px; z-index:100; box-shadow:0 8px 32px rgba(0,0,0,.5); }
.settings-panel.show { display:block; }
.settings-panel h3 { font-size:14px; margin-bottom:12px; color:var(--accent); }
.setting-row { margin-bottom:12px; }
.setting-row label { display:block; font-size:12px; color:#888; margin-bottom:4px; }
.setting-row input[type=range] { width:100%; }
.setting-row input[type=color] { width:40px; height:28px; border:none; cursor:pointer; }
.setting-row select { width:100%; padding:6px; background:var(--bg-main); color:var(--text); border:1px solid var(--border); border-radius:6px; }
.preset-colors { display:flex; gap:6px; margin-top:6px; }
.preset-colors .swatch { width:24px; height:24px; border-radius:4px; cursor:pointer; border:2px solid transparent; }
.preset-colors .swatch:hover, .preset-colors .swatch.active { border-color:var(--accent); }

/* ── 重命名弹窗 ── */
.modal-overlay { display:none; position:fixed; inset:0; background:rgba(0,0,0,.6); z-index:200; align-items:center; justify-content:center; }
.modal-overlay.show { display:flex; }
.modal { background:var(--bg-panel); border:1px solid var(--border); border-radius:12px; padding:20px; width:320px; }
.modal h3 { font-size:14px; margin-bottom:12px; }
.modal input { width:100%; padding:8px; background:var(--bg-main); border:1px solid var(--border); border-radius:6px; color:var(--text); font-size:14px; margin-bottom:12px; }
.modal .btns { display:flex; gap:8px; justify-content:flex-end; }
.modal .btns button { padding:6px 16px; border:none; border-radius:6px; cursor:pointer; font-size:13px; }
.modal .btn-ok { background:var(--accent); color:#fff; }
.modal .btn-cancel { background:#333; color:#aaa; }
</style>
</head>
<body>

<!-- 侧栏 -->
<div class="sidebar">
  <div class="sidebar-header">
    <button class="btn-new" onclick="newConv()">+ 新对话</button>
  </div>
  <div class="conv-list" id="convList"></div>
</div>

<!-- 主区域 -->
<div class="main">
  <div class="topbar">
    <h1>Gemma Agent <span style="font-size:11px;color:#888">v__VER__</span></h1>
    <div style="display:flex;align-items:center;gap:10px">
      <span class="info" id="status">连接中...</span>
      <button class="settings-btn" onclick="toggleSettings()">⚙ 设置</button>
    </div>
  </div>
  <div class="chat" id="chat"></div>
  <div class="input-area">
    <textarea id="input" placeholder="输入指令..." onkeydown="if(event.key=='Enter'&&!event.shiftKey){event.preventDefault();send()}"></textarea>
    <button id="btn" onclick="send()">发送</button>
    <button id="stopBtn" onclick="stopThinking()" style="display:none;background:#ff6b6b">⏹ 停止</button>
  </div>
</div>

<!-- 设置面板 -->
<div class="settings-panel" id="settingsPanel">
  <h3>显示设置</h3>
  <div class="setting-row">
    <label>字体大小: <span id="fsVal">14</span>px</label>
    <input type="range" min="12" max="24" value="14" oninput="setFontSize(this.value)">
  </div>
  <div class="setting-row">
    <label>背景颜色</label>
    <input type="color" value="#1a1a2e" oninput="setBg(this.value)">
    <div class="preset-colors">
      <div class="swatch active" style="background:#1a1a2e" onclick="setBg('#1a1a2e',this)"></div>
      <div class="swatch" style="background:#0d1117" onclick="setBg('#0d1117',this)"></div>
      <div class="swatch" style="background:#1e1e2e" onclick="setBg('#1e1e2e',this)"></div>
      <div class="swatch" style="background:#2d2d2d" onclick="setBg('#2d2d2d',this)"></div>
      <div class="swatch" style="background:#f5f5f5" onclick="setBg('#f5f5f5',this)"></div>
      <div class="swatch" style="background:#fffde7" onclick="setBg('#fffde7',this)"></div>
    </div>
  </div>
  <div class="setting-row">
    <label>文字颜色</label>
    <select onchange="setTextColor(this.value)">
      <option value="#eee">浅色（默认）</option>
      <option value="#1a1a1a">深色</option>
      <option value="#333">深灰</option>
    </select>
  </div>
  <div class="setting-row">
    <label>字体</label>
    <select onchange="setFont(this.value)">
      <option value="-apple-system,'Segoe UI','Microsoft YaHei',sans-serif">系统默认</option>
      <option value="'Microsoft YaHei',sans-serif">微软雅黑</option>
      <option value="'SimHei',sans-serif">黑体</option>
      <option value="'KaiTi',serif">楷体</option>
      <option value="Consolas,'Courier New',monospace">等宽</option>
    </select>
  </div>

  <hr style="border-color:var(--border);margin:14px 0">
  <h3>模型 / 云端 API</h3>
  <div class="setting-row">
    <label>当前模型</label>
    <div id="curModel" style="font-size:12px;color:var(--accent)">加载中...</div>
  </div>
  <div class="setting-row">
    <label>服务商</label>
    <select id="cfgProvider" onchange="onProviderChange()">
      <option value="local">本地 (llama-server)</option>
      <option value="openai">OpenAI 兼容</option>
      <option value="anthropic">Anthropic (Claude)</option>
      <option value="custom">自定义</option>
    </select>
  </div>
  <div class="setting-row" id="rowUrl">
    <label>API 地址</label>
    <input type="text" id="cfgUrl" style="width:100%;padding:6px;background:var(--bg-main);color:var(--text);border:1px solid var(--border);border-radius:6px;font-size:12px" placeholder="http://127.0.0.1:8080/v1/chat/completions">
  </div>
  <div class="setting-row" id="rowKey" style="display:none">
    <label>API Key</label>
    <input type="password" id="cfgKey" style="width:100%;padding:6px;background:var(--bg-main);color:var(--text);border:1px solid var(--border);border-radius:6px;font-size:12px" placeholder="sk-...">
  </div>
  <div class="setting-row">
    <label>模型名称</label>
    <input type="text" id="cfgModel" style="width:100%;padding:6px;background:var(--bg-main);color:var(--text);border:1px solid var(--border);border-radius:6px;font-size:12px" placeholder="gemma">
  </div>
  <div class="setting-row">
    <label>最大输出 tokens: <span id="mtVal">8192</span></label>
    <input type="range" id="cfgMaxTok" min="1024" max="32768" step="1024" value="8192" oninput="document.getElementById('mtVal').textContent=this.value">
  </div>
  <div class="setting-row" style="display:flex;gap:8px">
    <button onclick="saveApiConfig()" style="flex:1;padding:8px;background:var(--accent);border:none;border-radius:6px;color:#fff;cursor:pointer;font-size:13px">保存配置</button>
    <button onclick="testApiConfig()" style="flex:1;padding:8px;background:#333;border:1px solid var(--border);border-radius:6px;color:#aaa;cursor:pointer;font-size:13px">测试连接</button>
  </div>
  <div id="apiTestResult" style="font-size:11px;color:#888;margin-top:6px"></div>
</div>

<!-- 重命名弹窗 -->
<div class="modal-overlay" id="renameModal">
  <div class="modal">
    <h3>重命名对话</h3>
    <input type="text" id="renameInput" onkeydown="if(event.key=='Enter')confirmRename()">
    <div class="btns">
      <button class="btn-cancel" onclick="closeRename()">取消</button>
      <button class="btn-ok" onclick="confirmRename()">确定</button>
    </div>
  </div>
</div>

<script>
let ws, currentConv = null, convCache = [];

// ── 初始化 ──
async function init() {
  await loadConvs();
  if (convCache.length === 0) await newConv();
  else selectConv(convCache[0].id);
  connect();
  loadSettings();
}

// ── 对话列表 ──
async function loadConvs() {
  const r = await fetch('/api/conversations');
  convCache = await r.json();
  renderConvList();
}

function renderConvList() {
  const el = document.getElementById('convList');
  el.innerHTML = convCache.map(c => `
    <div class="conv-item ${c.id===currentConv?'active':''}" onclick="selectConv('${c.id}')">
      <div style="flex:1;min-width:0">
        <div class="title">${esc(c.title)}</div>
        <div class="time">${fmtTime(c.updated_at)}</div>
      </div>
      <div class="actions">
        <button title="重命名" onclick="event.stopPropagation();openRename('${c.id}')">✏</button>
        <button title="打开文件夹" onclick="event.stopPropagation();openFolder('${c.id}')">📁</button>
        <button title="删除" onclick="event.stopPropagation();deleteConv('${c.id}')">🗑</button>
      </div>
    </div>`).join('');
}

function fmtTime(ts) {
  const d = new Date(ts*1000);
  const now = new Date();
  if (d.toDateString() === now.toDateString()) return d.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'});
  return d.toLocaleDateString('zh-CN',{month:'numeric',day:'numeric'});
}

// ── 对话操作 ──
async function newConv() {
  const r = await fetch('/api/conversations', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({title:'新对话'})});
  const c = await r.json();
  await loadConvs();
  selectConv(c.id);
}

async function selectConv(id) {
  currentConv = id;
  renderConvList();
  document.getElementById('chat').innerHTML = '';
  const r = await fetch('/api/conversations/' + id + '/messages');
  const msgs = await r.json();
  msgs.forEach(m => {
    if (m.role === 'user') addMsg('user', m.content);
    else if (m.role === 'tool') addMsg('tool', m.content);
    else addMsg('assistant', m.content);
  });
}

let renameTarget = null;
function openRename(id) {
  renameTarget = id;
  const c = convCache.find(x => x.id === id);
  document.getElementById('renameInput').value = c ? c.title : '';
  document.getElementById('renameModal').classList.add('show');
  document.getElementById('renameInput').focus();
}
function closeRename() { document.getElementById('renameModal').classList.remove('show'); }
async function confirmRename() {
  if (!renameTarget) return;
  const title = document.getElementById('renameInput').value.trim() || '新对话';
  await fetch('/api/conversations/' + renameTarget, {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify({title})});
  closeRename();
  await loadConvs();
}

async function deleteConv(id) {
  if (!confirm('确定删除此对话？')) return;
  await fetch('/api/conversations/' + id, {method:'DELETE'});
  if (currentConv === id) {
    const idx = convCache.findIndex(c => c.id === id);
    convCache = convCache.filter(c => c.id !== id);
    if (convCache.length > 0) selectConv(convCache[Math.max(0,idx-1)].id);
    else await newConv();
  }
  await loadConvs();
}

async function openFolder(id) {
  await fetch('/api/open-folder/' + id, {method:'POST'});
}

// ── 聊天 ──
function addMsg(role, text) {
  const div = document.createElement('div');
  div.className = 'msg ' + role;
  const labels = {user:'你', assistant:'助手', tool:'🔧 工具'};
  div.innerHTML = '<div class="label">' + (labels[role]||role) + '</div>' + esc(text);
  document.getElementById('chat').appendChild(div);
  document.getElementById('chat').scrollTop = 99999;
}

function esc(t) { const d=document.createElement('div'); d.textContent=t; return d.innerHTML; }

function send() {
  const text = document.getElementById('input').value.trim();
  if (!text || !currentConv || !ws || ws.readyState !== 1) return;
  addMsg('user', text);
  document.getElementById('input').value = '';
  setThinking(true);
  ws.send(JSON.stringify({type:'chat', conv_id:currentConv, text}));
}

function setThinking(on) {
  const btn = document.getElementById('btn');
  const stop = document.getElementById('stopBtn');
  const status = document.getElementById('status');
  if (on) {
    btn.style.display = 'none';
    stop.style.display = 'block';
    status.textContent = '思考中...';
  } else {
    btn.style.display = 'block';
    stop.style.display = 'none';
    status.textContent = '已连接';
    btn.disabled = false;
    document.getElementById('input').focus();
  }
}

function stopThinking() {
  if (ws && ws.readyState === 1) {
    ws.send(JSON.stringify({type:'stop'}));
  }
  setThinking(false);
  addMsg('tool', '⏹ 已停止生成');
}

// ── WebSocket ──
function connect() {
  ws = new WebSocket('ws://' + location.host + '/ws');
  ws.onopen = () => { document.getElementById('status').textContent = '已连接'; };
  ws.onclose = () => { document.getElementById('status').textContent = '断开，3秒后重连'; setTimeout(connect, 3000); };
  ws.onmessage = (e) => {
    const d = JSON.parse(e.data);
    if (d.type === 'tool') addMsg('tool', d.name + ': ' + (d.result||'').slice(0,400));
    else if (d.type === 'answer') {
      addMsg('assistant', d.text);
      document.getElementById('btn').disabled = false;
      document.getElementById('status').textContent = '已连接';
      loadConvs(); // 刷新标题（可能自动命名了）
    }
  };
}

// ── 设置 ──
function toggleSettings() { document.getElementById('settingsPanel').classList.toggle('show'); }

function setFontSize(v) {
  document.documentElement.style.setProperty('--font-size', v+'px');
  document.getElementById('fsVal').textContent = v;
  saveSettings({fontSize:v});
}
function setBg(c, el) {
  document.documentElement.style.setProperty('--bg-main', c);
  document.documentElement.style.setProperty('--bg-panel', adjustBrightness(c, -10));
  document.documentElement.style.setProperty('--bg-msg-user', adjustBrightness(c, 15));
  document.documentElement.style.setProperty('--bg-msg-ai', adjustBrightness(c, -5));
  if (el) { document.querySelectorAll('.swatch').forEach(s=>s.classList.remove('active')); el.classList.add('active'); }
  saveSettings({bg:c});
}
function setTextColor(c) {
  document.documentElement.style.setProperty('--text', c);
  saveSettings({textColor:c});
}
function setFont(f) {
  document.body.style.fontFamily = f;
  saveSettings({font:f});
}

function adjustBrightness(hex, pct) {
  const num = parseInt(hex.slice(1), 16);
  const r = Math.min(255, Math.max(0, (num >> 16) + pct));
  const g = Math.min(255, Math.max(0, ((num >> 8) & 0xff) + pct));
  const b = Math.min(255, Math.max(0, (num & 0xff) + pct));
  return '#' + ((r<<16)|(g<<8)|b).toString(16).padStart(6,'0');
}

function saveSettings(s) {
  const cur = JSON.parse(localStorage.getItem('gemmaSettings') || '{}');
  Object.assign(cur, s);
  localStorage.setItem('gemmaSettings', JSON.stringify(cur));
}
function loadSettings() {
  const s = JSON.parse(localStorage.getItem('gemmaSettings') || '{}');
  if (s.fontSize) { setFontSize(s.fontSize); document.querySelector('input[type=range]').value = s.fontSize; }
  if (s.bg) setBg(s.bg);
  if (s.textColor) setTextColor(s.textColor);
  if (s.font) { setFont(s.font); document.querySelector('select[onchange*="setFont"]').value = s.font; }
  loadApiConfig();
}

// ── 云端 API 配置 ──
const PROVIDER_PRESETS = {
  local:     { url: 'http://127.0.0.1:8080/v1/chat/completions', model: 'gemma', key: false },
  openai:    { url: 'https://api.openai.com/v1/chat/completions', model: 'gpt-4o', key: true },
  anthropic: { url: 'https://api.anthropic.com/v1/messages', model: 'claude-sonnet-4-20250514', key: true },
  custom:    { url: '', model: '', key: true },
};

function onProviderChange() {
  const p = document.getElementById('cfgProvider').value;
  const preset = PROVIDER_PRESETS[p] || PROVIDER_PRESETS.custom;
  document.getElementById('cfgUrl').value = preset.url;
  document.getElementById('cfgModel').value = preset.model;
  document.getElementById('rowKey').style.display = preset.key ? 'block' : 'none';
}

async function loadApiConfig() {
  try {
    const r = await fetch('/api/llm-config');
    const cfg = await r.json();
    document.getElementById('curModel').textContent = (cfg.provider||'local') + ' / ' + (cfg.model||'gemma');
    document.getElementById('cfgProvider').value = cfg.provider || 'local';
    document.getElementById('cfgUrl').value = cfg.url || '';
    document.getElementById('cfgModel').value = cfg.model || '';
    document.getElementById('cfgKey').value = cfg.api_key ? '••••••••' : '';
    document.getElementById('cfgMaxTok').value = cfg.max_tokens || 8192;
    document.getElementById('mtVal').textContent = cfg.max_tokens || 8192;
    document.getElementById('rowKey').style.display = (cfg.provider !== 'local') ? 'block' : 'none';
  } catch(e) {
    document.getElementById('curModel').textContent = '加载失败';
  }
}

async function saveApiConfig() {
  const body = {
    provider: document.getElementById('cfgProvider').value,
    url: document.getElementById('cfgUrl').value.trim(),
    model: document.getElementById('cfgModel').value.trim(),
    api_key: document.getElementById('cfgKey').value.trim(),
    max_tokens: parseInt(document.getElementById('cfgMaxTok').value),
  };
  // 如果 key 是掩码说明没改，不传
  if (body.api_key === '••••••••') delete body.api_key;
  const r = await fetch('/api/llm-config', {method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  const res = await r.json();
  document.getElementById('apiTestResult').textContent = res.ok ? '✅ 配置已保存' : '❌ ' + (res.error||'失败');
  loadApiConfig();
}

async function testApiConfig() {
  const el = document.getElementById('apiTestResult');
  el.textContent = '测试中...';
  try {
    const r = await fetch('/api/llm-test', {method:'POST'});
    const res = await r.json();
    el.textContent = res.ok ? '✅ ' + res.message : '❌ ' + res.message;
  } catch(e) {
    el.textContent = '❌ 请求失败: ' + e.message;
  }
}

// 点击其他区域关闭设置面板
document.addEventListener('click', (e) => {
  const panel = document.getElementById('settingsPanel');
  const btn = document.querySelector('.settings-btn');
  if (panel.classList.contains('show') && !panel.contains(e.target) && e.target !== btn) {
    panel.classList.remove('show');
  }
});

init();
</script>
</body>
</html>""".replace("__VER__", __version__)

# ── API 路由 ──
@app.get("/", response_class=HTMLResponse)
async def index(): return HTML_PAGE

@app.get("/api/llm-config")
async def get_llm_config():
    cfg = la.get_llm_config()
    # 隐藏真实 key，只返回是否存在
    safe = dict(cfg)
    if safe.get("api_key"):
        safe["api_key"] = "••••••••"
    return safe

@app.put("/api/llm-config")
async def set_llm_config_api(request: Request):
    body = await request.json()
    try:
        la.set_llm_config(
            url=body.get("url"),
            model=body.get("model"),
            api_key=body.get("api_key") if body.get("api_key") != "••••••••" else None,
            max_tokens=body.get("max_tokens"),
            provider=body.get("provider"),
        )
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}

@app.post("/api/llm-test")
async def test_llm():
    try:
        r = la.call_llm([{"role": "user", "content": "Reply with exactly: OK"}])
        content = (r.get("content") or r.get("reasoning") or "")[:100]
        return {"ok": True, "message": "模型回复: " + content}
    except Exception as e:
        return {"ok": False, "message": str(e)[:200]}

@app.get("/api/health")
async def health(): return {"status":"ok","version":__version__,"tools":len(la.TOOL_MAP)}

@app.get("/api/conversations")
async def list_convs():
    rows = db_query("SELECT * FROM conversations WHERE deleted=0 ORDER BY updated_at DESC")
    return rows

@app.post("/api/conversations")
async def create_conv():
    cid = str(uuid.uuid4())
    now = time.time()
    db_exec("INSERT INTO conversations (id,title,created_at,updated_at) VALUES (?,?,?,?)", (cid,"新对话",now,now))
    return {"id":cid,"title":"新对话"}

@app.delete("/api/conversations/{cid}")
async def delete_conv(cid: str):
    db_exec("UPDATE conversations SET deleted=1 WHERE id=?", (cid,))
    return {"ok":True}

@app.get("/api/conversations/{cid}/messages")
async def get_messages(cid: str):
    return db_query("SELECT role,content,created_at FROM messages WHERE conv_id=? ORDER BY created_at", (cid,))

@app.post("/api/open-folder/{cid}")
async def open_folder(cid: str):
    try:
        subprocess.Popen(['explorer', AGENT_DIR])
        return {"ok":True}
    except: return {"ok":False}

# ── WebSocket ──
import threading

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    turn_id = 0
    lock = threading.Lock()

    async def safe_send(text):
        try: await ws.send_text(text)
        except: pass

    try:
        while True:
            data = await ws.receive_text()
            msg = json.loads(data)

            if msg.get("type") == "stop":
                with lock:
                    turn_id += 1
                await safe_send(json.dumps({"type":"stopped"}))
                continue

            if msg.get("type") != "chat": continue
            user_text = msg.get("text","")
            conv_id = msg.get("conv_id")
            if not user_text or not conv_id: continue

            with lock:
                turn_id += 1
                my_turn = turn_id
            await safe_send(json.dumps({"type":"thinking"}))

            now = time.time()
            db_exec("INSERT INTO messages (conv_id,role,content,created_at) VALUES (?,?,?,?)", (conv_id,"user",user_text,now))
            conv = db_query("SELECT title FROM conversations WHERE id=?", (conv_id,), one=True)
            if conv and conv["title"] == "新对话":
                db_exec("UPDATE conversations SET title=?, updated_at=? WHERE id=?", (user_text[:20], now, conv_id))

            hist_rows = db_query("SELECT role,content FROM messages WHERE conv_id=? ORDER BY created_at DESC LIMIT ?", (conv_id, la.HISTORY_ROUNDS*2))
            hist_rows.reverse()
            history = [{"role":r["role"],"content":r["content"]} for r in hist_rows if r["role"] in ("user","assistant")]

            messages = [{"role":"system","content":la.SYSTEM_PROMPT}]
            messages.extend(history)
            messages.append({"role":"user","content":user_text})

            # ── 在后台线程跑 LLM，WS 循环继续读消息（能响应 stop）──
            result_holder = {}
            def llm_worker():
                try:
                    with lock:
                        current = turn_id
                    if current != my_turn:
                        result_holder["stopped"] = True
                        return
                    resp = la.call_llm(messages)
                    with lock:
                        current = turn_id
                    if current != my_turn:
                        result_holder["stopped"] = True
                        return
                    result_holder["resp"] = resp
                except Exception as e:
                    result_holder["error"] = str(e)

            t = threading.Thread(target=llm_worker, daemon=True)
            t.start()

            # 等线程完成（但 WS 循环不阻塞——用 asyncio 轮询）
            while t.is_alive():
                await asyncio.sleep(0.1)
                # 检查是否有新消息（stop 信号会被上面的 receive_text 处理吗？不会，因为我们在等线程）
                # 所以这里需要非阻塞检查 WS
                try:
                    data = await asyncio.wait_for(ws.receive_text(), timeout=0.05)
                    m2 = json.loads(data)
                    if m2.get("type") == "stop":
                        with lock: turn_id += 1
                        await safe_send(json.dumps({"type":"stopped"}))
                except asyncio.TimeoutError:
                    pass
                except:
                    break

            if "stopped" in result_holder:
                continue
            if "error" in result_holder:
                with lock:
                    if turn_id == my_turn:
                        await safe_send(json.dumps({"type":"answer","text":"LLM调用失败: "+result_holder["error"]}))
                continue

            resp = result_holder.get("resp")
            if not resp:
                with lock:
                    if turn_id == my_turn:
                        await safe_send(json.dumps({"type":"answer","text":"(无响应)"}))
                continue

            with lock:
                if turn_id != my_turn: continue

            tc = la.parse_tool_call(resp["content"])

            if tc and "tool" in tc:
                name, args = tc["tool"], tc.get("args",{})
                await safe_send(json.dumps({"type":"tool","name":name,"result":json.dumps(args,ensure_ascii=False)[:200]}))
                result = la.call_tool(name, args)
                tool_text = str(result.get("result", result.get("error","")))[:1000]
                await safe_send(json.dumps({"type":"tool","name":name,"result":tool_text}))
                db_exec("INSERT INTO messages (conv_id,role,content,created_at) VALUES (?,?,?,?)", (conv_id,"tool",name+": "+tool_text,time.time()))

                messages.append({"role":"assistant","content":resp["content"]})
                messages.append({"role":"user","content":la.fmt_result(name,result)+"\n\n根据结果回答。"})

                # 第二轮 LLM 也放线程
                result_holder2 = {}
                def llm_worker2():
                    try:
                        with lock:
                            current = turn_id
                        if current != my_turn:
                            result_holder2["stopped"] = True; return
                        r2 = la.call_llm(messages)
                        with lock:
                            current = turn_id
                        if current != my_turn:
                            result_holder2["stopped"] = True; return
                        result_holder2["resp"] = r2
                    except Exception as e:
                        result_holder2["error"] = str(e)

                t2 = threading.Thread(target=llm_worker2, daemon=True)
                t2.start()
                while t2.is_alive():
                    await asyncio.sleep(0.1)
                    try:
                        data = await asyncio.wait_for(ws.receive_text(), timeout=0.05)
                        m2 = json.loads(data)
                        if m2.get("type") == "stop":
                            with lock: turn_id += 1
                            await safe_send(json.dumps({"type":"stopped"}))
                    except asyncio.TimeoutError: pass
                    except: break

                if "stopped" in result_holder2: continue
                if "error" in result_holder2:
                    with lock:
                        if turn_id == my_turn:
                            await safe_send(json.dumps({"type":"answer","text":"LLM调用失败: "+result_holder2["error"]}))
                    continue
                resp2 = result_holder2.get("resp")
                if not resp2: continue
                final = resp2["content"] or resp2["reasoning"] or "(模型未生成回复，请重试或加大max_tokens)"
            else:
                final = resp["content"] or resp["reasoning"] or "(模型未生成回复)"

            with lock:
                if turn_id != my_turn: continue

            db_exec("INSERT INTO messages (conv_id,role,content,created_at) VALUES (?,?,?,?)", (conv_id,"assistant",final,time.time()))
            db_exec("UPDATE conversations SET updated_at=? WHERE id=?", (time.time(), conv_id))
            await safe_send(json.dumps({"type":"answer","text":final}))

    except WebSocketDisconnect: pass
    except Exception as e:
        try: await ws.send_text(json.dumps({"type":"answer","text":"错误: "+str(e)}))
        except: pass

# ── 重命名（用 body 参数）──\r\n@app.put("/api/conversations/{cid}")
async def rename_conv(cid: str, request: Request):
    body = await request.json()
    title = body.get("title","新对话")[:50]
    db_exec("UPDATE conversations SET title=?, updated_at=? WHERE id=?", (title, time.time(), cid))
    return {"ok":True}

if __name__ == "__main__":
    print("="*50)
    print("  Gemma Agent Web UI v%s" % __version__)
    print("  http://127.0.0.1:8081")
    print("  工具: %d | 历史: %s" % (len(la.TOOL_MAP), DB_PATH))
    print("="*50)
    uvicorn.run(app, host="127.0.0.1", port=8081, log_level="warning")
