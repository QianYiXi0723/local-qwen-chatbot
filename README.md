# local-qwen-chatbot

基于**本地开源大模型**的聊天机器人 / 智能体（Agent），Python 期末课程设计（题目4：开源大模型 API 聊天机器人/智能体服务）。

全程本地运行：浏览器 → Flask 后端 → llama.cpp 推理服务 → Qwen3-8B 模型。**无需联网、无需 API Key、不花钱**。

## 功能与创新点

1. **多角色人设切换**：默认 / 老师 / 朋友，一键改变回复风格。
2. **智能体工具调用（常驻）**：模型自主判断何时调用工具，拿到真实结果再回答。内置 9 个只读安全工具：
   - `get_current_time` 当前时间
   - `calculate` 算术计算（白名单 + 禁 `**` 防注入）
   - `count_chars` 字数统计
   - `convert_temperature` 温度换算 C/F/K
   - `convert_length` 长度换算 mm/cm/m/km/inch/ft
   - `convert_weight` 重量换算 mg/g/kg/t/oz/lb
   - `convert_duration` 时长换算 s/min/h/day
   - `random_choice` 真随机决策
   - `random_password` 随机密码
3. **回复一键改写**：每条回答可「更简洁 / 更详细 / 举例子」。
4. **多会话管理**：左侧会话栏，新建 / 切换 / 右键重命名 / 删除，localStorage 持久化。
5. **聊天界面**：消息气泡（用户右、机器人左）、时间戳、复制按钮、Markdown 渲染、暗黑模式、快捷回复。

> 对比示例：问「大数乘法」，普通语言模型会算错，本项目调用计算器工具返回精确结果；问「现在几点」，模型本身没有时钟，工具返回真实系统时间。这正是智能体的价值——**做不到的活交给工具，而不是瞎猜**。

## 架构

```
浏览器 (index.html)
    │  POST /api/chat
    ▼
Flask 后端 (app.py, 127.0.0.1:5000)
    │  OpenAI 兼容 /v1/chat/completions
    ▼
llama-server (llama.cpp, 127.0.0.1:8080, 需 --jinja)
    │  GPU 推理
    ▼
Qwen3-8B-Q4_K_M.gguf
```

- `app.py`：Flask 路由、人设注入、`/no_think` 思考模式关闭、普通/智能体分流。
- `agent.py`：工具定义、工具执行、工具调用循环（最多 5 轮防死循环）。
- `index.html`：单页聊天界面（本地 `marked.min.js` 渲染 Markdown，无 CDN 依赖）。
- `test_*.py`：42 个 TDD 单元测试，`python -m unittest discover` 运行。

## 运行方法

### 1. 准备模型（需约 5GB 磁盘）

下载 [Qwen/Qwen3-8B-GGUF](https://huggingface.co/Qwen/Qwen3-8B-GGUF) 的 `Qwen3-8B-Q4_K_M.gguf`（约 4.68GB），放到 `E:\Apps\Qwen3\`。

### 2. 准备推理程序

从 [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases) 下载 Windows CUDA 版，将主程序包与 `cudart` 运行库解压到**同一目录**（如 `E:\Apps\Qwen3\`）。NVIDIA RTX 50 系显卡用 CUDA 13.5 版。

### 3. 启动

修改 `run_local.bat` 中的 `MODEL` / `SERVER` 路径为你的实际路径，然后双击运行。它会：
1. 启动 llama-server（`--jinja -ngl 99`，全层卸载 GPU）
2. 启动 Flask（关闭思考模式）

浏览器打开 **http://127.0.0.1:5000** 即可聊天。

### 切换模型 API（本地 / 云端）

点标题栏的 **⚙ 模型 API** 展开配置面板：
- 三个预设按钮一键切换：**本地 llama.cpp** / **硅基流动** / **DeepSeek**
- 也可手动填写「接口地址 / 模型名 / API Key」
- 配置保存在本机浏览器 localStorage；**API Key 只随本次请求发给后端，不写进代码、不上传**

架构说明：本地 llama.cpp 和云端 API 都遵循 OpenAI 兼容 `/v1/chat/completions` 协议，同一套代码只需改 `base_url` + `model`（云端再多填个 `api_key`），无需重启服务。**本地 API 无需 Key**；云端 Key 自己申请。注意云端模型未必支持本项目的 `/no_think` 与工具调用，遇到不兼容以纯聊天模式使用。

### 4. 运行测试

```bash
python -m unittest discover
```

## 硬件要求

拿 RTX 5060 Laptop（8GB 显存）实测：Qwen3-8B Q4_K_M 全卸载 GPU，占用约 7GB，推理约 40-50 token/s。显存更小可选 Qwen3-4B（约 2.5GB）。上下文 4096 token（约 1 万汉字），超长对话会自动截断旧内容。

## License

课程设计作业，代码可自由参考学习。模型与 llama.cpp 各遵循其原许可证。
