// 页面逻辑都在这里。没有框架，改完刷新就能看到效果。
// 数据放 localStorage：对话、打开的标签页、模型配置各存一份。

const $ = (id) => document.getElementById(id);

// 常用的几个节点先拿到手，省得每次用到都去查
const chatEl = $('chat');
const textEl = $('text');
const sendBtn = $('send');
const personaSel = $('persona');
// 左上角的工作台下拉菜单
const featureSwitchBtn = $('featureSwitch');
const featureMenu = $('featureMenu');

// 模拟模式和真实模式分开存，免得演示时的假数据混进真实记录
const PFX = mockMode ? 'mock_' : '';
const STORE = {
  convs: PFX + 'chat_conversations',
  prefs: PFX + 'chat_prefs',
  models: PFX + 'chat_models'
};

const PERSONA = { default: '默认助手', teacher: '老师', friend: '朋友' };

// 默认给的三个预设，和原来的保持一致；用户可以在弹窗里改地址、模型名和 Key
const DEFAULT_MODELS = [
  { id: 'local', name: '本地 Qwen', base_url: 'http://127.0.0.1:8080/v1', model: 'qwen3-8b', api_key: '' },
  { id: 'siliconflow', name: '硅基流动', base_url: 'https://api.siliconflow.cn/v1', model: 'Qwen/Qwen2.5-7B-Instruct', api_key: '' },
  { id: 'deepseek', name: 'DeepSeek', base_url: 'https://api.deepseek.com/v1', model: 'deepseek-chat', api_key: '' }
];

// 写死的 SVG 图标，省得引第三方图标库
const ICON = {
  chat: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20 13.5a2.5 2.5 0 0 1-2.5 2.5H11l-4 3v-3h-.5A2.5 2.5 0 0 1 4 13.5v-7A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5z"/></svg>',
  logo: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M20 13.5a2.5 2.5 0 0 1-2.5 2.5H11l-4 3v-3h-.5A2.5 2.5 0 0 1 4 13.5v-7A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5z"/><circle cx="8.6" cy="10" r="1.1" fill="currentColor" stroke="none"/><circle cx="12" cy="10" r="1.1" fill="currentColor" stroke="none"/><circle cx="15.4" cy="10" r="1.1" fill="currentColor" stroke="none"/></svg>',
  plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
  close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  edit: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h4l10.5-10.5a2.1 2.1 0 0 0-3-3L5 17v3z"/><path d="M13.5 7.5l3 3"/></svg>',
  trash: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M9 7V5h6v2M6.5 7l.8 12.1A2 2 0 0 0 9.3 21h5.4a2 2 0 0 0 2-1.9L17.5 7M10 11v6M14 11v6"/></svg>',
  copy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/></svg>',
  moon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/></svg>',
  sun: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.6 4.6L6 6M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4"/></svg>',
  check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
  puzzle: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 4.5a2 2 0 1 1 4 0V6h3a1 1 0 0 1 1 1v3h1.5a2 2 0 1 1 0 4H18v3a1 1 0 0 1-1 1h-3v-1.5a2 2 0 1 0-4 0V18H7a1 1 0 0 1-1-1v-3H4.5a2 2 0 1 1 0-4H6V7a1 1 0 0 1 1-1h3V4.5z"/></svg>'
};

// ---------- 小工具 ----------
function uid(prefix) {
  return prefix + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
}
function clone(obj) {
  return JSON.parse(JSON.stringify(obj));
}
function readStore(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (e) {
    console.warn('读取本地数据失败：' + key, e);
    return fallback;
  }
}
function writeStore(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch (e) {
    toast('本地存储写不进去了，可能是空间满了');
    return false;
  }
}

// ---------- 状态 ----------
let models = readStore(STORE.models, null);
if (!Array.isArray(models) || !models.length) models = clone(DEFAULT_MODELS);
// 兜一下缺字段的旧数据，免得后面到处判空
models = models.map(m => ({
  id: m.id || uid('m'),
  name: m.name || '未命名模型',
  base_url: m.base_url || '',
  model: m.model || '',
  api_key: m.api_key || ''
}));

let convs = readStore(STORE.convs, []);
if (!Array.isArray(convs)) convs = [];
convs.forEach(c => {
  c.messages = Array.isArray(c.messages) ? c.messages : [];
  if (!models.some(m => m.id === c.modelId)) c.modelId = models[0].id;
  if (!c.persona) c.persona = 'default';
  if (!c.createdAt) c.createdAt = Date.now();
  if (!c.updatedAt) c.updatedAt = c.createdAt;
});

let prefs = Object.assign({ activeId: null, openTabs: [], theme: 'light', sidebarHidden: false }, readStore(STORE.prefs, {}));
prefs.openTabs = (prefs.openTabs || []).filter(id => convs.some(c => c.id === id));
if (prefs.activeId && convs.some(c => c.id === prefs.activeId)) {
  if (!prefs.openTabs.includes(prefs.activeId)) prefs.openTabs.push(prefs.activeId);
} else {
  prefs.activeId = prefs.openTabs[0] || null;
}

// 正在进行的请求不放进 convs（localStorage 存不了 AbortController），按对话 id 另外挂着。
// 关键点：每个对话各有一条自己的请求，互不阻塞，所以才敢说“两个对话同时跑”。
const runtime = new Map(); // convId -> { controller, kind, phase }

