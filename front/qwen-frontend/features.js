// 功能切换的中间层。
// 页面外壳（侧栏、对话标签、输入框）都在 app.js 里，这里专门管两件事：
//   1. 记账：现在有哪些“功能”，当前停在哪个功能上；
//   2. 切换：切走的时候把旧功能收拾干净，切进来的时候把新功能挂到主区舞台上。
// 以后要加新功能，新建一个 js 文件，在里面调用 FeatureBridge.register({...}) 注册就行，
// 不用改 app.js。字段说明、示例和注意事项都写在《功能切换接口说明.docx》里了。
(function (global) {
  'use strict';

  // 对话是主界面，不走舞台挂载，所以单独标记成内置功能
  const BUILTIN_ID = 'chat';
  const registry = [];      // 注册过的功能，按 order 从小到大排
  const listeners = {};     // 事件名 -> 回调数组
  let activeId = BUILTIN_ID;
  let stage = null;         // 主区里留给其它功能的舞台节点，由 app.js 启动时交进来
  let host = null;          // app.js 给过来的小能力，目前只有 toast
  let mounted = null;       // 当前挂在舞台上的功能：{ id, feature, container, ctx, cleanups }

  // ---------- 事件 ----------
  function emit(event, payload) {
    const arr = listeners[event];
    if (!arr || !arr.length) return;
    arr.slice().forEach(function (fn) {
      try {
        fn(payload);
      } catch (err) {
        console.error('[features] 事件回调出错：' + event, err);
      }
    });
  }

  // 订阅事件，返回一个取消订阅的函数，顺手拿返回值就能解绑
  function on(event, fn) {
    if (typeof fn !== 'function') return function () {};
    if (!listeners[event]) listeners[event] = [];
    listeners[event].push(fn);
    return function () { off(event, fn); };
  }

  function off(event, fn) {
    const arr = listeners[event];
    if (!arr) return;
    const i = arr.indexOf(fn);
    if (i >= 0) arr.splice(i, 1);
  }

  // ---------- 注册表 ----------
  function find(id) {
    for (let i = 0; i < registry.length; i++) {
      if (registry[i].id === id) return registry[i];
    }
    return null;
  }

  // 对外只给一份只读信息，别让外面直接改到注册表里的对象
  function info(f) {
    if (!f) return null;
    return {
      id: f.id,
      name: f.name,
      description: f.description,
      icon: f.icon,
      order: f.order,
      builtin: f.builtin
    };
  }

  function sortRegistry() {
    // 现代浏览器的 sort 是稳定排序，order 一样的按注册先后排
    registry.sort(function (a, b) { return a.order - b.order; });
  }

  function register(def) {
    if (!def || typeof def !== 'object') {
      throw new Error('[features] register 需要一个配置对象');
    }
    const id = String(def.id == null ? '' : def.id).trim();
    if (!/^[A-Za-z][\w-]*$/.test(id)) {
      throw new Error('[features] 功能 id 只能用字母、数字、下划线和中划线，并且以字母开头：' + id);
    }
    if (find(id)) {
      throw new Error('[features] 功能 id 重复了：' + id);
    }
    if (!def.name || typeof def.name !== 'string') {
      throw new Error('[features] 功能缺少 name：' + id);
    }
    if (typeof def.mount !== 'function') {
      throw new Error('[features] 功能缺少 mount 函数：' + id);
    }
    // builtin 只留给内置的对话用，外部传了也不认
    const item = {
      id: id,
      name: def.name.trim(),
      description: typeof def.description === 'string' ? def.description.trim() : '',
      icon: typeof def.icon === 'string' ? def.icon : '',
      order: isFinite(Number(def.order)) ? Number(def.order) : 100,
      builtin: false,
      mount: def.mount,
      unmount: typeof def.unmount === 'function' ? def.unmount : null
    };
    registry.push(item);
    sortRegistry();
    // 菜单要是正开着，让外壳重画一下
    emit('registry', list());
    return item.id;
  }

  function unregister(id) {
    const f = find(id);
    if (!f) return false;
    if (f.builtin) {
      console.warn('[features] 内置功能不能注销：' + id);
      return false;
    }
    // 正停在这个功能上就先切回对话，再把它从表里去掉
    if (activeId === id) activate(BUILTIN_ID);
    const i = registry.indexOf(f);
    if (i >= 0) registry.splice(i, 1);
    emit('registry', list());
    return true;
  }

  function list() {
    return registry.map(info);
  }

  function get(id) {
    return info(find(id));
  }

  // ---------- 挂载 / 卸载 ----------
  // 给功能用的 ctx，每次挂载都是新的
  function buildCtx(f, container) {
    return {
      feature: { id: f.id, name: f.name },
      container: container,
      bridge: Bridge,
      host: host || {},
      // 这个功能现在是不是还显示着；异步回来发现是 false 就别再往页面上写了
      isActive: function () {
        return activeId === f.id && !!mounted && mounted.feature === f;
      },
      // 登记一个切走时要执行的清理函数（清定时器、abort 请求、解绑事件都放这儿）
      onCleanup: function (fn) {
        if (typeof fn === 'function' && mounted && mounted.feature === f) {
          mounted.cleanups.push(fn);
        }
      }
    };
  }

  function mountFeature(f) {
    if (!stage) {
      console.warn('[features] 舞台节点还没接上，功能挂不上去：' + f.id);
      return;
    }
    const root = document.createElement('div');
    root.className = 'feature-root';
    root.dataset.feature = f.id;
    const ctx = buildCtx(f, root);
    mounted = { id: f.id, feature: f, container: root, ctx: ctx, cleanups: [] };
    stage.appendChild(root);

    try {
      const ret = f.mount(root, ctx);
      // 万一 mount 写成了 async，抛错也要接住，不然页面上什么都不显示
      if (ret && typeof ret.then === 'function') {
        ret.then(null, function (err) { showMountError(root, f, err); });
      }
    } catch (err) {
      showMountError(root, f, err);
    }
  }

  function showMountError(root, f, err) {
    console.error('[features] 功能启动失败：' + f.id, err);
    root.innerHTML = '';
    const box = document.createElement('div');
    box.className = 'feature-error';
    const title = document.createElement('strong');
    title.textContent = '「' + f.name + '」没能启动';
    const msg = document.createElement('span');
    msg.textContent = (err && err.message) ? err.message : String(err);
    box.appendChild(title);
    box.appendChild(msg);
    root.appendChild(box);
    if (host && typeof host.toast === 'function') {
      host.toast('功能启动失败：' + f.name);
    }
  }

  // 把当前挂着的功能收起来：先跑清理函数，再调它自己的 unmount，最后把舞台清空
  function teardown() {
    if (!mounted) return;
    const cur = mounted;
    mounted = null;   // 先置空，这样清理过程中 isActive() 已经是 false 了
    cur.cleanups.slice().reverse().forEach(function (fn) {
      try {
        fn();
      } catch (err) {
        console.error('[features] 清理函数出错：' + cur.id, err);
      }
    });
    if (cur.feature.unmount) {
      try {
        cur.feature.unmount(cur.container, cur.ctx);
      } catch (err) {
        console.error('[features] unmount 出错：' + cur.id, err);
      }
    }
    if (cur.container && cur.container.parentNode) {
      cur.container.parentNode.removeChild(cur.container);
    }
  }

  // ---------- 切换 ----------
  function activate(id) {
    const next = find(id);
    if (!next) {
      console.warn('[features] 没有这个功能：' + id);
      return false;
    }
    // 已经在了就别折腾，免得把功能里的状态清掉
    if (activeId === id && (next.builtin || (mounted && mounted.id === id))) return true;

    const prevId = activeId;
    teardown();
    activeId = id;
    if (stage) stage.hidden = !!next.builtin;
    if (!next.builtin) mountFeature(next);

    emit('change', { id: id, prevId: prevId, feature: info(next) });
    return true;
  }

  function currentId() {
    return activeId;
  }

  function current() {
    return info(find(activeId));
  }

  // ---------- 外壳（app.js）用的入口 ----------
  // 启动时调一次：把舞台节点和宿主能力交过来，顺手把默认功能的通知补发一次
  function connect(options) {
    options = options || {};
    stage = options.stageEl || null;
    host = options.host || {};
    const cur = find(activeId);
    if (stage) {
      stage.hidden = !cur || !!cur.builtin;
      if (cur && !cur.builtin) mountFeature(cur);
    }
    emit('change', { id: activeId, prevId: null, feature: info(cur) });
  }

  // 给功能（或者外壳）弹提示用，实际调的还是 app.js 里的 toast
  function toast(msg, onClick) {
    if (host && typeof host.toast === 'function') host.toast(msg, onClick);
    else console.log('[toast] ' + msg);
  }

  const Bridge = {
    version: '1.0.0',
    register: register,
    unregister: unregister,
    list: list,
    get: get,
    activate: activate,
    current: current,
    currentId: currentId,
    on: on,
    off: off,
    emit: emit,
    toast: toast,
    // 下面这个是给 app.js 启动时调的，功能文件里不用碰
    connect: connect
  };

  // 对话功能：内置，不往舞台里挂东西，选中它就是把主区切回聊天
  registry.push({
    id: BUILTIN_ID,
    name: '对话',
    description: '多模型聊天，就是现在的主界面',
    icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20 13.5a2.5 2.5 0 0 1-2.5 2.5H11l-4 3v-3h-.5A2.5 2.5 0 0 1 4 13.5v-7A2.5 2.5 0 0 1 6.5 4h11A2.5 2.5 0 0 1 20 6.5z"/><circle cx="8.8" cy="10" r="1" fill="currentColor" stroke="none"/><circle cx="12" cy="10" r="1" fill="currentColor" stroke="none"/><circle cx="15.2" cy="10" r="1" fill="currentColor" stroke="none"/></svg>',
    order: -1,
    builtin: true,
    mount: function () {},
    unmount: null
  });

  global.FeatureBridge = Bridge;
})(window);
