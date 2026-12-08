/* AgentBridge Monitor — local-first coding-agent collaboration observer. */
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const TAURI = window.__TAURI__ || null;
const invoke = async (cmd, args) => (TAURI && TAURI.core ? TAURI.core.invoke(cmd, args) : null);

/* ------------------------------------------------------------------ i18n */
const I18N = {
  zh: {
    "app.title": "AgentBridge Monitor",
    "app.subtitle": "Coding Agent 协作观察器",
    "conn.connecting": "正在连接…",
    "conn.connected": "已连接",
    "conn.error": "连接中断",
    "conn.starting": "正在启动数据层…",
    "conn.failed": "数据层启动失败",
    "metrics.running": "运行中",
    "metrics.today": "今日估算",
    "metrics.balance": "余额",
    "metrics.updated": "更新 {t}",
    "metrics.cached": "缓存 {n} 分前",
    "metrics.noSnapshot": "无快照",
    "sidebar.search": "搜索任务、项目、指令…",
    "filter.active": "活跃",
    "filter.all": "全部",
    "filter.tests": "测试",
    "list.empty": "没有匹配的任务",
    "list.count": "{n} 条 · {m} 个真实条目",
    "status.RUNNING": "运行中",
    "status.ACTIVE": "活跃",
    "status.WAITING_REVIEW": "待验收",
    "status.ACCEPTED": "已验收",
    "status.CANCELLED": "已取消",
    "status.BLOCKED": "阻塞",
    "status.INTERRUPTED": "中断",
    "status.FAILED": "失败",
    "status.FINISHED": "已结束",
    "status.SESSION": "会话",
    "empty.title": "选择左侧任务",
    "empty.desc": "这里会显示上游指令、执行过程、工具调用与验收。",
    "toolbar.all": "全部",
    "toolbar.instruction": "指令",
    "toolbar.execution": "执行",
    "toolbar.tools": "工具",
    "toolbar.compute": "计算",
    "toolbar.review": "审核",
    "toolbar.search": "在本任务中搜索…",
    "toolbar.expand": "展开全部",
    "toolbar.collapse": "折叠",
    "toolbar.latest": "↓ 最新",
    "toolbar.newMessages": "有新消息 · 跳到最新",
    "cost.button": "明细",
    "cost.title": "费用明细",
    "cost.task": "任务累计",
    "cost.requests": "请求",
    "cost.unpriced": "未定价",
    "cost.unknown": "费用未知",
    "cost.loading": "费用统计中…",
    "details.title": "任务详情",
    "details.project": "项目",
    "details.status": "状态",
    "details.session": "会话",
    "details.revision": "Revision",
    "details.sources": "数据源",
    "details.trace": "事件轨迹",
    "search.title": "全局搜索",
    "search.placeholder": "指令、工具、路径、错误、修订…",
    "search.indexing": "正在建立本地索引…",
    "search.empty": "没有匹配结果",
    "search.hint": "输入关键词开始搜索（不会上传任何内容）",
    "settings.title": "设置",
    "settings.appearance": "外观",
    "settings.theme": "主题",
    "settings.font": "字号",
    "settings.language": "语言",
    "settings.behavior": "行为",
    "settings.autoRefresh": "自动刷新",
    "settings.autoFollow": "自动跟随最新消息",
    "settings.collapseTools": "默认折叠工具输出",
    "settings.showReasoning": "显示已记录的思考",
    "settings.showCosts": "显示费用",
    "settings.showHistory": "显示历史任务",
    "settings.showTests": "显示系统测试任务",
    "settings.notifications": "系统通知",
    "settings.closeToTray": "关闭时最小化到托盘",
    "settings.sources": "数据源",
    "settings.researchRoots": "计算输出目录（每行一个）",
    "settings.demo": "无数据时使用演示数据",
    "settings.rescan": "重新扫描",
    "settings.openConfig": "打开配置目录",
    "settings.reset": "恢复默认设置",
    "settings.privacy": "隐私",
    "settings.privacyText": "只读观察：不创建任务、不审核、不执行 Shell、不修改 goal.md 或生产数据库。不读取 API Key，默认无遥测、无云同步。",
    "settings.done": "完成",
    "settings.quit": "退出应用",
    "theme.system": "跟随系统",
    "theme.dark": "深色",
    "theme.light": "浅色",
    "wizard.title": "欢迎使用 AgentBridge Monitor",
    "wizard.text": "本应用只读展示本地 Codex / DeepSeek 会话，检测到 AgentBridge 时额外展示任务协作关系。未找到任何数据源时可以使用合成演示数据。",
    "wizard.language": "语言",
    "wizard.demo": "使用演示数据",
    "wizard.done": "进入主界面",
    "export.md": "导出 Markdown",
    "export.json": "导出 JSON",
    "export.saved": "已导出到 {path}",
    "export.failed": "导出失败",
    "export.copied": "已复制",
    "mode.collaboration": "协作模式",
    "mode.standalone": "独立模式",
    "mode.demo": "演示模式",
    "mode.empty": "未连接数据源",
    "banner.demo": "当前展示的是合成演示数据，并非真实运行记录。",
    "banner.nosources": "未发现 Codex、DSH 或 AgentBridge 数据源。可在设置中指定路径，或使用演示数据。",
    "banner.partial": "部分数据源不可用：{list}",
    "source.connected": "已连接",
    "source.unconfigured": "未配置",
    "source.missing": "路径不存在",
    "source.unsupported": "格式不支持",
    "source.error": "读取失败",
    "source.empty": "空目录",
    "source.off": "未启用",
    "source.active": "使用中",
    "node.codex": "CODEX 指令",
    "node.revision": "CODEX 修订指令",
    "node.userInput": "会话输入",
    "node.deepseek": "DeepSeek 执行",
    "node.thinking": "已记录的思考（非实时推理）",
    "node.final": "执行完成",
    "node.compute": "本地计算",
    "node.external": "外部计算作业（无委派记录）",
    "node.review": "CODEX 验收",
    "node.expand": "展开",
    "node.collapse": "收起",
    "node.copy": "复制",
    "node.copied": "已复制",
    "node.copyInstruction": "复制指令",
    "node.source": "来源",
    "node.acceptance": "验收标准",
    "node.writeScope": "写入授权",
    "node.readScope": "只读范围",
    "node.workingDir": "工作目录",
    "node.context": "上游说明",
    "node.analysis": "上游分析（会话记录）",
    "node.timeUnknown": "时间未记录",
    "node.truncated": "原始记录已截断",
    "tool.args": "工具参数",
    "tool.result": "返回结果",
    "tool.exit": "退出码",
    "tool.call": "调用",
    "tool.returned": "返回",
    "tool.failed": "失败",
    "tool.done": "完成",
    "attempt.run": "本次执行",
    "attempt.turn": "turn {n}",
    "attempt.requests": "{n} 请求",
    "attempt.usage": "费用明细",
    "review.by": "by {n}",
    "review.expand": "展开审核意见",
    "usage.note": "每个 assistant 请求一条 usage；缓存命中/未命中分别计价，输出已包含推理 Token（不重复计费）；按请求时间判定高峰/空闲档。任务累计 = 各次执行 turn 之和，会话被多个 revision 复用时不重复计入。官方余额与账户扣费在顶部单独展示，与本页估算口径不同。",
    "details.noSession": "无",
    "demo.badge": "演示",
    "toast.refreshed": "已刷新",
  },
  en: {
    "app.title": "AgentBridge Monitor",
    "app.subtitle": "Local-first coding agent observer",
    "conn.connecting": "Connecting…",
    "conn.connected": "Connected",
    "conn.error": "Disconnected",
    "conn.starting": "Starting data service…",
    "conn.failed": "Data service failed",
    "metrics.running": "Running",
    "metrics.today": "Today",
    "metrics.balance": "Balance",
    "metrics.updated": "updated {t}",
    "metrics.cached": "cached {n}m ago",
    "metrics.noSnapshot": "no snapshot",
    "sidebar.search": "Search tasks, projects, instructions…",
    "filter.active": "Active",
    "filter.all": "All",
    "filter.tests": "Tests",
    "list.empty": "No matching tasks",
    "list.count": "{n} items · {m} real",
    "status.RUNNING": "Running",
    "status.ACTIVE": "Active",
    "status.WAITING_REVIEW": "Waiting review",
    "status.ACCEPTED": "Accepted",
    "status.CANCELLED": "Cancelled",
    "status.BLOCKED": "Blocked",
    "status.INTERRUPTED": "Interrupted",
    "status.FAILED": "Failed",
    "status.FINISHED": "Finished",
    "status.SESSION": "Session",
    "empty.title": "Select a task",
    "empty.desc": "Instructions, execution, tool calls and reviews appear here.",
    "toolbar.all": "All",
    "toolbar.instruction": "Instruction",
    "toolbar.execution": "Execution",
    "toolbar.tools": "Tools",
    "toolbar.compute": "Compute",
    "toolbar.review": "Review",
    "toolbar.search": "Search in this task…",
    "toolbar.expand": "Expand all",
    "toolbar.collapse": "Collapse",
    "toolbar.latest": "↓ Latest",
    "toolbar.newMessages": "New messages · jump to latest",
    "cost.button": "Details",
    "cost.title": "Usage details",
    "cost.task": "Task total",
    "cost.requests": "requests",
    "cost.unpriced": "unpriced",
    "cost.unknown": "Cost unknown",
    "cost.loading": "Calculating…",
    "details.title": "Task details",
    "details.project": "Project",
    "details.status": "Status",
    "details.session": "Session",
    "details.revision": "Revision",
    "details.sources": "Sources",
    "details.trace": "Event trace",
    "search.title": "Global search",
    "search.placeholder": "Instructions, tools, paths, errors, revisions…",
    "search.indexing": "Building local index…",
    "search.empty": "No results",
    "search.hint": "Type to search. Nothing is uploaded.",
    "settings.title": "Settings",
    "settings.appearance": "Appearance",
    "settings.theme": "Theme",
    "settings.font": "Font size",
    "settings.language": "Language",
    "settings.behavior": "Behavior",
    "settings.autoRefresh": "Auto refresh",
    "settings.autoFollow": "Follow latest messages",
    "settings.collapseTools": "Collapse tool output by default",
    "settings.showReasoning": "Show recorded reasoning",
    "settings.showCosts": "Show cost",
    "settings.showHistory": "Show history",
    "settings.showTests": "Show infrastructure test tasks",
    "settings.notifications": "System notifications",
    "settings.closeToTray": "Minimize to tray on close",
    "settings.sources": "Data sources",
    "settings.researchRoots": "Compute output roots (one per line)",
    "settings.demo": "Use demo data when nothing is found",
    "settings.rescan": "Rescan",
    "settings.openConfig": "Open config folder",
    "settings.reset": "Reset settings",
    "settings.privacy": "Privacy",
    "settings.privacyText": "Read-only observer: no task creation, no review, no shell, no changes to goal.md or the production database. API keys are never read; no telemetry, no cloud sync.",
    "settings.done": "Done",
    "settings.quit": "Quit",
    "theme.system": "System",
    "theme.dark": "Dark",
    "theme.light": "Light",
    "wizard.title": "Welcome to AgentBridge Monitor",
    "wizard.text": "This app reads local Codex and DeepSeek sessions. When an AgentBridge runtime is detected it additionally shows task collaboration. If nothing is found you can explore synthetic demo data.",
    "wizard.language": "Language",
    "wizard.demo": "Use demo data",
    "wizard.done": "Open the app",
    "export.md": "Export Markdown",
    "export.json": "Export JSON",
    "export.saved": "Saved to {path}",
    "export.failed": "Export failed",
    "export.copied": "Copied",
    "mode.collaboration": "Collaboration mode",
    "mode.standalone": "Standalone mode",
    "mode.demo": "Demo mode",
    "mode.empty": "No data source",
    "banner.demo": "Showing synthetic demo data — not a real run.",
    "banner.nosources": "No Codex, DSH or AgentBridge source found. Set paths in Settings, or use demo data.",
    "banner.partial": "Some sources are unavailable: {list}",
    "source.connected": "Connected",
    "source.unconfigured": "Not configured",
    "source.missing": "Path missing",
    "source.unsupported": "Unsupported format",
    "source.error": "Read error",
    "source.empty": "Empty",
    "source.off": "Off",
    "source.active": "Active",
    "node.codex": "CODEX INSTRUCTION",
    "node.revision": "CODEX REVISION INSTRUCTION",
    "node.userInput": "Session input",
    "node.deepseek": "DeepSeek execution",
    "node.thinking": "Recorded reasoning (not live)",
    "node.final": "Execution finished",
    "node.compute": "Local compute",
    "node.external": "External compute job (no delegation record)",
    "node.review": "CODEX REVIEW",
    "node.expand": "Expand",
    "node.collapse": "Collapse",
    "node.copy": "Copy",
    "node.copied": "Copied",
    "node.copyInstruction": "Copy instruction",
    "node.source": "Source",
    "node.acceptance": "Acceptance checks",
    "node.writeScope": "Write scope",
    "node.readScope": "Read-only scope",
    "node.workingDir": "Working directory",
    "node.context": "Upstream context",
    "node.analysis": "Upstream analysis (recorded)",
    "node.timeUnknown": "time not recorded",
    "node.truncated": "Record was truncated",
    "tool.args": "Arguments",
    "tool.result": "Result",
    "tool.exit": "exit",
    "tool.call": "call",
    "tool.returned": "returned",
    "tool.failed": "failed",
    "tool.done": "done",
    "attempt.run": "This run",
    "attempt.turn": "turn {n}",
    "attempt.requests": "{n} requests",
    "attempt.usage": "usage",
    "review.by": "by {n}",
    "review.expand": "Expand findings",
    "usage.note": "One usage record per assistant request; cache-hit and cache-miss input are priced separately, output already includes reasoning tokens. Peak/off-peak is decided per request time. Task total sums turn-level runs only, so a reused session is never double billed. Official balance and account debits are shown separately at the top.",
    "details.noSession": "none",
    "demo.badge": "demo",
    "toast.refreshed": "Refreshed",
  },
};

