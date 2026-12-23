// 一个页面只负责一场辩论。切换历史时重新读取保存的结果。
const byId = id => document.getElementById(id);
const saved = JSON.parse(byId('saved').textContent);
const phases = ['初答', '交流', '复投'];
const titles = {初答: '独立回答', 交流: '观点交流', 复投: '独立复投'};
const names = {PASS:'获邀后主动沉默', SKIP:'未获邀请', FILTER:'获邀后提交，重复已过滤',
               SUPPLEMENT:'简短补充', SPEAK:'展开发言', ERROR:'请求异常'};
const hints = {PASS:'已阅读公开材料，暂无补充。', SKIP:'初答相似，跳过发言，保留复投资格。',
               FILTER:'发言内容已在公开记录中出现。', ERROR:'本阶段未收到有效回答。'};
let model = '';
let sessionModel = '';  // 本场实际使用的模型，与输入框中下一场的选择分开
let invitationSummary = '';
let invitedPeople = [];
let running = false;
let following = true;

// 模型给出的内容都作为纯文本插入。
function add(parent, tag, css = '', text = '') {
  const element = document.createElement(tag);
  element.className = css;
  element.textContent = text;
  parent.append(element);
  return element;
}

function setSidebar(open) {
  document.body.classList.toggle('closed', !open);
}
// 工作台自带左侧栏。只有单独启动的辩论页才需要自己的侧栏。
const workbench = byId('workbenchHistory');
// 兼容组员单独启动的本地前端，只向这两个本机地址发送标题。
const devOrigin = 'http://127.0.0.1:5173';
const workbenchOrigin = document.referrer.startsWith(devOrigin + '/') ? devOrigin : location.origin;
let records = {};
function sendHistory(selected) {
  const data = {type:'debateHistory', records, selected};
  window.parent.postMessage(data, workbenchOrigin);
}

async function deleteRecord(id) {
  const notify = message => window.parent.postMessage({type:'debateNotice', message}, workbenchOrigin);
  if (running) return notify('请待本轮完成后再删除记录。');
  if (!confirm('删除辩论「' + records[id] + '」？记录将移入本地回收目录。')) return;
  try {
    const response = await fetch('/history/' + encodeURIComponent(id), {method:'DELETE'});
    const result = await response.json();
    if (!response.ok) return notify(result.error);
    delete records[id];
    const current = new URLSearchParams(location.search).get('id');
    notify('已移入本地回收目录。');
    if (current === id) {
      location.replace('/?embedded=1&id=new');
    } else {
      sendHistory(current);
    }
  } catch {
    notify('删除失败，请检查工作台服务。');
  }
}

if (workbench) {
  records = JSON.parse(workbench.textContent);
  sendHistory(new URLSearchParams(location.search).get('id'));
  window.addEventListener('message', event => {
    if (event.source !== window.parent || event.origin !== workbenchOrigin) return;
    if (event.data?.type === 'deleteDebate' && Object.hasOwn(records, event.data.id)) {
      return deleteRecord(event.data.id);
    }
    if (event.data?.type !== 'openDebate') return;
    const id = event.data.id;
    if (id !== 'new' && !Object.hasOwn(records, id)) return;
    if (running) {
      window.parent.postMessage({type:'debateBusy'}, event.origin);
      return;
    }
    if (byId('prompt').value.trim() && !confirm('当前问题还没提交。要放弃这份草稿吗？')) return;
    location.replace('/?embedded=1&id=' + encodeURIComponent(id));
  });
} else {
  setSidebar(window.innerWidth > 820);
  byId('hideBar').onclick = byId('shade').onclick = () => setSidebar(false);
  byId('showBar').onclick = () => setSidebar(true);
}

// 本地千问负责问卷。辩论参与者在问卷中单独选择。
let available = [];
let cloud = {};
let sessionSeats = {};
let seats = [];
const letters = 'ABCDEF';

function modelName(id) {
  if (id === 'deepseek-flash') return 'DeepSeek Flash · API';
  if (id === 'deepseek-cli') return 'DeepSeek · DSH CLI';
  if (id?.startsWith('codex:')) return 'Codex · ' + id.slice(6);
  return id === 'qwen3-8b' ? 'Qwen3-8B' : id;
}

