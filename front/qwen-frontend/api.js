// 跟后端打交道的都在这个文件里，换接口只改这里就行。

// 直接双击打开（file://）或者地址带 ?mock 时走模拟数据，不真发请求
const mockMode = location.protocol === 'file:' || new URLSearchParams(location.search).has('mock');

// 让不同模型的模拟延迟错开一点，方便演示“两个对话同时跑”
function mockDelay(payload) {
  const key = (payload.config && (payload.config.model || payload.config.base_url)) || '';
  let hash = 0;
  for (let i = 0; i < key.length; i++) hash = (hash * 31 + key.charCodeAt(i)) % 9973;
  return 700 + (hash % 1200);
}

// 可被中止的等待，用来模拟网络耗时；signal 一断就立刻 reject
function mockWait(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal && signal.aborted) {
      return reject(new DOMException('请求已停止', 'AbortError'));
    }
    const timer = setTimeout(resolve, ms);
    if (signal) {
      signal.addEventListener('abort', () => {
        clearTimeout(timer);
        reject(new DOMException('请求已停止', 'AbortError'));
      }, { once: true });
    }
  });
}

function mockReply(payload) {
  const msgs = payload.messages || [];
  const last = msgs[msgs.length - 1] || { content: '' };
  const input = String(last.content || '').trim();
  // 留个入口方便试错误提示
  if (input === '/error') throw new Error('模拟请求失败，请重试。');

  const modelName = (payload.config && payload.config.model) || '未知模型';

  // agent 为 false 的是改写请求，不用带上下文
  if (payload.agent === false) {
    return {
      reply: '这是**改写**后的模拟结果（`' + modelName + '`）。\n\n> 真实后端会按指令把原回答重新组织一遍，模拟模式只给个样子。'
    };
  }

  const rounds = msgs.filter(m => m.role === 'user').length;
  const personaName = { default: '默认助手', teacher: '老师', friend: '朋友' }[payload.persona] || '默认助手';
  const short = input.length > 60 ? input.slice(0, 60) + '…' : input;
  return {
    reply: [
      '**' + personaName + ' · 模拟回复**',
      '',
      '这是第 ' + rounds + ' 条提问，当前模型：`' + modelName + '`。',
      '',
      '你刚才说的是：「' + short + '」',
      '',
      '- 这个对话用哪个模型，由上面那排模型标签决定',
      '- 切到别的对话继续发消息，两边各跑各的，不用等对方',
      '- 输入 `/error` 可以看看报错长什么样',
      '',
      '```python',
      'def hello(name):',
      '    return f"Hello, {name}!"',
      '```'
    ].join('\n')
  };
}

// 统一入口：payload 是后端约定的那几个字段，signal 用来随时掐断请求
async function chatApi(payload, signal) {
  if (mockMode) {
    await mockWait(mockDelay(payload), signal);
    return mockReply(payload);
  }

  let response;
  try {
    response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal: signal
    });
  } catch (err) {
    if (err && err.name === 'AbortError') throw err;
    throw new Error('连不上前端服务，确认 python dev.py 还开着');
  }

  let data;
  try {
    data = await response.json();
  } catch (e) {
    // 后端挂掉时 dev.py 会返回 502，正常是 JSON，这里防一下非 JSON 的情况
    throw new Error('后端返回的不是 JSON（HTTP ' + response.status + '）');
  }
  if (!response.ok) throw new Error(data.error || ('请求失败（HTTP ' + response.status + '）'));
  return data;
}