function t(key, vars) {
  const lang = S.settings.language || "zh";
  let text = (I18N[lang] && I18N[lang][key]) || (I18N.zh[key] || key);
  if (vars) {
    for (const [k, v] of Object.entries(vars)) text = text.replaceAll(`{${k}}`, String(v));
  }
  return text;
}

/* ------------------------------------------------------------------ state */
const DEFAULT_SETTINGS = {
  theme: "dark",
  font: "14",
  language: "zh",
  autoRefresh: true,
  interval: "5000",
  autoFollow: true,
  collapseTools: true,
  showReasoning: false,
  showCosts: true,
  showHistory: false,
  showTests: false,
  notifications: true,
  closeToTray: true,
  sidebarWidth: 304,
};

const S = {
  base: null,
  token: null,
  mode: null,
  bootstrap: null,
  entries: [],
  selected: null,
  stream: null,
  streamSig: "",
  streamReq: 0,
  itemsByKey: new Map(),
  expanded: new Set(),
  expandedTools: new Set(),
  expandedNodes: new Set(),
  pinned: new Set(JSON.parse(localStorage.getItem("abm.pinned") || "[]")),
  seen: JSON.parse(localStorage.getItem("abm.seen") || "{}"),
  notified: JSON.parse(localStorage.getItem("abm.notified") || "{}"),
  scope: "all",
  taskQuery: "",
  typeFilter: "all",
  streamQuery: "",
  follow: true,
  lastItemCount: 0,
  settings: { ...DEFAULT_SETTINGS },
  usage: null,
  searchTimer: null,
  timers: {},
  failCount: 0,
  searchIndexState: "idle",
};

/* ------------------------------------------------------------------ utils */
function esc(v) {
  if (v === null || v === undefined) return "";
  return String(v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
function rich(text) {
  let html = esc(text || "");
  html = html.replace(/```[a-zA-Z0-9_+.-]*\n([\s\S]*?)```/g, (m, body) => `<pre>${body}</pre>`);
  html = html.replace(/`([^`\n]{1,200})`/g, "<code>$1</code>");
  return html;
}
const pad = (n) => String(n).padStart(2, "0");
function fmtTime(ms, withDate = false) {
  if (!ms) return "";
  const d = new Date(ms);
  const s = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  return withDate ? `${d.getMonth() + 1}-${pad(d.getDate())} ${s}` : s;
}
function relTime(ms) {
  if (!ms) return t("node.timeUnknown");
  const sec = (Date.now() - ms) / 1000;
  if (sec < 45) return "just now";
  if (sec < 3600) return `${Math.round(sec / 60)}m`;
  if (sec < 86400) return `${(sec / 3600).toFixed(1)}h`;
  return `${(sec / 86400).toFixed(1)}d`;
}
function fmtDur(sec) {
  if (sec === null || sec === undefined) return "—";
  const s = Math.max(0, Math.round(sec));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), ss = s % 60;
  if (h) return `${h}h ${pad(m)}m`;
  if (m) return `${m}m ${pad(ss)}s`;
  return `${ss}s`;
}
function fmtNum(n, d = 0) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: 0 });
}
function fmtTokens(n) {
  if (n === null || n === undefined) return "—";
  const v = Number(n);
  if (v >= 1e9) return `${(v / 1e9).toFixed(2)}B`;
  if (v >= 1e6) return `${(v / 1e6).toFixed(1)}M`;
  if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`;
  return fmtNum(v);
}
function fmtCost(n) {
  if (n === null || n === undefined) return t("cost.unknown");
  const v = Number(n);
  if (v === 0) return "¥0.00";
  return v < 0.01 ? `¥${v.toFixed(4)}` : `¥${v.toFixed(2)}`;
}
function clampText(text, n) {
  const s = String(text || "");
  return s.length > n ? s.slice(0, n) + "…" : s;
}
function toast(text, err = false) {
  const el = $("#toast");
  el.textContent = text;
  el.className = `toast${err ? " err" : ""}`;
  el.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { el.hidden = true; }, err ? 5000 : 2400);
}
function statusDot(status) {
  const map = { RUNNING: "running", ACTIVE: "active", WAITING_REVIEW: "waiting", ACCEPTED: "ok", FINISHED: "muted", CANCELLED: "muted", BLOCKED: "fail", INTERRUPTED: "fail", FAILED: "fail", SESSION: "muted" };
  return map[status] || "muted";
}
function statusLabel(status) {
  return t(`status.${status}`) === `status.${status}` ? status : t(`status.${status}`);
}
function saveLocal() {
  localStorage.setItem("abm.settings", JSON.stringify(S.settings));
  localStorage.setItem("abm.pinned", JSON.stringify([...S.pinned]));
  localStorage.setItem("abm.seen", JSON.stringify(S.seen));
  localStorage.setItem("abm.notified", JSON.stringify(S.notified));
}