function recommended() {
  // 优先不同厂商，不额外请求模型。保留三人实验使用的 6.1。
  const enabled = Object.keys(cloud).filter(id => cloud[id]);
  const ds = enabled.find(id => id.startsWith('deepseek'));
  const gpt = cloud['codex:gpt-6.1-sol'] ? 'codex:gpt-6.1-sol' : enabled.find(id => id.startsWith('codex:'));
  return [...new Set([model, ds, gpt, ...available, ...enabled].filter(Boolean))];
}

function chooseSeats() {
  const members = byId('members');
  members.replaceChildren();
  byId('seatNote').textContent = '';
  byId('allowCloud').checked = false;
  byId('cloudNotice').hidden = !seats.some(id => cloud[id]);
  byId('addSeat').disabled = seats.length >= letters.length;
  byId('seatCount').textContent = seats.length + ' 位参与者 · 可选 2–6 位';
  seats.forEach((id, index) => {
    const row = add(members, 'div', 'seat');
    avatar(row, id);
    const select = add(row, 'select');
    select.id = 'seat' + letters[index];
    select.setAttribute('aria-label', '参与模型 ' + (index + 1));
    for (const choice of [...available, ...Object.keys(cloud)]) {
      const option = add(select, 'option', '', modelName(choice));
      option.value = choice;
      option.disabled = cloud[choice] === false;
      if (option.disabled) option.textContent += '（未启用）';
    }
    select.value = id;
    select.onchange = () => {
      seats[index] = select.value;
      chooseSeats();
    };
    const remove = add(row, 'button', 'remove', '×');
    remove.type = 'button';
    remove.disabled = seats.length <= 2;
    remove.setAttribute('aria-label', '移除第 ' + (index + 1) + ' 位参与者');
    remove.onclick = () => { seats.splice(index, 1); chooseSeats(); };
  });
}