function getModel(id) {
  return models.find(m => m.id === id) || models[0];
}
function activeConv() {
  return convs.find(c => c.id === prefs.activeId) || null;
}
function saveConvs() { writeStore(STORE.convs, convs); }
function savePrefs() { writeStore(STORE.prefs, prefs); }
function saveModels() { writeStore(STORE.models, models); }

function focusComposer() {
  if (!textEl.disabled) {
    textEl.focus();
    // 光标放到末尾，切回来接着打
    const len = textEl.value.length;
    try { textEl.setSelectionRange(len, len); } catch (e) { /* 某些浏览器对隐藏元素会抛错，忽略 */ }
  }
}

// ---------- 提示条 ----------
function toast(msg, onClick) {
  const box = $('toastBox');
  const el = document.createElement('div');
  el.className = 'toast' + (onClick ? ' clickable' : '');
  el.textContent = msg;
  if (onClick) el.onclick = () => { el.remove(); onClick(); };
  box.appendChild(el);
  setTimeout(() => {
    el.classList.add('out');
    setTimeout(() => el.remove(), 220);
  }, 2800);
}

// ---------- 时间与分组 ----------
function pad2(n) { return n < 10 ? '0' + n : '' + n; }
function fmtTime(ts) {
  const d = new Date(ts);
  const now = new Date();
  const hm = pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  if (d.toDateString() === now.toDateString()) return hm;
  const yest = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  if (d.toDateString() === yest.toDateString()) return '昨天 ' + hm;
  if (d.getFullYear() === now.getFullYear()) return (d.getMonth() + 1) + '月' + d.getDate() + '日';
  return d.getFullYear() + '/' + (d.getMonth() + 1) + '/' + d.getDate();
}
function groupIndex(ts) {
  const now = new Date();
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  if (ts >= startToday) return 0;
  if (ts >= startToday - 86400000) return 1;
  if (ts >= startToday - 6 * 86400000) return 2;
  return 3;
}
function sortedConvs() {
  // 最近更新的排前面，跟大多数聊天软件一样
  return convs.slice().sort((a, b) => b.updatedAt - a.updatedAt);
}

// ---------- 对话的增删改切 ----------
// 停在别的功能里时，只要点的是对话相关的入口，都先切回对话
function backToChatFeature() {
  if (window.FeatureBridge && FeatureBridge.currentId() !== 'chat') {
    FeatureBridge.activate('chat');
  }
}

function newConv() {
  backToChatFeature();
  const cur = activeConv();
  // 当前已经是个空对话就别再建了，不然点两下就一排“新对话”
  if (cur && !cur.messages.length && !cur.renamed && !runtime.has(cur.id)) {
    focusComposer();
    return;
  }
  const c = {
    id: uid('c'),
    title: '新对话',
    renamed: false,
    // 新对话默认沿用当前选的模型，省得每次重选
    modelId: cur ? cur.modelId : models[0].id,
    persona: 'default',
    messages: [],
    createdAt: Date.now(),
    updatedAt: Date.now()
  };
  convs.unshift(c);
  prefs.openTabs.push(c.id);
  prefs.activeId = c.id;
  saveConvs();
  savePrefs();
  renderAll();
  focusComposer();
}

function openConv(id) {
  if (!convs.some(c => c.id === id)) return;
  backToChatFeature();
  if (!prefs.openTabs.includes(id)) prefs.openTabs.push(id);
  if (prefs.activeId === id) { focusComposer(); return; }
  prefs.activeId = id;
  savePrefs();
  renderAll();
  focusComposer();
}

function closeTab(id) {
  const idx = prefs.openTabs.indexOf(id);
  if (idx === -1) return;
  prefs.openTabs.splice(idx, 1);
  if (prefs.activeId === id) {
    // 关掉当前标签后先激活右边那个，没有就左边
    prefs.activeId = prefs.openTabs[idx] || prefs.openTabs[idx - 1] || null;
  }
  savePrefs();
  renderAll();
}

function deleteConv(id) {
  const c = convs.find(x => x.id === id);
  if (!c) return;
  if (!confirm('删除对话「' + c.title + '」？删了就找不回来了。')) return;
  // 后台还在生成的话先把请求掐掉，不然回来还往一个不存在的对话里写
  const rt = runtime.get(id);
  if (rt) {
    rt.controller.abort();
    runtime.delete(id);
  }
  convs = convs.filter(x => x.id !== id);
  prefs.openTabs = prefs.openTabs.filter(x => x !== id);
  if (prefs.activeId === id) {
    prefs.activeId = prefs.openTabs[0] || null;
    // 打开着的标签都删光了但还有别的对话，就把最近更新的那个顺手打开，别让主区空着
    if (!prefs.activeId && convs.length) {
      const next = sortedConvs()[0];
      prefs.openTabs.push(next.id);
      prefs.activeId = next.id;
    }
  }
  saveConvs();
  savePrefs();
  renderAll();
}

function makeTitle(value) {
  const clean = value.replace(/\s+/g, ' ').trim();
  return clean.length > 16 ? clean.slice(0, 16) + '…' : clean;
}

// ---------- 渲染：左侧列表 ----------
function renderSidebar() {
  // 普通聊天在后台收到回复时，不覆盖当前的辩论记录。
  if ($('app').dataset.feature === 'debate') {
    renderDebateHistory();
    return;
  }
  renderHistoryList(sortedConvs(), '还没有对话，点上面的按钮开一个');
}