/* ------------------------------------------------------------------ backend */
async function bootBackend() {
  setConn("connecting", t("conn.starting"));
  for (let i = 0; i < 150; i++) {
    try {
      const info = await invoke("backend_info");
      if (info && info.ready && info.url) {
        S.base = info.url.replace(/\/$/, "");
        S.token = info.token || "";
        setConn("on", t("conn.connected"));
        $("#appVersion").textContent = `v${info.app_version || "2.1.0"} · ${info.mode || ""}`;
        return true;
      }
      if (info && info.error) {
        setConn("err", t("conn.failed"));
        toast(info.error, true);
      }
    } catch (e) { /* retry */ }
    await new Promise((r) => setTimeout(r, 700));
  }
  setConn("err", t("conn.failed"));
  return false;
}

async function api(path, opts = {}) {
  if (!S.base) throw new Error("not connected");
  const headers = { Accept: "application/json", "X-Monitor-Token": S.token || "" };
  if (opts.body) headers["Content-Type"] = "application/json";
  const res = await fetch(S.base + path, {
    method: opts.method || "GET",
    headers,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = String(res.status);
    try { const j = await res.json(); detail = j.error || detail; } catch (e) { /* ignore */ }
    throw new Error(detail);
  }
  return res.json();
}

function setConn(kind, text) {
  $("#connDot").className = `dot ${kind === "on" ? "on" : kind === "err" ? "err" : "warn"}`;
  $("#connText").textContent = text;
}

/* ------------------------------------------------------------------ bootstrap */
async function loadBootstrap() {
  try {
    const data = await api("/api/desktop/bootstrap");
    const prev = S.bootstrap;
    S.bootstrap = data;
    S.entries = data.entries || [];
    S.mode = data.mode;
    S.failCount = 0;
    setConn("on", t("conn.connected"));
    renderTop(data);
    renderBanner(data);
    renderSources(data.sources || {});
    renderTaskList();
    maybeNotify(prev, data);
    if (!S.selected || !S.entries.some((e) => e.id === S.selected.id)) {
      const entry = S.entries.find((e) => e.id === data.default_id) || S.entries.find((e) => !e.is_test) || S.entries[0];
      if (entry) selectEntry(entry.id, true);
      else showEmpty();
    } else {
      S.selected = S.entries.find((e) => e.id === S.selected.id) || S.selected;
      renderHeader();
    }
    if (!localStorage.getItem("abm.wizardDone")) showWizard();
  } catch (e) {
    S.failCount += 1;
    setConn("err", t("conn.error"));
    if (S.failCount === 2) toast(`数据层无响应：${e.message}`, true);
  }
}

function renderTop(data) {
  const b = data.billing || {};
  $("#mRunning").textContent = String(data.counts?.running ?? 0);
  $("#mCost").textContent = b.today_cost === null || b.today_cost === undefined ? "—" : `¥${fmtNum(b.today_cost, 2)}`;
  $("#mBalance").textContent = b.balance === null || b.balance === undefined ? "—" : `¥${fmtNum(b.balance, 2)}`;
  const at = $("#mBalanceAt");
  if (b.balance_at) {
    const stale = (b.balance_stale_s || 0) > 180;
    at.textContent = stale ? t("metrics.cached", { n: Math.round((b.balance_stale_s || 0) / 60) }) : t("metrics.updated", { t: fmtTime(b.balance_at) });
    at.classList.toggle("stale", stale);
  } else {
    at.textContent = t("metrics.noSnapshot");
  }
  const demo = data.mode === "demo";
  $("#mCostWrap").hidden = !S.settings.showCosts || demo;
  $("#mBalanceWrap").hidden = !S.settings.showCosts || demo;
  $("#sideFoot").innerHTML = `<span>${esc(t("list.count", { n: data.entries.length, m: data.counts?.total_real ?? 0 }))}</span><span class="mono">${esc(data.version || "")}</span>`;
  $("#statusMode").textContent = `${t("mode." + (data.mode || "empty"))}`;
  const connected = Object.values(data.sources || {}).filter((s) => s.status === "connected").length;
  $("#statusSources").textContent = `${connected}/4 sources`;
  $("#statusVersion").textContent = `v${data.version || "2.1.0"}`;
}

function renderBanner(data) {
  const el = $("#banner");
  const sources = data.sources || {};
  if (data.mode === "demo") {
    el.className = "banner demo";
    el.innerHTML = `${esc(t("banner.demo"))} <span class="banner-actions"><button class="link-btn" id="bannerDemoOff">${esc(t("settings.sources"))}</button></span>`;
    el.hidden = false;
    const btn = $("#bannerDemoOff");
    if (btn) btn.onclick = openSettings;
    return;
  }
  const missing = Object.values(sources).filter((s) => ["error", "unsupported", "missing"].includes(s.status)).map((s) => s.label);
  if (data.mode === "empty") {
    el.className = "banner";
    el.innerHTML = esc(t("banner.nosources"));
    el.hidden = false;
  } else if (missing.length) {
    el.className = "banner";
    el.innerHTML = esc(t("banner.partial", { list: missing.join(", ") }));
    el.hidden = false;
  } else {
    el.hidden = true;
  }
}

function sourceClass(status) {
  if (status === "connected" || status === "active") return "ok";
  if (status === "error" || status === "unsupported") return "err";
  if (status === "missing") return "warn";
  return "warn";
}

function renderSources(sources) {
  const grid = $("#wizardSources");
  if (grid) grid.innerHTML = sourceGridHtml(sources);
}

function sourceGridHtml(sources) {
  return Object.values(sources)
    .filter((s) => s.id !== "demo")
    .map((s) => `<div class="source-item">
      <span class="name">${esc(s.label)}</span>
      <span class="path" title="${esc(s.path || "")}">${esc(s.path || "—")}</span>
      <span class="state ${sourceClass(s.status)}">${esc(t("source." + s.status) === "source." + s.status ? s.status : t("source." + s.status))}</span>
    </div>`).join("") || `<div class="empty-inline">${esc(t("banner.nosources"))}</div>`;
}

/* ------------------------------------------------------------------ task list */
function visibleEntries() {
  const q = S.taskQuery.trim().toLowerCase();
  return S.entries.filter((e) => {
    if (!S.settings.showTests && e.is_test) return false;
    if (S.scope === "active" && !["RUNNING", "ACTIVE", "WAITING_REVIEW"].includes(e.status)) return false;
    if (!S.settings.showHistory && !["RUNNING", "ACTIVE", "WAITING_REVIEW"].includes(e.status)) {
      const at = e.updated_ms || e.created_ms || 0;
      if (at && Date.now() - at > 24 * 3600 * 1000) return false;
    }
    if (q) {
      const blob = `${e.title} ${e.project} ${e.stage || ""} ${(e.task_ids || []).join(" ")}`.toLowerCase();
      if (!blob.includes(q)) return false;
    }
    return true;
  });
}

function renderTaskList() {
  const list = $("#taskList");
  const entries = visibleEntries();
  if (!entries.length) {
    list.innerHTML = `<div class="empty-inline" style="padding:14px 8px">${esc(t("list.empty"))}</div>`;
    return;
  }
  const groups = new Map();
  for (const e of entries) {
    const key = e.project || "—";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(e);
  }
  const order = { RUNNING: 0, ACTIVE: 0, WAITING_REVIEW: 1 };
  const groupList = [...groups.entries()].map(([name, items]) => {
    items.sort((a, b) => {
      const pa = S.pinned.has(a.id) ? 0 : 1, pb = S.pinned.has(b.id) ? 0 : 1;
      if (pa !== pb) return pa - pb;
      const oa = order[a.status] ?? 2, ob = order[b.status] ?? 2;
      if (oa !== ob) return oa - ob;
      return (b.updated_ms || 0) - (a.updated_ms || 0);
    });
    return { name, items, latest: Math.max(...items.map((i) => i.updated_ms || i.created_ms || 0)), running: items.some((i) => ["RUNNING", "ACTIVE"].includes(i.status)) };
  });
  groupList.sort((a, b) => (b.running - a.running) || (b.latest - a.latest));

  list.innerHTML = groupList.map((g) => `
    <div class="grp">
      <div class="grp-head"><span>${esc(g.name)}</span><span class="count">${g.items.length}</span></div>
      ${g.items.map((e) => {
        const active = S.selected && S.selected.id === e.id ? " active" : "";
        const pinned = S.pinned.has(e.id) ? " pinned" : "";
        const unread = (S.seen[e.id] || 0) < (e.updated_ms || e.created_ms || 0) && !(S.selected && S.selected.id === e.id);
        const rev = e.revision && e.revision > 1 ? ` · R${e.revision}` : "";
        return `<div class="task-row${active}${pinned}" tabindex="0" data-id="${esc(e.id)}" title="${esc(e.title)}">
          <div class="tr-title">${esc(e.title)}</div>
          <div class="tr-meta">
            <span class="status-dot ${statusDot(e.status)}"></span><span>${esc(statusLabel(e.status))}${rev}</span>
            ${unread ? '<span class="unread-dot"></span>' : ""}
            <span>·</span><span>${relTime(e.updated_ms || e.created_ms)}</span>
            ${e.demo ? `<span>· ${esc(t("demo.badge"))}</span>` : ""}
          </div>
        </div>`;
      }).join("")}
    </div>`).join("");

  $$("#taskList .task-row").forEach((row) => {
    row.addEventListener("click", () => selectEntry(row.dataset.id));
    row.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); selectEntry(row.dataset.id); } });
    row.addEventListener("contextmenu", (ev) => {
      ev.preventDefault();
      togglePin(row.dataset.id);
    });
  });
}

