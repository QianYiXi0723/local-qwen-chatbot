@echo off
chcp 65001 >nul
REM 一行启动：先起推理程序(llama-server)，另开窗口起 Flask 机器人。
REM 推理程序监听 127.0.0.1:8080，只在本机可访问。

set MODEL=E:\Apps\Qwen3\Qwen3-8B-Q4_K_M.gguf
set SERVER=E:\Apps\Qwen3\llama-server.exe

echo [1/2] 启动推理程序 llama-server (GPU 全卸载 -ngl 99) ...
start "llama-server" /D "E:\Apps\Qwen3" cmd /c "%SERVER% -m "%MODEL%" --host 127.0.0.1 --port 8080 -ngl 99 -c 4096 --jinja & pause"

echo [2/2] 启动 Flask 聊天机器人 ...
echo 浏览器打开 http://127.0.0.1:5000
cd /d E:\Work\DSH\chatbot
set CHATBOT_BASE_URL=http://127.0.0.1:8080/v1
set CHATBOT_MODEL=qwen3-8b
set CHATBOT_DISABLE_THINKING=1
python app.py