// 对话和辩论都用这套日期分组和列表样式。
function renderHistoryList(records, emptyText) {
  const box = $('sessionList');
  box.replaceChildren();
  $('convCount').textContent = records.length || '';
  if (!records.length) {
    const empty = document.createElement('div');
    empty.className = 'side-empty';
    empty.textContent = emptyText;
    box.appendChild(empty);
    return;
  }
  const groups = [['今天', []], ['昨天', []], ['近 7 天', []], ['更早', []]];
  records.forEach(c => groups[groupIndex(c.updatedAt)][1].push(c));

  groups.forEach(([label, list]) => {
    if (!list.length) return;
    const head = document.createElement('div');
    head.className = 'group-label';
    head.textContent = label;
    box.appendChild(head);
    list.forEach(c => box.appendChild(sidebarItem(c)));
  });
}

function sidebarItem(c) {
  const debate = c.kind === 'debate';
  const busy = !debate && runtime.has(c.id);
  const active = c.id === (debate ? selectedDebate : prefs.activeId);
  const item = document.createElement('div');
  item.className = 'session-item' + (active ? ' active' : '') + (busy ? ' busy' : '');
  if (active) item.setAttribute('aria-current', 'true');
  item.title = c.title;

  const icon = document.createElement('span');
  icon.className = 'session-icon';
  icon.innerHTML = busy ? '<span class="spinner"></span>' : ICON.chat;

  const main = document.createElement('div');
  main.className = 'session-main';
  const name = document.createElement('div');
  name.className = 'session-name';
  name.textContent = c.title;
  const meta = document.createElement('div');
  meta.className = 'session-meta';
  const label = debate ? '圆桌辩论' : getModel(c.modelId).name;
  meta.textContent = busy ? '生成中…' : label + ' · ' + fmtTime(c.updatedAt);
  main.append(name, meta);
  item.append(icon, main);

  // 普通会话与辩论记录使用同一个删除入口，各自处理存储。
  item.tabIndex = 0;
  item.onkeydown = e => {
    if (e.target === item && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault();
      item.click();
    }
  };
  const ops = document.createElement('div');
  ops.className = 'session-ops';
  const ren = document.createElement('button');
  ren.className = 'session-op';
  ren.title = '重命名';
  ren.innerHTML = ICON.edit;
  ren.onclick = (e) => { e.stopPropagation(); openRename(c); };
  const del = document.createElement('button');
  del.className = 'session-op danger';
  del.title = debate ? '删除辩论' : '删除对话';
  del.setAttribute('aria-label', del.title + ' ' + c.title);
  del.innerHTML = ICON.trash;
  del.onclick = e => {
    e.stopPropagation();
    if (debate) deleteDebate(c.id);
    else deleteConv(c.id);
  };
  if (!debate) ops.append(ren);
  ops.append(del);

  item.append(ops);
  if (debate) {
    item.onclick = () => openDebate(c.id);
    return item;
  }
  item.onclick = () => openConv(c.id);
  // 双击也能改名，跟改文件名一个习惯
  item.ondblclick = () => openRename(c);
  return item;
}

// ---------- 渲染：顶部标签栏 ----------
function renderTabs() {
  const bar = $('tabbar');
  bar.innerHTML = '';
  prefs.openTabs.forEach(id => {
    const c = convs.find(x => x.id === id);
    if (!c) return;
    const busy = runtime.has(id);
    const tab = document.createElement('div');
    tab.className = 'tab' + (id === prefs.activeId ? ' active' : '') + (busy ? ' busy' : '');
    tab.title = c.title + ' · ' + getModel(c.modelId).name;

    const dot = document.createElement('span');
    dot.className = 'tab-dot';
    dot.innerHTML = busy ? '<span class="spinner"></span>' : '';

    const title = document.createElement('span');
    title.className = 'tab-title';
    title.textContent = c.title;

    const close = document.createElement('button');
    close.className = 'tab-close';
    close.title = '关闭标签（不会删除对话）';
    close.innerHTML = ICON.close;
    close.onclick = (e) => { e.stopPropagation(); closeTab(id); };

    tab.append(dot, title, close);
    tab.onclick = () => openConv(id);
    // 鼠标中键关闭，照着浏览器的习惯来
    tab.onmousedown = (e) => { if (e.button === 1) { e.preventDefault(); closeTab(id); } };
    bar.appendChild(tab);
  });

  const add = document.createElement('button');
  add.className = 'tab-add';
  add.title = '新建对话';
  add.innerHTML = ICON.plus;
  add.onclick = () => newConv();
  bar.appendChild(add);
}

// ---------- 渲染：标题区和模型标签 ----------
function renderHeader() {
  const c = activeConv();
  $('main').classList.toggle('no-conv', !c);
  if (!c) return;
  const m = getModel(c.modelId);
  const busy = runtime.has(c.id);
  $('convTitle').textContent = c.title;
  $('convSub').textContent = '当前模型：' + m.name + (m.model ? '（' + m.model + '）' : '')
    + ' · ' + c.messages.length + ' 条记录 · 人设：' + (PERSONA[c.persona] || '默认助手');
  $('clear').disabled = !c.messages.length && !busy;
  $('renameBtn').disabled = false;
}