function togglePin(id) {
  if (S.pinned.has(id)) S.pinned.delete(id); else S.pinned.add(id);
  saveLocal();
  renderTaskList();
}

function selectEntry(id, initial = false) {
  const entry = S.entries.find((e) => e.id === id);
  if (!entry) return;
  S.selected = entry;
  S.seen[id] = Date.now();
  saveLocal();
  S.stream = null;
  S.streamSig = "";
  S.streamReq += 1;
  S.itemsByKey.clear();
  S.expanded.clear();
  S.expandedTools.clear();
  S.expandedNodes.clear();
  S.follow = false;
  S.lastItemCount = 0;
  S.typeFilter = "all";
  S.streamQuery = "";
  $("#streamSearch").value = "";
  $$("#typeFilters .chip").forEach((c) => c.classList.toggle("on", c.dataset.type === "all"));
  renderTaskList();
  $("#emptyState").hidden = true;
  $("#taskView").hidden = false;
  $("#stream").innerHTML = `<div class="stream-inner"><div class="empty-inline">Loading…</div></div>`;
  renderHeader();
  renderDetails();
  loadStream(true);
}

function renderHeader() {
  const e = S.selected;
  if (!e) return;
  $("#taskTitle").textContent = e.title;
  const bits = [];
  bits.push(`<span><span class="status-dot ${statusDot(e.status)}"></span> ${esc(statusLabel(e.status))}</span>`);
  if (e.revision) bits.push(`<span><span class="k">${esc(t("details.revision"))}</span> ${e.revision}</span>`);
  bits.push(`<span><span class="k">${esc(t("details.project"))}</span> ${esc(e.project)}</span>`);
  if (e.runtime_s !== null && e.runtime_s !== undefined) {
    bits.push(`<span><span class="k">${S.settings.language === "en" ? "runtime" : "运行时长"}</span> ${fmtDur(e.runtime_s)}${e.runtime_verified ? "" : " (?)"}</span>`);
  }
  if (e.kind === "external") bits.push(`<span><span class="k">PID</span> <span class="mono">${(e.pids || []).join(" / ")}</span></span>`);
  if (e.demo) bits.push(`<span class="badge-demo">${esc(t("demo.badge"))}</span>`);
  $("#taskMeta").innerHTML = bits.join("");
  renderTaskCost();
}

function renderTaskCost() {
  const cost = S.stream?.cost;
  const el = $("#taskCost");
  el.hidden = !S.settings.showCosts;
  if (!cost) { el.textContent = t("cost.loading"); return; }
  const parts = [fmtCost(cost.cny), `${cost.requests} ${t("cost.requests")}`];
  if (!cost.complete) parts.push(t("cost.unpriced"));
  el.innerHTML = `<b>${esc(parts[0])}</b> <span class="muted">${esc(parts.slice(1).join(" · "))}</span>`;
}

/* ------------------------------------------------------------------ stream */
async function loadStream(initial = false) {
  if (!S.selected) return;
  const id = S.selected.id;
  const req = ++S.streamReq;
  try {
    const data = await api(`/api/stream/${encodeURIComponent(id)}`);
    if (!S.selected || S.selected.id !== id || req !== S.streamReq) return;
    S.stream = data;
    renderTaskCost();
    renderDetails();
    const sig = streamSignature(data);
    if (sig !== S.streamSig) {
      const grew = countItems(data) > S.lastItemCount;
      S.streamSig = sig;
      renderStream();
      if (initial) { S.follow = false; $("#stream").scrollTop = 0; }
      else if (S.follow) scrollToLatest();
      else if (grew) showNewPill();
      S.lastItemCount = countItems(data);
    }
  } catch (e) {
    if (initial) $("#stream").innerHTML = `<div class="stream-inner"><div class="empty-inline">${esc(e.message)}</div></div>`;
  }
}

function countItems(data) {
  let n = data?.intro ? 1 : 0;
  for (const r of data?.revisions || []) for (const a of r.attempts || []) n += (a.items || []).length;
  return n;
}

function streamSignature(data) {
  let items = 0, lastAt = 0, lastLen = 0;
  for (const r of data?.revisions || []) for (const a of r.attempts || []) {
    items += (a.items || []).length;
    const last = (a.items || [])[(a.items || []).length - 1];
    if (last) { lastAt = Math.max(lastAt, last.at || 0); lastLen = (last.text || last.result || last.args || "").length; }
  }
  return `${data?.status}|${items}|${lastAt}|${lastLen}|${data?.cost?.cny}|${data?.revisions?.length}`;
}

const NODE_GROUP = {
  instruction: "instruction",
  user_input: "instruction",
  assistant: "assistant",
  reasoning: "assistant",
  final: "assistant",
  tool: "tool",
  compute: "compute",
  external_job: "compute",
  review: "review",
};

function matchesFilter(node) {
  return S.typeFilter === "all" || NODE_GROUP[node.kind] === S.typeFilter;
}

function nodeText(node) {
  return [node.text, node.args, node.result, node.command, node.findings, node.decision, node.title]
    .filter(Boolean).join("\n").toLowerCase();
}

function renderStream() {
  const data = S.stream;
  if (!data) return;
  const q = S.streamQuery.trim().toLowerCase();
  S.itemsByKey.clear();
  const scrollEl = $("#stream");
  const prevTop = scrollEl.scrollTop;
  const wasFollowing = S.follow;
  const maxNodes = 400;
  let rendered = 0;

  const intro = data.intro ? renderNode(data.intro, "intro", { turn: null }, { revision: 1 }) : "";
  const revisionsHtml = (data.revisions || []).map((rev) => {
    const instructionHtml = rev.instruction ? renderInstruction(rev.instruction) : "";
    const attemptsHtml = (rev.attempts || []).map((att) => {
      const nodes = (att.items || []).map((item, idx) => {
        const key = `${rev.revision}:${att.attempt}:${idx}`;
        S.itemsByKey.set(key, item);
        if (rendered >= maxNodes) return "";
        if (!matchesFilter(item)) return "";
        if (q && !nodeText(item).includes(q)) return "";
        rendered += 1;
        return renderNode(item, key, att, rev);
      }).join("");
      return `<div class="attempt">${nodes || `<div class="empty-inline">${esc(t("search.empty"))}</div>`}${renderAttemptFoot(att)}</div>`;
    }).join("");
    const reviewHtml = rev.review ? renderReview(rev.review) : "";
    return `<div class="rev">
      <div class="rev-rail"><span class="rev-badge">R${rev.revision}</span><span class="rev-line"></span></div>
      <div class="rev-body">${instructionHtml}${attemptsHtml}${reviewHtml}</div>
    </div>`;
  }).join("");

  scrollEl.innerHTML = `<div class="stream-inner">${intro}${revisionsHtml}${(!data.revisions || !data.revisions.length) ? `<div class="empty-inline">${esc(t("search.empty"))}</div>` : ""}</div>`;
  bindStreamEvents();
  if (wasFollowing) scrollToLatest(); else scrollEl.scrollTop = prevTop;
}

