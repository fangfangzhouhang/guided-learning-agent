"""One opt-in public preview. Input is local to Tk, never available over HTTP."""
import argparse
import os
from pathlib import Path
import re
import socket
import tempfile
import threading
import tkinter as tk
from tkinter import ttk

import uvicorn

from tools.share_demo import build_demo


def run(hostname, directory):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["OMP_NUM_THREADS"] = "4"
    root_dir = Path(__file__).resolve().parents[1]
    app = build_demo(directory, memory_root=root_dir / ".visitor-memory", hostname=hostname)
    from app import llm, rag
    from app.visitor_teacher import VisitorTeacher, MAX_CALLS, MAX_OUTPUT

    sock = socket.socket()
    sock.bind(("127.0.0.1", 18631))
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_config=None,
                                           limit_concurrency=32, proxy_headers=False))
    threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True).start()
    rag.prepare_local_models()
    quota = root_dir / "visitor-quota.sqlite3"
    root = tk.Tk()
    root.title("电子伴学 · 公网访客额度")
    root.attributes("-topmost", True)
    root.resizable(False, False)
    box = ttk.Frame(root, padding=24)
    box.pack()
    ttk.Label(box, text="开启访客版「问老师」", font=("Microsoft YaHei UI", 15, "bold")).pack(anchor="w")
    ttk.Label(box, text=f"{hostname}\n所有访客共用 {MAX_CALLS} 次，每次最多输出 {MAX_OUTPUT} token。\n"
              "日常交流也会调用 DeepSeek，课程问题须有依据。输入和输出均可能计费。\n"
              "访客可选择在本机长期保存学习档案，与个人版隔离。\n"
              "密钥只在内存中使用，不自动试调。此窗口关闭后访客服务会停止。",
              font=("Microsoft YaHei UI", 10)).pack(anchor="w", pady=12)
    entry = ttk.Entry(box, show="●", exportselection=False, font=("Segoe UI", 12))
    entry.pack(fill="x")
    for event in ("<<Copy>>", "<<Cut>>"):
        entry.bind(event, lambda event: "break")
    status = tk.StringVar(value="等待输入 DeepSeek API Key，访客付费调用尚未启用。")
    ttk.Label(box, textvariable=status, foreground="#166446").pack(anchor="w", pady=8)

    def update():
        if llm.visitor_teacher:
            status.set(f"访客共享剩余 {llm.visitor_teacher.remaining()} 次。保留窗口以继续分享。")
            root.after(3000, update)

    def toggle():
        if llm.visitor_teacher:
            llm.visitor_teacher = None
            status.set("已暂停付费调用。额度未重置。")
            entry.configure(state="normal")
            button.configure(text="启用访客额度")
            return
        key = entry.get().strip()
        entry.delete(0, "end")
        if not key.startswith("sk-") or len(key) < 16 or not key.isascii() or not key.isprintable() or " " in key:
            status.set("密钥格式不符，未发送。")
            return
        llm.visitor_teacher = VisitorTeacher(key, quota, hostname)
        entry.configure(state="disabled")
        button.configure(text="暂停付费调用")
        update()
        root.attributes("-topmost", False)
        root.iconify()

    button = ttk.Button(box, text="启用访客额度", command=toggle)
    button.pack(fill="x", ipady=5)
    root.after(200, entry.focus_force)
    root.mainloop()
    llm.visitor_teacher = None
    server.should_exit = True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("hostname", help="current Quick Tunnel hostname, no URL path")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9-]+[.]trycloudflare[.]com", args.hostname):
        parser.error("expected the temporary tunnel hostname")
    with tempfile.TemporaryDirectory(prefix="bjt-demo-") as tmp:
        run(args.hostname, tmp)