function renderModelTabs() {
  const box = $('modelTabs');
  box.innerHTML = '';
  const c = activeConv();
  models.forEach(m => {
    const tab = document.createElement('button');
    tab.className = 'model-tab' + (c && c.modelId === m.id ? ' active' : '');
    tab.title = m.base_url + ' · ' + m.model;
    const dot = document.createElement('span');
    dot.className = 'model-dot';
    const label = document.createElement('span');
    label.textContent = m.name || '未命名模型';
    tab.append(dot, label);

    // 云端地址又没填 Key 的，挂个黄色小叹号提醒一下（本地地址不算）
    const isLocal = /127\.0\.0\.1|localhost/i.test(m.base_url || '');
    if (!isLocal && !m.api_key) {
      const warn = document.createElement('span');
      warn.className = 'model-warn';
      warn.textContent = '!';
      warn.title = '还没填 API Key，云端接口可能调不通';
      tab.appendChild(warn);
    }

    tab.onclick = () => {
      const cur = activeConv();
      if (!cur || cur.modelId === m.id) return;
      if (runtime.has(cur.id)) { toast('这个对话正在生成，等它结束再换模型'); return; }
      // 模型跟着对话走：切了只影响当前这一路，别的对话后台照跑
      cur.modelId = m.id;
      saveConvs();
      renderAll();
    };
    box.appendChild(tab);
  });

  const add = document.createElement('button');
  add.className = 'model-tab model-add';
  add.title = '添加模型接口';
  add.textContent = '＋';
  add.onclick = () => openModelModal();
  box.appendChild(add);
}

// ---------- 渲染：消息区 ----------
function renderAll() {
  renderSidebar();
  renderTabs();
  renderHeader();
  renderModelTabs();
  renderChat();
  updateComposer();
}

function renderChat() {
  const c = activeConv();
  chatEl.innerHTML = '';
  if (!c) {
    // 标签全关了的时候给个空状态，不至于一片白
    chatEl.innerHTML = '<div class="no-conv-tip">'
      + '<div class="welcome-logo">' + ICON.logo + '</div>'
      + '<h2>还没有打开对话</h2>'
      + '<p>从左边挑一个继续聊，或者直接开个新的。</p>'
      + '<button class="new-chat" id="noConvNew">' + ICON.plus + '<span>新建对话</span></button>'
      + '</div>';
    $('noConvNew').onclick = () => newConv();
    return;
  }
  if (!c.messages.length && !runtime.has(c.id)) {
    chatEl.appendChild(welcomeCard(c));
    return;
  }
  c.messages.forEach(m => chatEl.appendChild(renderMessage(c, m)));
  const rt = runtime.get(c.id);
  if (rt) chatEl.appendChild(renderPending(c, rt));
  scrollToBottom();
}

function scrollToBottom() {
  chatEl.scrollTop = chatEl.scrollHeight;
}

function welcomeCard(c) {
  const wrap = document.createElement('div');
  wrap.className = 'welcome';
  wrap.innerHTML = '<div class="welcome-logo">' + ICON.logo + '</div>'
    + '<h2>今天想聊点什么？</h2>'
    + '<p class="welcome-sub">当前模型是 <b></b>，回复和上下文只存在这台电脑的浏览器里。</p>'
    + '<div class="prompt-grid"></div>';
  // 模型名是用户能改的，用 textContent 塞进去，别拼 HTML
  wrap.querySelector('b').textContent = getModel(c.modelId).name;

  const samples = [
    ['解释概念', '用生活中常见的例子解释一下什么是“闭包”'],
    ['写段代码', '用 Python 写一个读取 CSV 并统计每列缺失值的函数'],
    ['润色文字', '帮我把这段话改得更正式一点：我们这个项目大概做了三个月，效果还行'],
    ['列个计划', '帮我安排一个周末两天的杭州行程，节奏别太赶']
  ];
  const grid = wrap.querySelector('.prompt-grid');
  samples.forEach(([tag, q]) => {
    const btn = document.createElement('button');
    btn.className = 'prompt-card';
    const t = document.createElement('span');
    t.className = 'prompt-tag';
    t.textContent = tag;
    const p = document.createElement('span');
    p.className = 'prompt-text';
    p.textContent = q;
    btn.append(t, p);
    btn.onclick = () => {
      if (runtime.has(c.id)) return;
      textEl.value = q;
      autoGrow();
      send();
    };
    grid.appendChild(btn);
  });
  return wrap;
}

function botAvatar() {
  const a = document.createElement('div');
  a.className = 'avatar';
  a.innerHTML = ICON.logo;
  return a;
}

function renderMessage(c, m) {
  const row = document.createElement('div');

  if (m.role === 'user') {
    row.className = 'msg msg-user';
    const bubble = document.createElement('div');
    bubble.className = 'bubble-user';
    bubble.textContent = m.content;
    row.appendChild(bubble);
    return row;
  }

  row.className = 'msg msg-bot';
  row.appendChild(botAvatar());
  const body = document.createElement('div');
  body.className = 'msg-body';

  if (m.role === 'error') {
    // 报错也当成一条消息留在记录里，刷新之后还看得到是哪儿挂了
    const err = document.createElement('div');
    err.className = 'error-box';
    err.textContent = '请求失败：' + (m.content || '未知错误');
    body.appendChild(err);
    row.appendChild(body);
    return row;
  }

  // assistant
  const content = document.createElement('div');
  content.className = 'markdown';
  content.innerHTML = renderMarkdown(m.content);
  enhanceCodeBlocks(content);
  body.appendChild(content);

  const busy = runtime.has(c.id);
  const actions = document.createElement('div');
  actions.className = 'msg-actions';

  const copyBtn = actionBtn('复制', ICON.copy, () => copyText(m.content, copyBtn));
  actions.appendChild(copyBtn);

  [['brief', '更简洁'], ['detail', '更详细'], ['example', '举例子']].forEach(([style, label]) => {
    const b = actionBtn(label, '', () => rewrite(c, m.content, style));
    b.disabled = busy;
    actions.appendChild(b);
  });

  if (m.model) {
    const tag = document.createElement('span');
    tag.className = 'msg-model';
    tag.textContent = '由 ' + m.model + ' 生成';
    tag.title = fmtTime(m.ts || Date.now());
    actions.appendChild(tag);
  }
  body.appendChild(actions);
  row.appendChild(body);
  return row;
}