function renderInstruction(inst) {
  const key = `inst:${inst.revision}`;
  S.itemsByKey.set(key, inst);
  const title = inst.revision > 1 ? t("node.revision") : t("node.codex");
  const checks = (inst.acceptance_checks || []).length
    ? `<dt>${esc(t("node.acceptance"))}</dt><dd><ul class="check-list">${inst.acceptance_checks.map((c) => `<li>${esc(c)}</li>`).join("")}</ul></dd>` : "";
  const writes = (inst.allowed_write_paths || []).length
    ? `<dt>${esc(t("node.writeScope"))}</dt><dd><ul class="scope-list">${inst.allowed_write_paths.map((p) => `<li class="path">${esc(p)}</li>`).join("")}</ul></dd>` : "";
  const reads = (inst.readonly_paths || []).length
    ? `<dt>${esc(t("node.readScope"))}</dt><dd><ul class="scope-list">${inst.readonly_paths.map((p) => `<li class="path">${esc(p)}</li>`).join("")}</ul></dd>` : "";
  const context = inst.context
    ? `<div class="tool-section"><div class="tool-label">${esc(t("node.context"))}</div>
       <div class="md clamped" data-context="${key}">${rich(inst.context)}</div>
       <button class="link-btn" data-toggle-node="${key}:ctx">${esc(t("node.expand"))}</button></div>` : "";
  const analysis = inst.analysis
    ? `<div class="tool-section"><div class="tool-label">${esc(t("node.analysis"))}</div>
       <div class="md clamped" data-context="${key}:an">${rich(inst.analysis)}</div>
       <button class="link-btn" data-toggle-node="${key}:an:ctx">${esc(t("node.expand"))}</button></div>` : "";
  return `<div class="node n-instruction">
    <div class="node-head">
      <span class="node-title">${title}</span>
      <span class="node-time">${inst.at ? fmtTime(inst.at, true) : esc(t("node.timeUnknown"))}</span>
      <span class="node-sub">${esc(inst.stage || "")}</span>
      <span class="spacer"></span>
      <button class="link-btn" data-copy="${key}">${esc(t("node.copyInstruction"))}</button>
      <button class="link-btn" data-toggle-node="${key}">${esc(t("node.expand"))}</button>
    </div>
    <div class="card">
      <div class="instruction-text clamped" data-body="${key}">${rich(inst.text || "")}</div>
      <dl class="meta-grid">
        <dt>${esc(t("details.project"))}</dt><dd>${esc(inst.project_id || "—")} · ${esc(inst.stage || "—")}</dd>
        <dt>${esc(t("node.workingDir"))}</dt><dd class="path">${esc(inst.working_directory || "—")}</dd>
        ${checks}${writes}${reads}
        <dt>${esc(t("node.source"))}</dt><dd>${esc(inst.source || "—")}${inst.codex_session ? ` · <span class="mono">${esc(inst.codex_session)}</span>` : ""}</dd>
      </dl>
      ${analysis}${context}
    </div>
  </div>`;
}

function renderNode(item, key, att, rev) {
  switch (item.kind) {
    case "assistant": {
      const long = (item.text || "").length > 900;
      return `<div class="node n-assistant">
        <div class="node-head"><span class="node-title">${esc(t("node.deepseek"))}</span><span class="node-time">${item.at ? fmtTime(item.at) : esc(t("node.timeUnknown"))}</span></div>
        <div class="msg${long ? " clamped" : ""}" data-body="${key}">${rich(item.text || "")}</div>
        ${long ? `<button class="link-btn" data-toggle-node="${key}">${esc(t("node.expand"))}</button>` : ""}
      </div>`;
    }
    case "user_input": {
      const long = (item.text || "").length > 900;
      return `<div class="node n-user">
        <div class="node-head"><span class="node-title">${esc(t("node.userInput"))}</span><span class="node-time">${item.at ? fmtTime(item.at, true) : esc(t("node.timeUnknown"))}</span></div>
        <div class="card"><div class="md${long ? " clamped" : ""}" data-body="${key}">${rich(item.text || "")}</div>
        ${long ? `<button class="link-btn" data-toggle-node="${key}">${esc(t("node.expand"))}</button>` : ""}
        ${item.source ? `<div class="note-inline">${esc(item.source)}</div>` : ""}</div>
      </div>`;
    }
    case "reasoning": {
      if (!S.settings.showReasoning) return "";
      const hidden = !S.expandedNodes.has(key);
      return `<div class="node n-reasoning${hidden ? " hidden" : ""}">
        <div class="node-head"><span class="node-title">${esc(t("node.thinking"))}</span>
        <span class="node-time">${item.at ? fmtTime(item.at) : esc(t("node.timeUnknown"))}</span>
        <span class="spacer"></span><button class="link-btn" data-toggle-node="${key}">${hidden ? esc(t("node.expand")) : esc(t("node.collapse"))}</button></div>
        <div class="msg">${esc(clampText(item.text, 20000))}</div>
      </div>`;
    }
    case "final":
      return `<div class="node n-final">
        <div class="node-head"><span class="node-title">${esc(t("node.final"))}</span><span class="node-sub">${esc(item.reason || "")}</span>
        <span class="node-time">${item.at ? fmtTime(item.at) : esc(t("node.timeUnknown"))}</span></div>
        <div class="card"><div class="md">${rich(item.text || "")}</div>
        ${item.truncated ? `<div class="truncated-note">${esc(t("node.truncated"))}</div>` : ""}</div>
      </div>`;
    case "tool":
      return renderTool(item, key);
    case "compute":
      return renderCompute(item);
    case "external_job":
      return renderExternal(item);
    case "review":
      return renderReview(item);
    default:
      return "";
  }
}

function toolTarget(item) {
  const raw = item.args || "";
  try {
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === "object") {
      const v = parsed.command || parsed.file_path || parsed.path || parsed.description || parsed.pattern || parsed.query;
      if (v) return String(v).split("\n")[0];
    }
  } catch (e) { /* not JSON */ }
  const first = raw.split("\n").find((l) => l.trim()) || "";
  return first.replace(/^\{+/, "").slice(0, 160);
}

function exitCode(text) {
  const m = /Exit code:\s*(-?\d+)/i.exec(String(text || ""));
  return m ? m[1] : null;
}

function renderTool(item, key) {
  const open = S.expandedTools.has(key) || !S.settings.collapseTools;
  const dur = item.at && item.result_at ? (item.result_at - item.at) / 1000 : null;
  const args = item.args || "";
  const result = item.result || "";
  const code = exitCode(result);
  return `<div class="node n-tool">
    <div class="card">
      <div class="tool-head" data-tool="${key}">
        <span class="tool-caret">${open ? "▾" : "▸"}</span>
        <span class="tool-name">${esc(item.name || "tool")}</span>
        <span class="tool-target">${esc(toolTarget(item))}</span>
        <span class="tool-status ${item.error ? "err" : "ok"}">${esc(item.error ? t("tool.failed") : t("tool.done"))}</span>
        ${dur !== null ? `<span class="tool-dur">${dur < 1 ? `${Math.round(dur * 1000)}ms` : `${dur.toFixed(1)}s`}</span>` : ""}
      </div>
      <div class="tool-body" ${open ? "" : "hidden"}>
        ${args ? `<div class="tool-section"><div class="tool-label">${esc(t("tool.args"))}</div><pre class="code-block" data-full="${key}:args">${esc(clampText(args, 4000))}</pre>${args.length > 4000 ? `<button class="link-btn" data-toggle-full="${key}:args">${esc(t("node.expand"))}</button>` : ""}</div>` : ""}
        ${result ? `<div class="tool-section"><div class="tool-label">${esc(t("tool.result"))}</div><pre class="result-block ${item.error ? "err" : ""}" data-full="${key}:result">${esc(clampText(result, 4000))}</pre>${result.length > 4000 ? `<button class="link-btn" data-toggle-full="${key}:result">${esc(t("node.expand"))}</button>` : ""}</div>` : ""}
        <div class="node-sub mono">${esc(item.callId || "—")}${code !== null ? ` · ${esc(t("tool.exit"))} ${esc(code)}` : ""}${item.at ? ` · ${esc(t("tool.call"))} ${fmtTime(item.at)}` : ""}${item.result_at ? ` · ${esc(t("tool.returned"))} ${fmtTime(item.result_at)}` : ""}</div>
      </div>
    </div>
  </div>`;
}

function renderCompute(item) {
  const procs = item.processes || [];
  return `<div class="node n-compute">
    <div class="node-head"><span class="node-title">${esc(t("node.compute"))}</span>
      <span class="node-sub">${esc(item.tool_status || "")}${item.exit_code !== null && item.exit_code !== undefined ? ` · exit ${item.exit_code}` : ""}</span>
      <span class="node-time">${item.at ? fmtTime(item.at) : esc(t("node.timeUnknown"))}</span></div>
    <div class="card">
      <pre class="cmd">${esc(clampText(item.command || "", 2000))}</pre>
      ${procs.length ? `<div class="compute-grid">${procs.map((p) => `<div class="kv"><span class="k">PID</span><span class="v mono">${p.pid}</span></div>`).join("")}</div>` : ""}
      ${item.metrics_note ? `<div class="note-inline">${esc(item.metrics_note)}</div>` : ""}
    </div>
  </div>`;
}

