// 辩论记录保存在本机服务中，普通对话保存在浏览器里。两者共用左侧列表。
const debateOrigin = ['5002', '5003'].includes(location.port) ? location.origin : 'http://127.0.0.1:5001';
let debateHistory = null;
let selectedDebate = 'new';

function openDebate(id) {
  const frame = document.getElementById('debateFrame');
  frame.contentWindow.postMessage({type:'openDebate', id}, debateOrigin);
}

function deleteDebate(id) {
  const frame = document.getElementById('debateFrame');
  frame.contentWindow.postMessage({type:'deleteDebate', id}, debateOrigin);
}

function renderDebateHistory() {
  const records = [];
  for (const [id, question] of Object.entries(debateHistory || {})) {
    // 例如 qwen-20261216-153109-798767，取出保存日期和时间。
    const date = id.slice(5, 9) + '-' + id.slice(9, 11) + '-' + id.slice(11, 13);
    const time = id.slice(14, 16) + ':' + id.slice(16, 18) + ':' + id.slice(18, 20);
    const updatedAt = Date.parse(date + 'T' + time);
    records.push({kind: 'debate', id, title: question || '未填写问题', updatedAt});
  }
  records.sort((a, b) => b.id.localeCompare(a.id));
  renderHistoryList(records, debateHistory ? '还没有辩论记录' : '正在读取辩论记录…');
}

// 只接受当前辩论页发来的标题和编号，不把选票和原始请求复制到聊天记录里。
window.addEventListener('message', event => {
  const frame = document.getElementById('debateFrame');
  if (event.origin !== debateOrigin || event.source !== frame?.contentWindow) return;
  if (event.data?.type === 'debateNotice') {
    FeatureBridge.toast(event.data.message);
    return;
  }
  if (event.data?.type === 'debateBusy') {
    FeatureBridge.toast('本轮还在运行，完成后即可切换记录。');
    return;
  }
  if (event.data?.type !== 'debateHistory') return;
  debateHistory = event.data.records;
  selectedDebate = event.data.selected;
  if (FeatureBridge.currentId() !== 'debate') return;
  renderDebateHistory();
  showCurrentDebate();
});

function showCurrentDebate() {
  const list = document.getElementById('sessionList');
  if (selectedDebate === 'new') list.scrollTop = 0;
  else list.querySelector('.active')?.scrollIntoView({block:'nearest'});
}

// 使用组员提供的功能切换接口。保留页面，切回聊天再回来也不会重复生成问卷。
FeatureBridge.register({
  id: 'debate',
  name: '圆桌辩论',
  description: '选择偏好，查看讨论和投票',
  mount(root, ctx) {
    let frame = document.getElementById('debateFrame');
    if (!frame) {
      frame = document.createElement('iframe');
      frame.id = 'debateFrame';
      frame.title = '圆桌辩论';
      frame.src = debateOrigin + '/?embedded=1&id=new';
      frame.style.cssText = 'flex:1; width:100%; min-height:0; border:0';
      root.parentElement.append(frame);
    }
    root.style.display = 'none';
    if (window.innerWidth <= 640 && !document.getElementById('app').classList.contains('side-hidden')) {
      document.getElementById('sideToggle').click();
    }
    frame.hidden = false;
    ctx.onCleanup(() => { frame.hidden = true; });
  }
});

// 第三版启动器直接打开辩论，普通工作台地址仍默认打开对话。
window.addEventListener('load', () => {
  if (location.hash === '#debate') FeatureBridge.activate('debate');
});

// 看板使用独立窗口层，返回时保留问卷和正在进行的讨论。
window.addEventListener('DOMContentLoaded', () => {
  const panel = document.getElementById('experimentPanel');
  const frame = document.getElementById('reportFrame');
  document.getElementById('experimentBtn').onclick = async () => {
    if (!frame.src) {
      let url = debateOrigin + '/experiments';
      if (location.port === '5002' && !(await fetch(url, {method:'HEAD'})).ok) {
        url = 'http://127.0.0.1:5003/experiments';
      }
      frame.src = url;
    }
    document.getElementById('openReport').href = frame.src;
    panel.showModal();
  };
  document.getElementById('backToDesk').onclick = () => panel.close();
});