function actionBtn(label, icon, handler) {
  const b = document.createElement('button');
  b.className = 'act-btn';
  if (icon) b.innerHTML = icon;
  const s = document.createElement('span');
  s.textContent = label;
  b.appendChild(s);
  b.onclick = handler;
  return b;
}

function renderPending(c, rt) {
  const row = document.createElement('div');
  row.className = 'msg msg-bot';
  row.appendChild(botAvatar());
  const body = document.createElement('div');
  body.className = 'msg-body';
  const box = document.createElement('div');
  box.className = 'pending';
  const dots = document.createElement('span');
  dots.className = 'dots';
  dots.innerHTML = '<i></i><i></i><i></i>';
  const label = document.createElement('span');
  label.textContent = (rt.kind === 'rewrite' ? '正在改写' : '正在等 ' + getModel(c.modelId).name + ' 回复') + '…';
  box.append(dots, label);
  body.appendChild(box);
  row.appendChild(body);
  return row;
}

// ---------- Markdown 和代码块 ----------
function renderMarkdown(src) {
  if (typeof marked === 'undefined') {
    // marked.min.js 没加载上的时候至少别白屏
    const div = document.createElement('div');
    div.textContent = src;
    return div.innerHTML.replace(/\n/g, '<br>');
  }
  try {
    return marked.parse(src);
  } catch (e) {
    // 模型偶尔会吐出格式很怪的 Markdown，解析失败就退回纯文本
    const div = document.createElement('div');
    div.textContent = src;
    return div.innerHTML;
  }
}

// marked 渲染完的代码块只有 <pre><code>，外面包一层带语言名和复制按钮的壳
function enhanceCodeBlocks(root) {
  root.querySelectorAll('pre').forEach(pre => {
    const code = pre.querySelector('code');
    const match = code && code.className.match(/language-([\w-]+)/);
    const box = document.createElement('div');
    box.className = 'code-box';
    const head = document.createElement('div');
    head.className = 'code-head';
    const lang = document.createElement('span');
    lang.textContent = match ? match[1] : 'code';
    const btn = document.createElement('button');
    btn.className = 'code-copy';
    btn.textContent = '复制';
    btn.onclick = () => {
      const txt = code ? code.textContent : pre.textContent;
      copyToClipboard(txt).then(ok => {
        btn.textContent = ok ? '已复制' : '复制失败';
        setTimeout(() => { btn.textContent = '复制'; }, 1400);
      });
    };
    head.append(lang, btn);
    pre.parentNode.insertBefore(box, pre);
    box.append(head, pre);
  });
}

// 复制纯文本原文，不是页面上渲染后的 HTML
function copyToClipboard(txt) {
  if (navigator.clipboard && window.isSecureContext) {
    return navigator.clipboard.writeText(txt).then(() => true).catch(() => fallbackCopy(txt));
  }
  return Promise.resolve(fallbackCopy(txt));
}
function fallbackCopy(txt) {
  // file:// 下 navigator.clipboard 经常不给用，拿隐藏的 textarea 兜底
  const ta = document.createElement('textarea');
  ta.value = txt;
  ta.style.position = 'fixed';
  ta.style.left = '-9999px';
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
  ta.remove();
  return ok;
}
function copyText(txt, btn) {
  copyToClipboard(txt).then(ok => {
    const span = btn.querySelector('span');
    if (!span) return;
    span.textContent = ok ? '已复制' : '复制失败';
    setTimeout(() => { span.textContent = '复制'; }, 1400);
  });
}

// ---------- 输入区 ----------
function updateComposer() {
  const c = activeConv();
  const rt = c ? runtime.get(c.id) : null;
  const busy = !!rt;
  $('composerWrap').classList.toggle('busy', busy);
  sendBtn.classList.toggle('stop', busy);
  sendBtn.title = busy ? '停止生成' : '发送';
  sendBtn.disabled = !c;
  textEl.disabled = !c;
  personaSel.disabled = !c || busy;

  if (!c) {
    $('composerHint').textContent = '';
  } else if (busy) {
    $('composerHint').textContent = rt.phase + '… 可以切到别的标签继续聊';
  } else {
    const used = c.messages.filter(m => m.role === 'user' || m.role === 'assistant').length;
    $('composerHint').textContent = getModel(c.modelId).name + ' · 已带 ' + used + ' 条上下文';
  }
}

function autoGrow() {
  textEl.style.height = 'auto';
  textEl.style.height = Math.min(textEl.scrollHeight, 180) + 'px';
}

