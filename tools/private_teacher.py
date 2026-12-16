"""Local desktop entrypoint. Run pythonw -m tools.private_teacher."""
import os
import socket
import threading
from queue import Empty, Queue
import tkinter as tk
from tkinter import ttk

import uvicorn
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import deepseek


def main():
    os.environ["LLM_API_KEY"] = ""
    os.environ["HF_HUB_OFFLINE"] = "1"
    from app import llm
    from app.main import app
    llm.API_KEY = ""
    app.state.assistant = "personal"
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    root = tk.Tk()
    root.title("电子伴学 · DeepSeek 官方接入")
    root.resizable(False, False)
    root.attributes("-topmost", True)
    panel = ttk.Frame(root, padding=24)
    panel.pack()
    ttk.Label(panel, text="连接个人版「问老师」", font=("Microsoft YaHei UI", 15, "bold")).pack(anchor="w")
    def label(text):
        ttk.Label(panel, text=text, wraplength=455, justify="left", font=("Microsoft YaHei UI", 10)).pack(anchor="w", pady=6)
    label("仅连接 api.deepseek.com  ·  deepseek-flash\n密钥仅在此进程中使用。关闭窗口即断开，访客无法使用。个人版会保存对话和学习偏好。日常交流也会发送给 DeepSeek 并可能计费。")
    label("DeepSeek API Key")
    entry = ttk.Entry(panel, show="●", width=48, font=("Segoe UI", 12), exportselection=False)
    entry.pack(fill="x")
    for event in ("<<Copy>>", "<<Cut>>"):
        entry.bind(event, lambda event: "break")
    label("点击后仅发送一次示例问题，可能产生少量费用。此后由你在个人版主动提问，按用量计费。请勿将密钥发到聊天框。")
    status = tk.StringVar(value="等待输入")
    ttk.Label(panel, textvariable=status, foreground="#166446", wraplength=455).pack(anchor="w", pady=8)
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", 8016))
    except OSError:
        from tkinter import messagebox
        messagebox.showinfo("电子伴学", "端口 8016 已占用，请检查是否已打开个人版。")
        root.destroy()
        return
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, log_level="error", proxy_headers=False))
    threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True).start()
    queue = Queue()

    def connect(key):
        reply, result = deepseek.probe(key)
        if reply:
            llm.private_teacher = lambda messages: deepseek.complete(key, messages)[0]
        queue.put((bool(reply), result))

    def poll():
        try:
            success, result = queue.get_nowait()
        except Empty:
            root.after(200, poll)
            return
        if success:
            status.set("一次验证成功。保持此窗口运行，课程索引就绪后即可提问。")
            entry.destroy()
            root.attributes("-topmost", False)
            import webbrowser
            action.configure(text="打开个人版", state="normal",
                             command=lambda: webbrowser.open("http://127.0.0.1:8016/#/chat"))
            root.iconify()
        else:
            status.set(result + "。未启用，未自动重试。请检查密钥、网络和余额。")
            action.configure(state="normal")
            entry.configure(state="normal")
            entry.focus_set()

    def accept():
        key = entry.get().strip()
        entry.delete(0, "end")
        if not key.startswith("sk-") or not key.isascii() or not key.isprintable() or " " in key or len(key) < 16:
            status.set("格式不符，请输入完整的 DeepSeek 官方密钥。未发送。")
            return
        action.configure(state="disabled")
        entry.configure(state="disabled")
        status.set("正在向 DeepSeek 验证一次，请稍候…")
        threading.Thread(target=connect, args=(key,), daemon=True).start()
        root.after(100, poll)

    action = ttk.Button(panel, text="验证一次并连接个人版", command=accept)
    action.pack(fill="x", pady=8, ipady=5)
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.after(250, entry.focus_force)
    root.mainloop()
    server.should_exit = True
    llm.private_teacher = None


if __name__ == "__main__":
    main()