function renderExternal(item) {
  const m = item.metrics || {};
  return `<div class="node n-external">
    <div class="node-head"><span class="node-title">${esc(t("node.external"))}</span><span class="node-sub">${esc(item.status || "")}</span>
      <span class="node-time">${item.at ? fmtTime(item.at, true) : esc(t("node.timeUnknown"))}</span></div>
    <div class="card">
      <div class="compute-grid">
        <div class="kv"><span class="k">PIDs</span><span class="v mono">${(item.pids || []).join(" / ")}</span></div>
        <div class="kv"><span class="k">Status</span><span class="v">${esc(item.status || "—")}</span></div>
      </div>
      ${item.command ? `<pre class="cmd" style="margin-top:8px">${esc(item.command)}</pre>` : ""}
      <div class="compute-grid" style="margin-top:10px">
        <div class="kv"><span class="k">seed</span><span class="v">${esc(m.seed ?? "—")}</span></div>
        <div class="kv"><span class="k">epoch</span><span class="v">${esc(m.epoch ?? "—")}</span></div>
        <div class="kv"><span class="k">loss</span><span class="v">${m.loss === null || m.loss === undefined ? "—" : Number(m.loss).toFixed(5)}</span></div>
        <div class="kv"><span class="k">J</span><span class="v">${m.j_rel === null || m.j_rel === undefined ? "—" : Number(m.j_rel).toFixed(4)}</span></div>
        <div class="kv"><span class="k">JVP</span><span class="v">${m.jvp === null || m.jvp === undefined ? "—" : Number(m.jvp).toFixed(4)}</span></div>
        <div class="kv"><span class="k">update</span><span class="v">${m.update_rel === null || m.update_rel === undefined ? "—" : Number(m.update_rel).toFixed(4)}</span></div>
      </div>
      ${item.metrics_note ? `<div class="note-inline">${esc(item.metrics_note)}</div>` : ""}
    </div>
  </div>`;
}

function renderReview(review) {
  const bad = review.decision && !/ACCEPT/i.test(review.decision);
  return `<div class="node n-review${bad ? " bad" : ""}">
    <div class="node-head"><span class="node-title">${esc(t("node.review"))}</span>
      <span class="node-time">${review.at ? fmtTime(review.at, true) : esc(t("node.timeUnknown"))}</span></div>
    <div class="card">
      <div class="review-decision ${bad ? "bad" : ""}">${esc(review.decision || "—")} <span class="node-sub">${esc(t("review.by", { n: review.reviewer || "codex" }))}</span></div>
      ${review.findings ? `<div class="review-findings md${review.findings.length > 520 ? " clamped" : ""}" data-body="review">${rich(review.findings)}</div>
        ${review.findings.length > 520 ? `<button class="link-btn" data-toggle-node="review">${esc(t("review.expand"))}</button>` : ""}` : ""}
      ${review.source_session ? `<div class="node-sub mono" style="margin-top:6px">${esc(review.source_session)}</div>` : ""}
    </div>
  </div>`;
}

function renderAttemptFoot(att) {
  const c = att.cost || {};
  const tokens = att.tokens;
  const costText = c.cny === null || c.cny === undefined ? t("cost.unknown") : fmtCost(c.cny);
  const tokenText = tokens ? ` · hit ${fmtTokens(tokens.cache_hit)} / miss ${fmtTokens(tokens.cache_miss)} / out ${fmtTokens(tokens.output)}` : "";
  return `<div class="attempt-foot">
    <span>${esc(t("attempt.run"))} · ${esc(t("attempt.turn", { n: att.turn ?? "?" }))} · <b>${c.requests ?? 0}</b> ${esc(t("cost.requests"))} · ${esc((c.models || []).join(", ") || "—")} · <b>${esc(costText)}</b>${!c.priced && c.requests ? ` · <span class="warn">${esc(t("cost.unpriced"))}</span>` : ""}</span>
    <span class="mono" style="color:var(--dim)">${esc(tokenText)}</span>
    <span class="spacer"></span>
    <button class="link-btn" data-usage="1">${esc(t("attempt.usage"))}</button>
  </div>`;
}

function bindStreamEvents() {
  $$("#stream [data-tool]").forEach((el) => {
    el.addEventListener("click", () => {
      const key = el.dataset.tool;
      if (S.expandedTools.has(key)) S.expandedTools.delete(key); else S.expandedTools.add(key);
      renderStream();
    });
  });
  $$("#stream [data-toggle-node]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const raw = el.dataset.toggleNode;
      if (raw.endsWith(":ctx")) {
        const ctxKey = raw.replace(":ctx", "");
        const body = document.querySelector(`[data-context="${ctxKey}"]`);
        if (body) { const open = body.classList.toggle("clamped"); el.textContent = open ? t("node.expand") : t("node.collapse"); }
        return;
      }
      const body = document.querySelector(`[data-body="${raw}"]`);
      const expanded = S.expanded.has(raw);
      if (body) {
        body.classList.toggle("clamped", expanded);
        if (body.classList.contains("msg")) { body.style.display = expanded ? "-webkit-box" : "block"; body.style.webkitLineClamp = expanded ? "12" : "unset"; }
      }
      if (expanded) S.expanded.delete(raw); else S.expanded.add(raw);
      el.textContent = expanded ? t("node.expand") : t("node.collapse");
    });
  });
  $$("#stream [data-copy]").forEach((el) => el.addEventListener("click", () => {
    const inst = S.itemsByKey.get(el.dataset.copy);
    if (inst) copyText(inst.text || "");
  }));
  $$("#stream [data-toggle-full]").forEach((el) => el.addEventListener("click", (ev) => {
    ev.stopPropagation();
    const [key, field] = el.dataset.toggleFull.split(":");
    const item = S.itemsByKey.get(key);
    const pre = document.querySelector(`[data-full="${key}:${field}"]`);
    if (!item || !pre) return;
    pre.textContent = (field === "args" ? item.args || "" : item.result || "").slice(0, 200000);
    el.remove();
  }));
  $$("#stream [data-usage]").forEach((el) => el.addEventListener("click", openUsage));
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); toast(t("node.copied")); }
  catch (e) {
    const ta = document.createElement("textarea");
    ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); toast(t("node.copied")); } catch (err) { toast("copy failed", true); }
    ta.remove();
  }
}

function scrollToLatest() { const el = $("#stream"); el.scrollTop = el.scrollHeight; S.follow = true; $("#newMsgPill").hidden = true; }
function showNewPill() { $("#newMsgPill").hidden = false; }

/* ------------------------------------------------------------------ notifications */
function maybeNotify(prev, data) {
  if (!prev || !S.settings.notifications) return;
  const before = prev?.entries || [];
  const beforeMap = new Map(before.map((e) => [e.id, e.status]));
  for (const e of data.entries || []) {
    const old = beforeMap.get(e.id);
    if (old === e.status) continue;
    if (!["WAITING_REVIEW", "ACCEPTED", "FAILED"].includes(e.status)) continue;
    const key = `${e.id}:${e.status}:${e.updated_ms}`;
    if (S.notified[key]) continue;
    S.notified[key] = Date.now();
    const body = e.status === "WAITING_REVIEW" ? "Waiting for review" : e.status === "ACCEPTED" ? "Accepted" : "Failed";
    invoke("notify_task", { title: e.title || e.id, body }).catch(() => {});
  }
  const keys = Object.keys(S.notified);
  if (keys.length > 200) keys.slice(0, keys.length - 200).forEach((k) => delete S.notified[k]);
  saveLocal();
}

/* ------------------------------------------------------------------ usage */
async function openUsage() {
  if (!S.selected) return;
  $("#usageDrawer").hidden = false;
  $("#drawerMask").hidden = false;
  $("#usageBody").innerHTML = `<div class="empty-inline">Loading…</div>`;
  try {
    const data = await api(`/api/usage/task/${encodeURIComponent(S.selected.id)}`);
    renderUsage(data);
  } catch (e) {
    $("#usageBody").innerHTML = `<div class="empty-inline">${esc(e.message)}</div>`;
  }
}