function send() {
  const c = activeConv();
  if (!c) return;
  if (runtime.has(c.id)) {
    toast('这个对话还在生成，等它结束或者点停止');
    return;
  }
  const value = textEl.value.trim();
  if (!value) return;

  // 先把用户这句记下来；回答等接口回来再补，中途停掉也不会留半截记录
  const isFirst = !c.messages.some(m => m.role === 'user');
  c.messages.push({ role: 'user', content: value, ts: Date.now() });
  c.updatedAt = Date.now();
  // 第一句话拿来当标题，跟大多数聊天软件一样；手动改过名的不动
  if (isFirst && !c.renamed) c.title = makeTitle(value);

  textEl.value = '';
  autoGrow();
  saveConvs();
  runRequest(c, 'chat', {});
  // 把焦点还给输入框：不然焦点留在发送按钮上，再按回车会变成“停止生成”
  focusComposer();
}

// 发一次请求。kind 是 chat 或 rewrite，两路对话各调各的，这里没有用队列串起来
async function runRequest(c, kind, opts) {
  const model = getModel(c.modelId);
  const rt = {
    controller: new AbortController(),
    kind: kind,
    phase: kind === 'rewrite' ? '正在改写' : '正在思考'
  };
  runtime.set(c.id, rt);
  renderAll();

  // 请求体按后端约定来：人设 + 是否走 agent + 这一路自己的模型配置 + 上下文
  const payload = {
    persona: kind === 'rewrite' ? 'default' : c.persona,
    agent: kind !== 'rewrite',
    config: { base_url: model.base_url, model: model.model, api_key: model.api_key },
    messages: kind === 'rewrite'
      ? [{ role: 'user', content: opts.prompt || '' }]
      : c.messages
          .filter(m => m.role === 'user' || m.role === 'assistant')
          .map(m => ({ role: m.role, content: m.content }))
  };

  try {
    const data = await chatApi(payload, rt.controller.signal);
    // 等接口的这段时间里对话可能被删了，重新按 id 找一遍
    const latest = convs.find(x => x.id === c.id);
    if (!latest) return;
    const reply = data && typeof data.reply === 'string' ? data.reply : '（后端返回里没有 reply 字段）';
    const content = kind === 'rewrite'
      ? '**' + (opts.label || '改写') + '版**\n\n' + reply
      : reply;
    latest.messages.push({ role: 'assistant', content: content, model: model.name, ts: Date.now() });
    latest.updatedAt = Date.now();
    saveConvs();
    // 后台跑完的对话给个提示，点一下就能跳过去
    if (prefs.activeId !== latest.id) {
      toast('「' + latest.title + '」回复好了，点这里查看', () => openConv(latest.id));
    }
  } catch (err) {
    const latest = convs.find(x => x.id === c.id);
    if (!latest) return;
    if (err && err.name === 'AbortError') {
      toast('已停止生成');
    } else {
      latest.messages.push({ role: 'error', content: (err && err.message) || '请求失败', ts: Date.now() });
      latest.updatedAt = Date.now();
      saveConvs();
    }
  } finally {
    // 只有还挂着这次请求才清，防止旧请求收尾时把新请求的状态误删了
    if (runtime.get(c.id) === rt) runtime.delete(c.id);
    if (convs.some(x => x.id === c.id)) {
      renderAll();
      if (prefs.activeId === c.id) focusComposer();
    }
  }
}

function rewrite(c, original, style) {
  if (runtime.has(c.id)) {
    toast('当前对话还在生成，等它跑完再改写');
    return;
  }
  const conf = {
    brief: ['更简洁', '请把下面的回答压缩成一句话，保留核心结论。'],
    detail: ['更详细', '请把下面的回答扩展成更详细的讲解，分点说明。'],
    example: ['举例子', '请用一个贴近生活的例子重新解释下面的回答。']
  }[style];
  if (!conf) return;
  const prompt = conf[1] + '\n\n原回答：\n' + original;
  runRequest(c, 'rewrite', { prompt: prompt, label: conf[0] });
}

function stopGeneration() {
  const c = activeConv();
  if (!c) return;
  const rt = runtime.get(c.id);
  if (rt) rt.controller.abort();
}

function clearCurrent() {
  const c = activeConv();
  if (!c) return;
  const rt = runtime.get(c.id);
  if (!c.messages.length && !rt) return;
  if (!confirm('清空当前对话的上下文？模型会忘掉前面聊过的内容。')) return;
  if (rt) {
    rt.controller.abort();
    runtime.delete(c.id);
  }
  c.messages = [];
  if (!c.renamed) c.title = '新对话';
  c.updatedAt = Date.now();
  saveConvs();
  renderAll();
  focusComposer();
}

// ---------- 重命名弹窗 ----------
let renaming = null;
function openRename(c) {
  renaming = c;
  const input = $('renameInput');
  input.value = c.title;
  $('renameModal').classList.add('show');
  input.focus();
  input.select();
}
function closeRename() {
  $('renameModal').classList.remove('show');
  renaming = null;
}
function submitRename() {
  if (!renaming) return;
  const name = $('renameInput').value.trim();
  if (!name) return; // 空名字直接不理
  renaming.title = name;
  renaming.renamed = true; // 加了标记，后面自动起标题就不会覆盖它
  saveConvs();
  closeRename();
  renderAll();
}
$('renameOk').onclick = submitRename;
$('renameCancel').onclick = closeRename;
$('renameClose').onclick = closeRename;
$('renameInput').onkeydown = (e) => {
  if (e.key === 'Enter') submitRename();
  if (e.key === 'Escape') closeRename();
};
$('renameModal').onclick = (e) => {
  if (e.target.id === 'renameModal') closeRename();
};
$('renameBtn').onclick = () => {
  const c = activeConv();
  if (c) openRename(c);
};