byId('addSeat').onclick = () => {
  seats.push(recommended().find(id => !seats.includes(id)) || model);
  chooseSeats();
};
byId('autoSeats').onclick = () => {
  const pool = recommended();
  seats = seats.map((_, i) => pool[i] || model);
  chooseSeats();
};
// 只有点击时才让本地模型选人。只接受列表内的编号，云端仍要用户确认。
byId('aiSeats').onclick = async () => {
  if (running || !draft) return;
  // API 和 CLI 是同一家服务的两种接入方式，自动选人时优先保留一条。
  const pool = recommended().filter(id => id !== 'deepseek-cli' || !cloud['deepseek-flash']);
  const note = byId('seatNote');
  const menu = pool.map((id, i) => (i + 1) + '. ' + modelName(id)).join('，');
  const request = '请为下列问题选择 ' + seats.length + ' 位讨论者，优先不同厂商，' +
    '同厂商优先靠前编号。仅返回编号组成的 JSON 数组。可选列表为 ' + menu +
    '。待讨论问题是 ' + draft.question + '。用户补充为 ' + byId('note').value;
  setBusy(true);
  byId('confirm').inert = true;
  note.textContent = '千问正在本地选择参与者…';
  try {
    const response = await fetch('/api/chat', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({config:{base_url:'http://127.0.0.1:8080/v1', model},
        messages:[{role:'user', content:request}]})
    });
    const data = await response.json();
    const ids = JSON.parse(data.reply.match(/\[[0-9,"\s]+\]/)[0]).map(Number);
    if (ids.length !== seats.length || !ids.every(n => Number.isInteger(n) && pool[n - 1])) {
      throw new Error('选人结果无效');
    }
    seats = ids.map(n => pool[n - 1]);
    chooseSeats();
    note.textContent = '千问已选好，可手动调整。此次本地选人请求单独执行，不计入辩论用量。';
  } catch {
    note.textContent = '千问未返回有效名单，已保留原选择。可手动选择或用三家搭配。';
  } finally {
    byId('confirm').inert = false;
    setBusy(false);
  }
};
byId('localSeats').onclick = () => { seats.fill(model); chooseSeats(); };

async function loadModels() {
  try {
    const response = await fetch('/models', {cache:'no-store'});
    const data = await response.json();
    if (!data.models?.length) throw new Error(data.error || '没有已加载的模型。');
    available = data.models;
    cloud = data.cloud || {};
    model = available[0];
    seats = [model, model, model];
    byId('send').disabled = running;
    byId('connection').textContent = '本地已连接';
    byId('connection').className = 'online';
  } catch (error) {
    byId('connection').textContent = '本机未连接 · 刷新重试';
    byId('hint').textContent = error.message;
  }
}

// 四题一组。换题只读取本地示例，点发送才会请求模型。
const examples = [
  ['选购电脑', '我是一名大二计算机专业的学生，预算6000元，买游戏本还是轻薄本比较好？'],
  ['课程答辩', '答辩展示只有两分钟，现场演示更直观但可能超时，录屏更稳定。选现场演示还是播放录屏？'],
  ['时间安排', '周末有6小时空闲，下周有考试，项目两周后交付。优先复习、优先做项目，还是各分一半时间？'],
  ['模型选择', '本地模型能离线运行但响应慢，云端模型更快但按次收费。给社团做答疑助手，选本地模型还是云端模型？'],
  ['项目分工', '三个人还有一周完成课程设计，有一位同学不熟悉前端。按模块分工还是结对开发？'],
  ['通勤选择', '去实习地点，地铁单程45分钟且准时，公交单程30分钟但偶尔堵车半小时。选地铁还是公交？'],
  ['实验评估', '甲模型准确率92%，每次推理80毫秒。乙模型准确率89%，每次推理20毫秒。做实时识别演示，选甲模型还是乙模型？'],
  ['断网演示', '教室没有外网，期末演示选本地版还是云端版？'],
  ['学习路线', '我会基础 Python，想两个月内做出图像分类项目。先学数学、先跟着做项目，还是两者并行？'],
  ['经费取舍', '团队只剩500元经费，现有数据有部分错标，训练速度也慢。优先清洗数据还是租用算力？'],
  ['数据备份', '课程资料共80GB，宿舍上传速度慢，经常需要在机房访问。选移动硬盘还是云盘？'],
  ['版本发布', '明天要交付课程项目，基础功能已通过测试，新功能更吸引人但偶尔闪退。交稳定版还是新版？']
];

const sampleButton = byId('sample');
const exampleList = add(byId('welcome'), 'div', 'examples');
exampleList.setAttribute('aria-live', 'polite');
const exampleHeader = add(byId('welcome'), 'div', 'example-header');
exampleHeader.append('选一道试试，也可以自己出题', sampleButton);
exampleList.before(exampleHeader);
sampleButton.textContent = '换一批 ↻';

function showExamples() {
  const start = Number(sessionStorage.getItem('nextDebateExample')) || 0;
  exampleList.replaceChildren();
  for (const [title, question] of examples.slice(start, start + 4)) {
    const button = add(exampleList, 'button');
    add(button, 'b', '', title);
    add(button, 'span', '', question);
    button.onclick = () => {
      const input = byId('prompt');
      if (input.dataset.example !== input.value && input.value.trim() && !confirm('用这道示例替换正在编辑的问题吗？')) return;
      input.value = question;
      input.dataset.example = question;
      input.focus();
    };
  }
  sessionStorage.setItem('nextDebateExample', (start + 4) % examples.length);
}
sampleButton.onclick = showExamples;
if (!saved) showExamples();

function summarize(parent, title) {
  const summary = add(parent, 'summary');
  add(summary, 'span', '', title);
  summary.append(byId('process').querySelector('summary svg').cloneNode(true));
  return summary;
}
function showTopic(topic, modelId, mock = false, seats = null) {
  sessionSeats = seats || {A:modelId, B:modelId, C:modelId};
  byId('welcome').hidden = true;
  byId('discussion').hidden = false;
  sessionModel = mock ? '模拟回答' : modelName(modelId) || '模型未记录';
  invitationSummary = '';
  byId('runLabel').textContent = mock ? '第一版 · 模拟' : seats ? Object.keys(seats).map(speakerName).join(' / ') : sessionModel + ' · 三个独立会话';
  byId('question').textContent = topic.question;
  survey.open = false;
  byId('surveyTitle').textContent = '本轮偏好 · ' + (topic.focus.length ? '已选 ' + topic.focus.length + ' 项' : '未勾选');
  byId('confirm').hidden = true;
  byId('context').hidden = false;
  byId('process').hidden = false;
  const context = [topic.options.length ? '方案：' + topic.options.join(' / ') : '由各模型独立提案'];
  if (topic.updates) context.push('历轮补充：' + topic.updates);
  if (topic.constraints.length) context.push('硬条件：' + topic.constraints.join('、'));
  if (topic.focus.length) context.push('偏好：' + topic.focus.join('、'));
  if (topic.note) context.push('补充：' + topic.note);
  byId('context').textContent = context.join('\n');
  byId('steps').replaceChildren();
  byId('outcome').hidden = true;
  byId('outcome').replaceChildren();
  byId('process').open = true;
}

// 内部保留席位编号，界面按本场记录显示真实模型。
function drawIcon(box, id) {
  const brand = (id || '').toLowerCase();
  let file = '';
  if (brand.includes('qwen')) file = 'qwen-color';
  else if (brand.includes('deepseek')) file = 'deepseek-color';
  else if (brand.startsWith('codex')) file = 'codex-color';
  else if (brand.startsWith('gpt')) file = 'openai';
  if (!file) {
    box.textContent = '◈';
    return;
  }
  const image = add(box, 'img');
  image.alt = '';
  image.src = '/assets/' + file + '.svg';
}

function avatar(parent, id) {
  const box = add(parent, 'div', 'model-icon');
  box.setAttribute('aria-hidden', 'true');
  drawIcon(box, id);
  return box;
}

function speakerName(person) {
  const id = sessionSeats[person];
  const label = modelName(id) || sessionModel;
  const same = Object.keys(sessionSeats).filter(p => sessionSeats[p] === id);
  return same.length > 1 ? label + ' · ' + (same.indexOf(person) + 1) : label;
}

// 只转换发言里的明确代称，保留公式 C(5,2)、选项名和存档原文。
function displaySpeech(text) {
  return text.replace(/(公开材料中?|^|[；。])([ABCDEF](?:[、和与][ABCDEF])*)(?=\s*(?:的|三人|都把|漏掉|首条推理))/g,
    (_, prefix, ids) => prefix + ids.replace(/[ABCDEF]/g, p => speakerName(p)));
}

function message(parent, person) {
  const row = add(parent, 'div', 'message');
  avatar(row, sessionSeats[person]);
  const text = add(row, 'div', 'text');
  add(text, 'b', '', speakerName(person));
  add(text, 'span');
  add(text, 'p');
  return text;
}

// 邀请结果来自 Python。此时还没有发出第一条交流请求。
function showInvitations(decisions, reconstructed = false) {
  const invited = [];
  for (const [person, decision] of Object.entries(decisions)) {
    if (decision.invited) invited.push(person);
  }
  invitedPeople = invited;
  const phase = add(byId('steps'), 'details', 'phase selection');
  phase.id = 'invitations';
  phase.open = true;
  const summary = summarize(phase, '邀请理由');
  invitationSummary = '邀请 ' + invited.map(speakerName).join(' → ');
  add(summary, 'small', '', '邀请顺序　' + invited.map(speakerName).join(' → '));
  const panel = add(phase, 'div', 'selection-body');
  const staged = Object.values(decisions).some(item => item.strategy === 'staged');
  const technical = [];
  add(panel, 'div', 'rule', '优先邀请提出不同看法的参与者。未获邀的参与者仍可投票。');
  for (const [person, decision] of Object.entries(decisions)) {
    const row = add(panel, 'div', 'decision');
    const identity = add(row, 'b', 'identity');
    avatar(identity, sessionSeats[person]);
    add(identity, 'strong', '', speakerName(person));
    add(row, 'span', decision.invited ? 'yes' : 'no', decision.invited ? '已邀请' : '未邀请');
    const why = decision.why.replace(/(与|由) ([ABCDEF]) (?=比较|重复|代表)/g,
      (_, word, p) => word + ' ' + speakerName(p) + ' ');
    let reason = why;
    if (why.includes('TF-IDF') || why.includes('向量')) {
      technical.push(speakerName(person) + '　' + why);
      const other = decision.why.match(/^与 ([A-F]) 比较/);
      const name = other ? speakerName(other[1]) : '其他参与者';
      if (!decision.invited) reason = '理由与 ' + name + ' 相近，由对方代表发言。';
      else if (why.includes('不可用')) reason = '暂时无法确定理由是否重复，保留发言机会。';
      else reason = '关注点相同，但理由可能不同，邀请补充。';
    } else if (why.startsWith('首份有效初答')) {
      reason = '第一位给出有效回答，邀请发言。';
    } else if (why.startsWith('未满足三项')) {
      reason = '初答有差异，邀请补充。';
    }
    add(row, 'div', 'why', reason);
  }
  if (staged || technical.length) {
    const details = add(panel, 'details', 'tech-details');
    summarize(details, '技术详情');
    add(details, 'div', 'rule', '初票与关注因素相同时，先用 TF-IDF 比较理由，必要时再计算向量相似度。相似度不能验证对错。');
    for (const line of technical) add(details, 'div', 'metric', line);
  }
  if (reconstructed) add(panel, 'small', '', '根据本场保存的初答复算。');
  byId('progress').textContent = 'Python 已完成比较 · ' + invitationSummary;
}

// 每个参与者在每个阶段只有一行消息，流式初答会不断更新这一行。
function showStep(event) {
  const {stage, person, action} = event;
  let phase = byId(stage);
  if (!phase) {
    phase = add(byId('steps'), 'details', 'phase');
    phase.id = stage;
    phase.open = true;
    const summary = summarize(phase, titles[stage]);
    add(summary, 'small', '', stage === '交流' ? '已处理 0 / ' + invitedPeople.length + ' 份邀请' : '0 / ' + Object.keys(sessionSeats).length);
  }
  const id = stage + person;
  const text = byId(id) || message(phase, person);
  text.id = id;
  const label = text.querySelector('span');
  const body = text.querySelector('p');
  if (event.type === 'start') {
    const activity = {初答:'正在独立回答', 交流:'已获邀，正在回应', 复投:'正在独立复投'};
    byId('progress').textContent = speakerName(person) + ' ' + activity[stage];
    label.textContent = activity[stage];
    body.className = 'typing';
  } else if (event.type === 'text') {
    body.textContent = displaySpeech(event.point);
  } else {
    if (action) text.dataset.action = action;
    label.textContent = names[action] || event.factor || '已提交';
    body.className = event.point ? '' : 'quiet';
    body.textContent = displaySpeech(event.point || '') || hints[action] || '复票已提交';
    if (event.detail) body.textContent += '\n' + displaySpeech(event.detail);
    text.classList.add('done');
    const counter = phase.querySelector('small');
    if (stage === '交流') {
      // 跳过的人保留在时间线上，但不计入实际的交流请求。
      const count = invitedPeople.filter(id => byId(stage + id)?.classList.contains('done')).length;
      counter.textContent = '已处理 ' + count + ' / ' + invitedPeople.length + ' 份邀请';
    } else {
      counter.textContent = phase.querySelectorAll('.done').length + ' / ' + Object.keys(sessionSeats).length;
    }
  }
}

function showBallot(parent, name, count, options) {
  const group = add(parent, 'section', 'ballot');
  add(group, 'b', '', name + ' · ' + count.status);
  // 按用户输入的次序展示。读回历史 JSON 时，字典的键顺序可能改变。
  for (const option of options) {
    const votes = count.scores[option];
    const row = add(group, 'div', 'score');
    add(row, 'span', '', votes + ' 票');
    row.append(document.createTextNode(option));
    const bar = add(add(row, 'div', 'track'), 'div');
    bar.style.width = (count.valid ? 100 * votes / count.valid : 0) + '%';
  }
  add(group, 'small', '', '有效 ' + count.valid + '　弃权 ' + count.abstain + '　缺失 ' + count.missing);
}

// 只比较两轮都收到的票。弃权是本人选择，缺票则无法判断是否改票。
function showVoteChanges(parent, result) {
  const changed = [];
  const same = [];
  const missing = [];
  for (const person of Object.keys(result.initial)) {
    const first = result.initial[person];
    const last = result.final[person];
    if (!first.vote || !last.vote) missing.push(person);
    else if (first.vote !== last.vote) changed.push(person);
    else same.push(person);
  }

  const section = add(parent, 'section', 'vote-review');
  const title = add(section, 'h3', '', '投票变化');
  if (changed.length) add(title, 'span', 'change-tag', changed.map(speakerName).join('、') + ' 改票');
  else add(title, 'span', '', missing.length ? '未发现可确认的改票' : '无人改票');
  if (missing.length) {
    add(section, 'p', 'missing-vote', missing.map(speakerName).join('、') + ' 的选票不完整，无法比较两轮选择。');
  }

  // 直接展示本人写的依据，不推测是哪条发言促成改票。
  for (const person of [...changed, ...missing, ...same]) {
    const first = result.initial[person];
    const last = result.final[person];
    const text = message(section, person);
    const label = text.querySelector('span');
    const reason = text.querySelector('p');
    label.textContent = (first.vote || '初票缺失') + ' → ' + (last.vote || '复票缺失');
    if (changed.includes(person)) {
      text.classList.add('changed');
      label.className = 'change-tag';
      reason.textContent = '初答依据　' + displaySpeech(first.point || '未记录');
      add(text, 'p', '', '改票理由　' + displaySpeech(last.reason || '未说明'));
    } else if (!last.vote) {
      reason.textContent = '复投失败，' + (last.error || '未收到有效选票');
    } else {
      reason.textContent = displaySpeech(last.reason || '') || '未提供复投理由';
    }
  }
}

// 从复票列出支持各方案的人。投票一致也可能有不同理由。
function showDisagreement(parent, result, options) {
  const groups = [];
  const voters = Object.keys(result.final);
  for (const option of options) {
    const people = voters.filter(person => result.final[person].vote === option);
    if (people.length) groups.push(people.map(speakerName).join('、') + ' 支持「' + option + '」');
  }
  const lines = [];
  if (groups.length > 1) lines.push('仍有分歧。' + groups.join('，'));
  else if (!groups.length) lines.push('没有有效方案票，无法判断是否达成一致');
  else if (result.after.missing || result.after.abstain) lines.push(groups[0]);
  else lines.push('复投选择一致，' + groups[0]);

  const abstained = voters.filter(person => result.final[person].vote === '弃权');
  const absent = voters.filter(person => !result.final[person].vote);
  if (abstained.length) lines.push(abstained.map(speakerName).join('、') + ' 弃权');
  if (absent.length) lines.push(absent.map(speakerName).join('、') + ' 复票缺失，结果不完整');
  const summary = add(parent, 'div', 'vote-summary', lines.join('。') + '。');
  if (groups.length !== 1 || absent.length || abstained.length) summary.classList.add('unsettled');
}

function finish(report) {
  enableContinuation(report);
  if (report.topic.proposals?.length) byId('context').textContent += '\n各模型提案：' + report.topic.options.join(' / ');
  if (report.error) {
    byId('progress').textContent = '辩论中止';
    showError(report.error);
    return;
  }
  const result = report.result;
  for (const line of byId('steps').querySelectorAll('#复投 .done p')) {
    if (line.textContent === '复票已提交') line.textContent = '已计入下方结果。';
  }
  const outcome = byId('outcome');
  const title = report.mock ? '模拟过程' : '辩论完成 · ' + report.seconds + ' 秒';
  byId('progress').textContent = title + ' · Python ' + invitationSummary;
  add(outcome, 'h2', '', '投票结果');
  if (report.topic.search_status) add(outcome, 'p', '', '资料查询：' + report.topic.search_status + '。票数仅表示参与模型的选择。');
  showDisagreement(outcome, result, report.topic.options);
  const votes = add(outcome, 'div', 'votes');
  showBallot(votes, '初票', result.before, report.topic.options);
  showBallot(votes, '复票', result.after, report.topic.options);
  showVoteChanges(outcome, result);
  const total = Object.values(result.calls).reduce((sum, count) => sum + count, 0);
  const stats = report.mock ? '模拟请求 ' + total + ' 次，实际调用 0 次' :
    report.request_count + ' 次请求　·　输入 ' + report.input_tokens + ' / 输出 ' + report.output_tokens + ' Token';
  add(outcome, 'div', 'stats', stats);
  outcome.hidden = false;
}

function showError(text) {
  if (text === 'Failed to fetch') {
    byId('connection').textContent = '连接中断';
    byId('connection').className = '';
    text = '工作台连接中断，请重新启动工作台服务，刷新后重试。';
  }
  byId('error').hidden = false;
  byId('error').textContent = text;
}

// 按行处理服务器推送。一次读取可能包含多行，或只有半行。
async function readEvents(response) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  while (true) {
    const {value, done} = await reader.read();
    if (done) throw new Error('连接中断，可刷新历史记录查看是否已完成。');
    buffer += value;
    const lines = buffer.split('\n');
    buffer = lines.pop();
    for (const line of lines) {
      if (!line) continue;
      const event = JSON.parse(line);
      if (event.type === 'error') throw new Error(event.message);
      if (event.type === 'finish') {
        finish(event.report);
        remember(event.id, event.report.topic.question);
        if (following) byId('outcome').scrollIntoView({block:'start'});
        return;
      }
      if (event.type === 'research') showResearch(event.status, event.sources);
      else if (event.type === 'invitations') showInvitations(event.decisions);
      else showStep(event);
      if (following) scrollToEnd();
    }
  }
}

function remember(id, title) {
  if (workbench) {
    records = {[id]:title, ...records};
    window.history.replaceState(null, '', '/?embedded=1&id=' + id);
    sendHistory(id);
    return;
  }
  const url = '/?id=' + id;
  window.history.replaceState(null, '', url);
  document.querySelectorAll('aside .selected').forEach(link => link.classList.remove('selected'));
  const link = add(byId('history'), 'a', 'selected');
  link.href = url;
  link.title = title;
  add(link, 'span', '', title);
  add(link, 'time', '', id.slice(14,16) + ':' + id.slice(16,18));
  byId('history').prepend(link);
  byId('history').scrollTop = 0;
}

function scrollToEnd() {
  byId('scroll').scrollTop = byId('scroll').scrollHeight;
}
byId('scroll').onscroll = () => {
  const area = byId('scroll');
  following = area.scrollHeight - area.scrollTop - area.clientHeight < 55;
};
function items(id, separator) {
  return byId(id).value.split(separator).map(x => x.trim()).filter(Boolean);
}
function setBusy(value) {
  running = value;
  for (const button of byId('welcome').querySelectorAll('button')) button.disabled = value;
  document.body.classList.toggle('running', value);
  for (const field of byId('composer').elements) field.disabled = value;
  byId('send').disabled = value || !model;
}
// 第一次提交只生成问卷。改方案、补充说明、校验失败都不必重新请求模型。
let draft = null;
let currentRound = null;
let approvedCloud = false;

function enableContinuation(report) {
  if (report.mock || !report.topic.workbench) return;
  currentRound = report;
  byId('prompt').required = false;
  byId('prompt').placeholder = '继续本题，可输入新的要求';
  byId('hint').textContent = '直接发送可继续讨论';
  byId('newQuestion').hidden = false;
  byId('newQuestion').href = workbench ? '/?embedded=1&id=new' : '/?id=new';
  byId('send').title = '继续讨论';
  byId('send').setAttribute('aria-label', '继续讨论');
}

function showResearch(status, sources) {
  const box = add(byId('steps'), 'div', 'research');
  add(box, 'strong', '', status);
  for (const source of sources || []) {
    if (!/^https?:\/\//i.test(source.url)) continue;
    const line = add(box, 'p');
    if (source.candidate) add(line, 'b', '', source.candidate + ' · ');
    const link = add(line, 'a', '', source.title);
    if (source.snippet) add(line, 'span', '', '　' + source.snippet);
    link.href = source.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
  }
}
const survey = byId('survey');
const footer = document.querySelector('footer');

// 填写时问卷占用底部输入区，提交后移回题目下方供折叠回看。
function dockSurvey(editing) {
  footer.classList.toggle('choosing', editing);
  const target = editing ? byId('composer') : byId('process');
  target.before(survey);
}

function showSurvey() {
  chooseSeats();
  byId('welcome').hidden = true;
  byId('discussion').hidden = false;
  byId('question').textContent = draft.question;
  byId('runLabel').textContent = '问卷由 ' + modelName(draft.model) + ' 在本地生成';
  byId('surveyTitle').textContent = '本轮偏好';
  byId('process').hidden = true;
  byId('outcome').hidden = true;
  byId('context').hidden = true;
  byId('confirm').hidden = false;
  survey.open = true;
  dockSurvey(true);
  survey.scrollTop = 0;
  byId('scroll').scrollTop = 0;
}

byId('cancel').onclick = () => {
  byId('discussion').hidden = true;
  byId('welcome').hidden = false;
  dockSurvey(false);
  if (!exampleList.childElementCount) showExamples();
  byId('prompt').focus();
};
byId('composer').onsubmit = async event => {
  event.preventDefault();
  if (running || !model) return;
  const question = byId('prompt').value.trim();
  if (currentRound) {
    const round = currentRound;
    const {question: original, constraints, focus, note, search_query} = round.topic;
    const updates = [round.topic.updates, question].filter(Boolean).join('\n');
    const previous = [...Object.values(round.result?.initial || {}), ...Object.values(round.result?.final || {})]
      .map(row => [row.vote, row.reason || row.point].filter(Boolean).join('：')).join('\n').slice(0, 3000);
    const participants = round.participants;
    const usesCloud = Object.values(participants).some(id => Object.hasOwn(cloud, id) || id.startsWith('codex:') || id.startsWith('deepseek'));
    if (usesCloud && !approvedCloud && !confirm('继续使用本题所选的云端模型？')) return;
    approvedCloud = usesCloud;
    const options = round.topic.independent && question ? [] : round.topic.options;
    await runRound({question:original, constraints, focus, note, search_query, updates, previous,
      workbench:true, new_update:Boolean(question), independent:round.topic.independent, options, model:round.model}, participants, approvedCloud);
    return;
  }
  if (!question) return showError('请先输入问题。');
  byId('error').hidden = true;

  if (draft && draft.question === question && draft.model === model) return showSurvey();
  setBusy(true);
  byId('hint').textContent = '正在生成偏好问卷…';
  try {
    const response = await fetch('/prepare', {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({question, model})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    draft = {question, model, survey_id:data.survey_id};
    byId('options').value = data.options.slice(0, 4).join('，');
    byId('optionTip').textContent = '没有已有候选时，直接开始即可。';
    byId('searchQuery').value = data.search_query || '';
    byId('constraints').value = data.constraints.join('；');
    byId('note').value = '';
    byId('warning').textContent = data.warning || '';
    byId('choices').replaceChildren();
    for (const factor of data.focus) {
      const label = add(byId('choices'), 'label');
      const box = add(label, 'input');
      box.type = 'checkbox';
      box.value = factor;
      label.append(document.createTextNode(factor));
    }
    showSurvey();
  } catch (error) {
    showError(error.message);
  } finally {
    setBusy(false);
    byId('hint').textContent = currentRound ? '直接发送可继续讨论' : '发送后确认偏好';
  }
};

// 第二次提交固定本场材料。跳过只清空勾选项，保留硬条件和手写补充。
byId('confirm').onsubmit = async event => {
  event.preventDefault();
  if (running || !draft) return;
  const options = items('options', /[,，]/);
  if (options.length > 6 || new Set(options).size !== options.length || options.includes('弃权')) {
    byId('warning').textContent = '请填写最多六个不同候选，弃权由系统提供。';
    return;
  }
  const focus = [];
  if (event.submitter !== byId('skip')) {
    for (const box of document.querySelectorAll('#choices input:checked')) focus.push(box.value);
  }
  const participants = {};
  seats.forEach((id, i) => { participants[letters[i]] = id; });
  const allow_cloud = byId('allowCloud').checked;
  if (!byId('cloudNotice').hidden && !allow_cloud) {
    byId('warning').textContent = '请确认允许本轮使用云端模型，或切回本地模型。';
    return;
  }
  const topic = {...draft, workbench:true, search_query:byId('searchQuery').value.trim(), options, focus, constraints:items('constraints', /[;；]/), note:byId('note').value.trim()};
  dockSurvey(false);
  approvedCloud = allow_cloud;
  await runRound(topic, participants, allow_cloud);
};

async function runRound(topic, participants, allow_cloud) {
  const input = byId('prompt').value;
  setBusy(true);
  byId('prompt').value = '';
  byId('hint').textContent = '辩论进行中…';
  following = true;
  showTopic(topic, topic.model, false, participants);
  byId('progress').textContent = '正在连接模型';
  try {
    const response = await fetch('/stream', {method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({...topic, participants, allow_cloud})});
    if (!response.ok) throw new Error((await response.json()).error);
    await readEvents(response);
  } catch (error) {
    byId('prompt').value = input;
    if (!currentRound && draft) showSurvey();
    byId('progress').textContent = '辩论未完成';
    showError(error.message);
  } finally {
    setBusy(false);
    byId('hint').textContent = currentRound ? '直接发送可继续讨论' : '发送后确认偏好';
  }
};
byId('prompt').onkeydown = event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    byId('composer').requestSubmit();
  }
};

// 旧记录立即显示，绝不再次调用模型。
if (saved) {
  showTopic(saved.topic, saved.model, saved.mock, saved.participants);
  if (saved.result) {
    const rows = [saved.result.initial, saved.result.actions, saved.result.final];
    phases.forEach((stage, i) => {
      for (const [person, row] of Object.entries(rows[i])) showStep({...row, stage, person});
      byId(stage).open = false;
      if (stage === '初答') showInvitations(saved.result.invitations, saved.result.reconstructed);
    });
  }
  if (saved.topic.search_status) showResearch(saved.topic.search_status, saved.topic.sources);
  finish(saved);
  if (saved.result) byId('process').open = false;
} else {
  byId('welcome').hidden = false;
}
loadModels();