function renderUsage(data) {
  const parts = [];
  let total = 0, reqs = 0, unpriced = 0;
  for (const a of data.attempts || []) {
    total += a.cost?.cny || 0;
    reqs += (a.requests || []).length;
    const rows = (a.requests || []).map((r) => {
      if (r.cost === null || r.cost === undefined) unpriced += 1;
      return `<tr><td class="mono">${r.at ? fmtTime(r.at, true) : "—"}</td><td class="mono">${esc(r.model || "—")}</td>
        <td class="num">${fmtTokens(r.cache_hit)}</td><td class="num">${fmtTokens(r.cache_miss)}</td><td class="num">${fmtTokens(r.output)}</td>
        <td>${r.tier === "peak" ? "peak" : r.tier === "offpeak" ? "off-peak" : "—"}</td>
        <td class="num">${r.cost === null || r.cost === undefined ? "UNPRICED" : fmtCost(r.cost)}</td></tr>`;
    }).join("");
    parts.push(`<div class="setting-section">revision ${a.revision} · attempt ${a.attempt} · turn ${a.turn ?? "?"} · ${(a.requests || []).length} ${esc(t("cost.requests"))} · ${fmtCost(a.cost?.cny)}</div>
      <table class="usage-table"><thead><tr><th>time</th><th>model</th><th class="num">hit</th><th class="num">miss</th><th class="num">out</th><th>tier</th><th class="num">cost</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="7" class="empty-inline">${esc(data.note || "—")}</td></tr>`}</tbody></table>`);
  }
  $("#usageBody").innerHTML = `
    <div class="usage-total"><span>${esc(t("cost.task"))} <b>${fmtCost(total)}</b></span><span>${esc(t("cost.requests"))} <b>${reqs}</b></span>${unpriced ? `<span class="warn">${esc(t("cost.unpriced"))} <b>${unpriced}</b></span>` : ""}</div>
    ${parts.join("") || `<div class="empty-inline">${esc(data.note || "—")}</div>`}
    <div class="usage-note">${esc(t("usage.note"))}</div>`;
}

function closeUsage() { $("#usageDrawer").hidden = true; $("#drawerMask").hidden = true; }

/* ------------------------------------------------------------------ details panel */
function renderDetails() {
  const e = S.selected;
  const body = $("#detailsBody");
  if (!e || !body) return;
  const sources = S.bootstrap?.sources || {};
  const trace = [];
  const data = S.stream;
  if (data) {
    for (const r of data.revisions || []) {
      for (const a of r.attempts || []) {
        (a.items || []).forEach((item, idx) => {
          trace.push({ key: `${r.revision}:${a.attempt}:${idx}`, at: item.at, kind: item.kind, text: (item.text || item.command || item.name || "").slice(0, 80) });
        });
      }
    }
  }
  body.innerHTML = `
    <div class="detail-row"><span class="k">${esc(t("details.project"))}</span><span class="v">${esc(e.project || "—")}</span></div>
    <div class="detail-row"><span class="k">${esc(t("details.status"))}</span><span class="v">${esc(statusLabel(e.status))}</span></div>
    <div class="detail-row"><span class="k">${esc(t("details.revision"))}</span><span class="v">${e.revision ?? "—"}</span></div>
    <div class="detail-row"><span class="k">${esc(t("details.session"))}</span><span class="v mono">${esc(data?.session_id || e.task_ids?.[0] || "—")}</span></div>
    <div class="detail-row"><span class="k">${esc(t("details.sources"))}</span><span class="v">${Object.values(sources).filter((s) => s.status === "connected").map((s) => esc(s.label)).join(", ") || "—"}</span></div>
    <div class="setting-section">${esc(t("details.trace"))}</div>
    <div class="trace-list">${trace.slice(0, 80).map((it) => `<div class="trace-item" data-jump="${esc(it.key)}"><span class="trace-time">${it.at ? fmtTime(it.at) : "—"}</span><span><span class="trace-kind">${esc(it.kind)}</span> ${esc(it.text)}</span></div>`).join("") || `<div class="empty-inline">—</div>`}</div>`;
  $$("#detailsBody [data-jump]").forEach((el) => el.addEventListener("click", () => {
    const node = document.querySelector(`[data-tool="${el.dataset.jump}"]`) || document.querySelector(`[data-body="${el.dataset.jump}"]`);
    if (node) node.scrollIntoView({ block: "center" });
  }));
}

/* ------------------------------------------------------------------ search */
function openSearch() {
  $("#searchModal").hidden = false;
  $("#globalSearchInput").value = "";
  $("#searchResults").innerHTML = `<div class="empty-inline">${esc(t("search.hint"))}</div>`;
  setTimeout(() => $("#globalSearchInput").focus(), 30);
}
function closeSearch() { $("#searchModal").hidden = true; }

async function runSearch() {
  const q = $("#globalSearchInput").value.trim();
  const box = $("#searchResults");
  if (!q) { box.innerHTML = `<div class="empty-inline">${esc(t("search.hint"))}</div>`; return; }
  box.innerHTML = `<div class="empty-inline">${esc(t("search.indexing"))}</div>`;
  try {
    const data = await api(`/api/search?q=${encodeURIComponent(q)}&limit=30`);
    if (!data.items?.length) {
      box.innerHTML = `<div class="empty-inline">${esc(data.ready ? t("search.empty") : t("search.indexing"))}</div>`;
      if (!data.ready) setTimeout(runSearch, 1200);
      return;
    }
    box.innerHTML = data.items.map((it) => `<div class="search-hit" data-id="${esc(it.id)}">
      <div class="hit-title">${highlight(it.title || it.id, q)}</div>
      <div class="hit-meta">${esc(it.kind)} · ${esc(it.project || "")} · ${highlight(it.snippet || "", q)}</div>
    </div>`).join("");
    $$("#searchResults .search-hit").forEach((el) => el.addEventListener("click", () => {
      const id = el.dataset.id;
      closeSearch();
      const entry = S.entries.find((e) => e.id === id);
      if (entry) selectEntry(id);
    }));
  } catch (e) {
    box.innerHTML = `<div class="empty-inline">${esc(e.message)}</div>`;
  }
}

function highlight(text, q) {
  const safe = esc(text);
  if (!q) return safe;
  const idx = safe.toLowerCase().indexOf(q.toLowerCase());
  if (idx < 0) return safe;
  return safe.slice(0, idx) + "<mark>" + safe.slice(idx, idx + q.length) + "</mark>" + safe.slice(idx + q.length);
}

/* ------------------------------------------------------------------ settings */
function openSettings() {
  const s = S.settings;
  $("#setTheme").value = s.theme;
  $("#setFont").value = s.font;
  $("#setLanguage").value = s.language;
  $("#setAutoRefresh").checked = s.autoRefresh;
  $("#setInterval").value = s.interval;
  $("#setAutoFollow").checked = s.autoFollow;
  $("#setCollapseTools").checked = s.collapseTools;
  $("#setShowReasoning").checked = s.showReasoning;
  $("#setShowCosts").checked = s.showCosts;
  $("#setShowHistory").checked = s.showHistory;
  $("#setShowTests").checked = s.showTests;
  $("#setNotifications").checked = s.notifications;
  $("#setCloseToTray").checked = s.closeToTray;
  $("#setDemo").checked = !!S.bootstrap?.demo;
  $("#sourceGrid").innerHTML = sourceGridHtml(S.bootstrap?.sources || {});
  api("/api/desktop/config").then((cfg) => {
    const c = cfg.config || {};
    $("#setCodexHome").value = c.codex_home || "";
    $("#setDshHome").value = c.dsh_home || "";
    $("#setBridgeRoot").value = c.bridge_root || "";
    $("#setResearchRoots").value = (c.research_roots || []).join("\n");
    $("#pathList").innerHTML = [`config: ${cfg.config_path}`, `data: ${cfg.app_data_dir}`].map(esc).join("<br>");
  }).catch(() => {});
  $("#settingsModal").hidden = false;
}

async function saveSettings() {
  S.settings.theme = $("#setTheme").value;
  S.settings.font = $("#setFont").value;
  S.settings.language = $("#setLanguage").value;
  S.settings.autoRefresh = $("#setAutoRefresh").checked;
  S.settings.interval = $("#setInterval").value;
  S.settings.autoFollow = $("#setAutoFollow").checked;
  S.settings.collapseTools = $("#setCollapseTools").checked;
  S.settings.showReasoning = $("#setShowReasoning").checked;
  S.settings.showCosts = $("#setShowCosts").checked;
  S.settings.showHistory = $("#setShowHistory").checked;
  S.settings.showTests = $("#setShowTests").checked;
  S.settings.notifications = $("#setNotifications").checked;
  S.settings.closeToTray = $("#setCloseToTray").checked;
  saveLocal();
  applySettings();
  invoke("set_close_behavior", { toTray: S.settings.closeToTray }).catch(() => {});
  invoke("set_notifications_enabled", { enabled: S.settings.notifications }).catch(() => {});
  try {
    await api("/api/desktop/config", {
      method: "POST",
      body: {
        codex_home: $("#setCodexHome").value.trim() || null,
        dsh_home: $("#setDshHome").value.trim() || null,
        bridge_root: $("#setBridgeRoot").value.trim() || null,
        research_roots: $("#setResearchRoots").value.split("\n").map((x) => x.trim()).filter(Boolean),
        demo: $("#setDemo").checked,
        language: S.settings.language,
      },
    });
    S.streamSig = "";
    await loadBootstrap();
  } catch (e) {
    toast(e.message, true);
  }
  $("#settingsModal").hidden = true;
  restartTimers();
}

async function rescan() {
  try {
    const data = await api("/api/desktop/sources");
    $("#sourceGrid").innerHTML = sourceGridHtml(data.sources || {});
    $("#wizardSources").innerHTML = sourceGridHtml(data.sources || {});
    S.bootstrap.sources = data.sources;
    renderBanner(S.bootstrap);
    toast(S.settings.language === "en" ? "Rescanned" : "已重新扫描");
  } catch (e) { toast(e.message, true); }
}

function resetSettings() {
  localStorage.removeItem("abm.settings");
  localStorage.removeItem("abm.wizardDone");
  S.settings = { ...DEFAULT_SETTINGS };
  saveLocal();
  applySettings();
  location.reload();
}

function applySettings() {
  document.documentElement.dataset.theme = S.settings.theme;
  document.documentElement.style.setProperty("--fs-body", `${S.settings.font}px`);
  document.documentElement.style.setProperty("--side-w", `${S.settings.sidebarWidth}px`);
  document.documentElement.lang = S.settings.language === "en" ? "en" : "zh-CN";
  $$("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$("[data-i18n-placeholder]").forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  $("#chkTests").checked = S.settings.showTests;
}

/* ------------------------------------------------------------------ wizard */
function showWizard() {
  const sources = S.bootstrap?.sources || {};
  $("#wizardSources").innerHTML = sourceGridHtml(sources);
  $("#wizardText").textContent = t("wizard.text");
  $("#wizardLanguage").value = S.settings.language;
  $("#wizard").hidden = false;
}

async function wizardDone() {
  S.settings.language = $("#wizardLanguage").value;
  saveLocal();
  applySettings();
  localStorage.setItem("abm.wizardDone", "1");
  $("#wizard").hidden = true;
  renderTaskList();
}

/* ------------------------------------------------------------------ export */
function exportMarkdown() {
  const data = S.stream;
  if (!data) return toast("no data", true);
  const lines = [`# ${data.title || data.task_id}`, "", `- project: ${data.project || "—"}`, `- status: ${data.status}`, ""];
  for (const rev of data.revisions || []) {
    if (rev.instruction) {
      lines.push(`## Revision ${rev.revision} — instruction`, "", rev.instruction.text || "", "");
      if (rev.instruction.acceptance_checks?.length) {
        lines.push("Acceptance checks:", ...rev.instruction.acceptance_checks.map((c) => `- ${c}`), "");
      }
    }
    for (const att of rev.attempts || []) {
      lines.push(`### Run (turn ${att.turn ?? "?"})`, "");
      for (const item of att.items || []) {
        if (item.kind === "tool") {
          lines.push(`**tool ${item.name}**`, "", "```", String(item.args || "").slice(0, 4000), "```", "");
          if (item.result) lines.push("Result:", "", "```", String(item.result).slice(0, 4000), "```", "");
        } else if (item.kind === "final" || item.kind === "assistant") {
          lines.push(item.text || "", "");
        }
      }
      lines.push(`_cost: ${fmtCost(att.cost?.cny)} · ${att.cost?.requests || 0} requests_`, "");
    }
    if (rev.review) lines.push(`## Review: ${rev.review.decision}`, "", rev.review.findings || "", "");
  }
  saveExport(`${(data.title || data.task_id).replace(/[^\w\u4e00-\u9fa5.-]+/g, "_").slice(0, 60)}.md`, lines.join("\n"));
}

function exportJson() {
  if (!S.stream) return toast("no data", true);
  saveExport(`${S.selected.id.replace(/[^\w.-]+/g, "_")}.json`, JSON.stringify(S.stream, null, 2));
}

async function saveExport(name, content) {
  try {
    if (TAURI) {
      const path = await invoke("save_export", { suggestedName: name, content });
      if (path) toast(t("export.saved", { path }));
    } else {
      const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = name;
      a.click();
      URL.revokeObjectURL(a.href);
    }
  } catch (e) {
    toast(`${t("export.failed")}: ${e.message || e}`, true);
  }
}

/* ------------------------------------------------------------------ timers / boot */
function restartTimers() {
  clearInterval(S.timers.bootstrap);
  clearInterval(S.timers.stream);
  S.timers.bootstrap = setInterval(loadBootstrap, 10000);
  if (S.settings.autoRefresh) {
    S.timers.stream = setInterval(() => { if (!document.hidden) loadStream(); }, Number(S.settings.interval) || 5000);
  }
}

function showEmpty() {
  $("#taskView").hidden = true;
  $("#emptyState").hidden = false;
}

function bindUi() {
  $$("#typeFilters .chip").forEach((chip) => chip.addEventListener("click", () => {
    S.typeFilter = chip.dataset.type;
    $$("#typeFilters .chip").forEach((c) => c.classList.toggle("on", c === chip));
    renderStream();
  }));
  $$(".side-filters .chip").forEach((chip) => chip.addEventListener("click", () => {
    S.scope = chip.dataset.scope;
    $$(".side-filters .chip").forEach((c) => c.classList.toggle("on", c === chip));
    renderTaskList();
  }));
  $("#chkTests").addEventListener("change", (e) => { S.settings.showTests = e.target.checked; saveLocal(); renderTaskList(); });
  $("#taskSearch").addEventListener("input", (e) => { S.taskQuery = e.target.value; renderTaskList(); });
  $("#streamSearch").addEventListener("input", (e) => { S.streamQuery = e.target.value; renderStream(); });
  $("#stream").addEventListener("scroll", () => {
    const el = $("#stream");
    const near = el.scrollTop + el.clientHeight >= el.scrollHeight - 90;
    S.follow = near;
    if (near) $("#newMsgPill").hidden = true;
  });
  $("#newMsgPill").addEventListener("click", scrollToLatest);
  $("#btnLatest").addEventListener("click", scrollToLatest);
  $("#btnExpandAll").addEventListener("click", () => { for (const [k, v] of S.itemsByKey) if (v.kind === "tool") S.expandedTools.add(k); renderStream(); });
  $("#btnCollapseAll").addEventListener("click", () => { S.expandedTools.clear(); S.expanded.clear(); S.expandedNodes.clear(); renderStream(); });
  $("#btnUsage").addEventListener("click", openUsage);
  $("#btnCloseUsage").addEventListener("click", closeUsage);
  $("#drawerMask").addEventListener("click", closeUsage);
  $("#btnDetails").addEventListener("click", () => { const p = $("#detailsPanel"); p.hidden = !p.hidden; if (!p.hidden) renderDetails(); });
  $("#btnCloseDetails").addEventListener("click", () => { $("#detailsPanel").hidden = true; });
  $("#btnSettings").addEventListener("click", openSettings);
  $("#btnCloseSettings").addEventListener("click", () => { $("#settingsModal").hidden = true; });
  $("#btnSaveSettings").addEventListener("click", saveSettings);
  $("#btnRescan").addEventListener("click", rescan);
  $("#btnOpenConfig").addEventListener("click", () => invoke("open_config_dir").catch(() => {}));
  $("#btnResetSettings").addEventListener("click", resetSettings);
  $("#btnQuitApp").addEventListener("click", () => invoke("quit_app").catch(() => window.close()));
  $("#btnSearch").addEventListener("click", openSearch);
  $("#btnCloseSearch").addEventListener("click", closeSearch);
  $("#globalSearchInput").addEventListener("input", () => { clearTimeout(S.searchTimer); S.searchTimer = setTimeout(runSearch, 350); });
  $("#btnExport").addEventListener("click", () => { const m = $("#exportMenu"); m.hidden = !m.hidden; });
  $$("#exportMenu [data-export]").forEach((el) => el.addEventListener("click", () => {
    $("#exportMenu").hidden = true;
    if (el.dataset.export === "md") exportMarkdown(); else exportJson();
  }));
  $("#btnWizardDone").addEventListener("click", wizardDone);
  $("#btnWizardDemo").addEventListener("click", async () => {
    try {
      await api("/api/desktop/config", { method: "POST", body: { demo: true } });
      localStorage.setItem("abm.wizardDone", "1");
      $("#wizard").hidden = true;
      await loadBootstrap();
    } catch (e) { toast(e.message, true); }
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".menu-wrap")) $("#exportMenu").hidden = true;
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeUsage(); closeSearch(); $("#settingsModal").hidden = true; $("#wizard").hidden = true; $("#exportMenu").hidden = true;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openSearch(); }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") {
      e.preventDefault();
      if (S.selected) $("#streamSearch").focus(); else $("#taskSearch").focus();
    }
  });
  // splitter
  const splitter = $("#splitter"), sidebar = $("#sidebar");
  let dragging = false;
  splitter.addEventListener("mousedown", (e) => { dragging = true; splitter.classList.add("dragging"); document.body.style.cursor = "col-resize"; e.preventDefault(); });
  window.addEventListener("mousemove", (e) => {
    if (!dragging) return;
    const w = Math.min(440, Math.max(236, e.clientX));
    S.settings.sidebarWidth = w;
    document.documentElement.style.setProperty("--side-w", `${w}px`);
  });
  window.addEventListener("mouseup", () => {
    if (!dragging) return;
    dragging = false;
    splitter.classList.remove("dragging");
    document.body.style.cursor = "";
    saveLocal();
  });
  // tray / window events from Rust
  if (TAURI && TAURI.event) {
    TAURI.event.listen("open-settings", () => openSettings());
    TAURI.event.listen("focus-search", () => openSearch());
  }
}

async function boot() {
  try { S.settings = { ...DEFAULT_SETTINGS, ...JSON.parse(localStorage.getItem("abm.settings") || "{}") }; } catch (e) { /* ignore */ }
  applySettings();
  bindUi();
  const ok = await bootBackend();
  if (!ok) return;
  invoke("set_close_behavior", { toTray: S.settings.closeToTray }).catch(() => {});
  invoke("set_notifications_enabled", { enabled: S.settings.notifications }).catch(() => {});
  await loadBootstrap();
  restartTimers();
}

document.addEventListener("DOMContentLoaded", boot);