// ---------- 模型配置弹窗 ----------
let modalModelId = null;
const MF_FIELDS = { mfName: 'name', mfBase: 'base_url', mfModel: 'model', mfKey: 'api_key' };

function openModelModal(editId) {
  const c = activeConv();
  const wanted = editId || (c && c.modelId) || models[0].id;
  modalModelId = models.some(m => m.id === wanted) ? wanted : models[0].id;
  $('mfHint').textContent = mockMode
    ? '现在是模拟模式，配置只存在本地，不会真的发请求。想联调的话运行 python dev.py，再打开 http://127.0.0.1:5173/。'
    : '配置只保存在这台电脑的浏览器里。本地模型不用填 Key，云端接口一般都要；演示时别填真实密钥。';
  $('modelModal').classList.add('show');
  renderModelModal();
  fillModelForm();
}
function closeModelModal() {
  $('modelModal').classList.remove('show');
}
function renderModelModal() {
  const box = $('modelList');
  box.innerHTML = '';
  models.forEach(m => {
    const item = document.createElement('button');
    item.type = 'button';
    item.className = 'model-item' + (m.id === modalModelId ? ' active' : '');
    const n = document.createElement('span');
    n.className = 'model-item-name';
    n.textContent = m.name || '未命名模型';
    const u = document.createElement('span');
    u.className = 'model-item-model';
    u.textContent = m.model || '还没填模型名';
    item.append(n, u);
    item.onclick = () => {
      modalModelId = m.id;
      renderModelModal();
      fillModelForm();
    };
    box.appendChild(item);
  });
  $('modelDelete').disabled = models.length <= 1;
}
function fillModelForm() {
  const m = models.find(x => x.id === modalModelId) || models[0];
  $('mfName').value = m.name;
  $('mfBase').value = m.base_url;
  $('mfModel').value = m.model;
  $('mfKey').value = m.api_key;
}
Object.keys(MF_FIELDS).forEach(fieldId => {
  $(fieldId).addEventListener('input', () => {
    const m = models.find(x => x.id === modalModelId);
    if (!m) return;
    const prop = MF_FIELDS[fieldId];
    const raw = $(fieldId).value;
    m[prop] = prop === 'name' ? (raw.trim() || '未命名模型') : raw.trim();
    saveModels();
    // 改完就生效，不用再点保存
    renderModelModal();
    renderModelTabs();
    renderHeader();
    if (activeConv() && !activeConv().messages.length) renderChat();
    updateComposer();
  });
});

$('modelAdd').onclick = () => {
  const m = { id: uid('m'), name: '自定义模型', base_url: 'http://127.0.0.1:8080/v1', model: '', api_key: '' };
  models.push(m);
  modalModelId = m.id;
  saveModels();
  renderModelModal();
  fillModelForm();
  renderModelTabs();
  $('mfName').focus();
  $('mfName').select();
};

$('modelDelete').onclick = () => {
  if (models.length <= 1) { toast('至少得留一个模型'); return; }
  const m = models.find(x => x.id === modalModelId);
  if (!m) return;
  if (!confirm('删除模型「' + m.name + '」？正在用它的对话会自动换回第一个模型。')) return;
  models = models.filter(x => x.id !== m.id);
  convs.forEach(c => { if (c.modelId === m.id) c.modelId = models[0].id; });
  modalModelId = models[0].id;
  saveModels();
  saveConvs();
  renderModelModal();
  fillModelForm();
  renderAll();
};

$('modelReset').onclick = () => {
  if (!confirm('恢复成默认的三个预设？自己加的模型和填过的 Key 都会被清掉。')) return;
  models = clone(DEFAULT_MODELS);
  convs.forEach(c => { if (!models.some(m => m.id === c.modelId)) c.modelId = models[0].id; });
  modalModelId = models[0].id;
  saveModels();
  saveConvs();
  renderModelModal();
  fillModelForm();
  renderAll();
};

$('modelClose').onclick = closeModelModal;
$('modelModal').onclick = (e) => {
  if (e.target.id === 'modelModal') closeModelModal();
};
$('cfgToggle').onclick = () => openModelModal();
$('modelManage').onclick = () => openModelModal();

document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return;
  if (!featureMenu.hidden) closeFeatureMenu();
  else if ($('modelModal').classList.contains('show')) closeModelModal();
  else if ($('renameModal').classList.contains('show')) closeRename();
});

// ---------- 功能切换（注册、挂载、切换都在 features.js，这里只画菜单和切换主区显示） ----------
function renderFeatureMenu() {
  if (!window.FeatureBridge) return;
  const listEl = $('featureMenuList');
  listEl.innerHTML = '';
  const curId = FeatureBridge.currentId();
  FeatureBridge.list().forEach(f => {
    const item = document.createElement('button');
    item.type = 'button';
    item.className = 'feature-item' + (f.id === curId ? ' active' : '');
    item.setAttribute('role', 'menuitemradio');
    item.setAttribute('aria-checked', f.id === curId ? 'true' : 'false');
    item.title = f.description || f.name;

    const ico = document.createElement('span');
    ico.className = 'feature-item-icon';
    // 菜单图标是功能文件自己给的 SVG 片段，没给就用拼图图标兜底
    ico.innerHTML = f.icon || ICON.puzzle;

    const text = document.createElement('span');
    text.className = 'feature-item-text';
    const nm = document.createElement('span');
    nm.className = 'feature-item-name';
    nm.textContent = f.name;
    text.appendChild(nm);
    if (f.description) {
      const desc = document.createElement('span');
      desc.className = 'feature-item-desc';
      desc.textContent = f.description;
      text.appendChild(desc);
    }

    const check = document.createElement('span');
    check.className = 'feature-check';
    check.innerHTML = ICON.check;

    item.append(ico, text, check);
    item.onclick = () => {
      closeFeatureMenu();
      FeatureBridge.activate(f.id);
    };
    listEl.appendChild(item);
  });
}

function openFeatureMenu() {
  renderFeatureMenu();
  featureMenu.hidden = false;
  featureSwitchBtn.setAttribute('aria-expanded', 'true');
}

function closeFeatureMenu() {
  featureMenu.hidden = true;
  featureSwitchBtn.setAttribute('aria-expanded', 'false');
}

document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !featureMenu.hidden) {
    closeFeatureMenu();
    featureSwitchBtn.focus();
  }
});

// 切了功能以后：对话走原来的主界面，其它功能把主区让给舞台
function applyFeatureUi(id) {
  const isChat = id === 'chat';
  $('app').dataset.feature = id;
  const debate = id === 'debate';
  const label = debate ? '新建辩论' : '新建对话';
  $('newChat').title = label;
  $('newChat').querySelector('span').textContent = label;
  $('historyTitle').textContent = debate ? '辩论记录' : '对话记录';
  if (debate) {
    renderSidebar();
    showCurrentDebate();
  }
  $('main').classList.toggle('feature-mode', !isChat);
  if (isChat) {
    // 在别的功能里的时候对话可能被改过（比如删了对话），切回来重画一遍最稳
    renderAll();
    focusComposer();
  }
  if (!featureMenu.hidden) renderFeatureMenu();
}

// ---------- 主题 / 侧栏 ----------
function applyTheme() {
  const dark = prefs.theme === 'dark';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  const btn = $('themeBtn');
  btn.querySelector('svg').outerHTML = dark ? ICON.sun : ICON.moon;
  btn.querySelector('span').textContent = dark ? '浅色模式' : '深色模式';
}
function applySidebar() {
  $('app').classList.toggle('side-hidden', !!prefs.sidebarHidden);
}

// ---------- 事件绑定 ----------
$('newChat').onclick = () => {
  if (FeatureBridge.currentId() === 'debate') openDebate('new');
  else newConv();
};

// 功能切换按钮：点开 / 收起菜单；点菜单外面也收起来
featureSwitchBtn.onclick = (e) => {
  e.stopPropagation();
  if (featureMenu.hidden) openFeatureMenu();
  else closeFeatureMenu();
};
// 点击嵌入的辩论页时，外层页面收不到 click，但会失去焦点。
window.addEventListener('blur', closeFeatureMenu);
document.addEventListener('click', (e) => {
  if (featureMenu.hidden) return;
  if (featureMenu.contains(e.target) || featureSwitchBtn.contains(e.target)) return;
  closeFeatureMenu();
});
$('sideToggle').onclick = () => {
  prefs.sidebarHidden = !prefs.sidebarHidden;
  savePrefs();
  applySidebar();
};
$('themeBtn').onclick = () => {
  prefs.theme = prefs.theme === 'dark' ? 'light' : 'dark';
  savePrefs();
  applyTheme();
};
$('clear').onclick = clearCurrent;

personaSel.onchange = () => {
  const c = activeConv();
  if (!c) return;
  c.persona = personaSel.value;
  saveConvs();
  renderHeader();
  updateComposer();
};

sendBtn.onclick = () => {
  const c = activeConv();
  if (c && runtime.has(c.id)) stopGeneration();
  else send();
};

textEl.addEventListener('input', autoGrow);
textEl.addEventListener('keydown', (e) => {
  // 中文输入法选字时的回车不算发送，不然打字时按回车就发出去了
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    send();
  }
});

// ---------- 启动 ----------
function init() {
  applyTheme();
  applySidebar();
  if (mockMode) $('mockBadge').hidden = false;

  // 第一次打开（或者记录被清过）先给个空对话，页面不至于空荡荡
  if (!convs.length) {
    const c = {
      id: uid('c'),
      title: '新对话',
      renamed: false,
      modelId: models[0].id,
      persona: 'default',
      messages: [],
      createdAt: Date.now(),
      updatedAt: Date.now()
    };
    convs.push(c);
    prefs.openTabs = [c.id];
    prefs.activeId = c.id;
    saveConvs();
    savePrefs();
  }

  // 接上功能切换接口：注册和切换的活都是 features.js 干，这里只把舞台节点和提示能力交过去
  if (window.FeatureBridge) {
    FeatureBridge.on('change', (info) => applyFeatureUi(info.id));
    FeatureBridge.on('registry', () => { if (!featureMenu.hidden) renderFeatureMenu(); });
    FeatureBridge.connect({
      stageEl: $('featureStage'),
      host: { toast: toast }
    });
  } else {
    console.warn('features.js 没加载，左上角的功能切换暂时用不了');
  }

  renderAll();
  focusComposer();
}
init();
