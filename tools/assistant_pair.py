"""One local masked entry, two isolated services. No automatic model probe."""
import argparse
from contextlib import ExitStack
import multiprocessing as mp
import os
from pathlib import Path
import re
import socket
import tempfile
from threading import Thread
import time


def _serve(channel, role, host, root, port, scratch=False):
    """The hostname and port are public. A key is received only by local pipe after boot."""
    os.environ.update(LLM_API_KEY="", HF_HUB_OFFLINE="1", OMP_NUM_THREADS="4")
    import uvicorn
    from app import llm, deepseek, storage
    from app.visitor_teacher import VisitorTeacher
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    llm.API_KEY = ""
    with ExitStack() as stack:
        sock = stack.enter_context(socket.socket())
        sock.bind(("127.0.0.1", port))
        if role == "guest":
            from tools.share_demo import build_demo
            directory = stack.enter_context(tempfile.TemporaryDirectory(prefix="bjt-guest-"))
            app = build_demo(directory, memory_root=root / ".visitor-memory", hostname=host)
        else:
            if scratch:
                storage.DB_PATH = root / "sandbox.db"
            from app.main import app
            app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
            app.state.assistant = "personal"
            app.state.unverified = True
        server = uvicorn.Server(uvicorn.Config(app, log_config=None, log_level="error", access_log=False,
                                               proxy_headers=False, limit_concurrency=32))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        for _ in range(200):
            if server.started:
                break
            time.sleep(.05)
        if not server.started:
            raise RuntimeError("Local server startup failed")
        if role == "guest" and not scratch:
            from app import rag
            rag.prepare_local_models()
        channel.send(("ready", sock.getsockname()[1]))
        try:
            while thread.is_alive():
                if not channel.poll(.5):
                    continue
                data = channel.recv_bytes()
                if data == b"stop":
                    break
                if data == b"pause":
                    llm.private_teacher = llm.visitor_teacher = None
                else:
                    key = data.decode("ascii")
                    if role == "guest":
                        llm.visitor_teacher = VisitorTeacher(key, root / "visitor-quota.sqlite3", host)
                    else:
                        llm.private_teacher = lambda messages, secret=key: deepseek.complete(secret, messages)[0]
                    del key
                del data
                channel.send(("active", bool(llm.private_teacher or llm.visitor_teacher)))
        except (EOFError, BrokenPipeError):
            pass
        finally:
            server.should_exit = True
            thread.join(4)
            llm.private_teacher = llm.visitor_teacher = None


def start_pair(host, root, *, scratch=False):
    ctx = mp.get_context("spawn")
    services = {}
    for role, port in (("personal", 8016), ("guest", 18631)):
        control, receive = ctx.Pipe()
        process = ctx.Process(target=_serve, args=(receive, role, host, root, 0 if scratch else port, scratch),
                              daemon=True)
        process.start()
        receive.close()
        services[role] = (process, control)
    return services


def stop_pair(services):
    for process, pipe in services.values():
        if process.is_alive():
            try:
                pipe.send_bytes(b"stop")
            except (OSError, EOFError):
                pass
    for process, pipe in services.values():
        process.join(6)
        pipe.close()


def main(host):
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("电子伴学 · 个人与访客助手")
    root.attributes("-topmost", True)
    root.resizable(False, False)
    pane = ttk.Frame(root, padding=24)
    pane.pack()
    ttk.Label(pane, text="个人与访客学习助手", font=("Microsoft YaHei UI", 15, "bold")).pack(anchor="w")
    ttk.Label(pane, text=f"个人版仅本机使用。分享地址为 {host}\n"
              "两端使用同一个 DeepSeek 官方密钥，密钥只留在进程内。不会自动试调。\n"
              "问候也会计费。访客共享原有 20 次额度，每次最多 400 个输出 token。\n"
              "偏好和学习记录按档案分开。关闭此窗口会停止两个服务。",
              font=("Microsoft YaHei UI", 10), wraplength=510, justify="left").pack(anchor="w", pady=12)
    ttk.Label(pane, text="DeepSeek API Key").pack(anchor="w")
    entry = ttk.Entry(pane, show="●", exportselection=False, width=52, font=("Segoe UI", 12))
    entry.pack(fill="x", pady=6)
    for event in ("<<Copy>>", "<<Cut>>"):
        entry.bind(event, lambda _: "break")
    status = tk.StringVar(value="正在连接两个本机服务…")
    ttk.Label(pane, textvariable=status, foreground="#116943", wraplength=510).pack(anchor="w", pady=8)
    services = start_pair(host, Path(__file__).resolve().parents[1])
    ready, active = set(), set()

    def enable():
        value = entry.get().strip()
        entry.delete(0, "end")
        if not re.fullmatch(r"sk-[A-Za-z0-9_-]{13,}", value):
            status.set("格式不符，未发送。请重新输入完整的官方密钥。")
            return
        entry.configure(state="disabled")
        connect.configure(state="disabled")
        for _, pipe in services.values():
            pipe.send_bytes(value.encode("ascii"))
        status.set("正在配置，未向模型发送请求。")

    def pause():
        services["guest"][1].send_bytes(b"pause")
        pause_guest.configure(state="disabled")

    connect = ttk.Button(pane, text="启用两个助手（不试调）", state="disabled", command=enable)
    connect.pack(fill="x", ipady=5)
    pause_guest = ttk.Button(pane, text="暂停访客付费调用", state="disabled", command=pause)
    pause_guest.pack(fill="x", pady=6)
    def poll():
        for role, (process, pipe) in services.items():
            if not process.is_alive():
                status.set("服务启动失败或已停止。请检查 8016 和 18631 是否被占用。")
                connect.configure(state="disabled")
                pause_guest.configure(state="disabled")
                return
            if not pipe.poll():
                continue
            event, value = pipe.recv()
            if event == "ready":
                ready.add(role)
                if len(ready) == 2:
                    status.set("两个服务已就绪。请输入一次密钥，按下面的启用按钮。")
                    connect.configure(state="normal")
                    entry.focus_force()
            elif value:
                active.add(role)
                if len(active) == 2:
                    pause_guest.configure(state="normal")
                    status.set("两个助手已配置，未自动试调。请保留此窗口。")
                    root.attributes("-topmost", False)
                    root.iconify()
            else:
                active.discard(role)
                status.set("已暂停访客付费调用，个人版继续工作。重新输入密钥可恢复。")
                connect.configure(state="normal")
                entry.configure(state="normal")
        root.after(250, poll)
    root.after(200, poll)
    try:
        root.mainloop()
    finally:
        stop_pair(services)


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("hostname")
    host = args.parse_args().hostname
    if not re.fullmatch(r"[a-z0-9-]+[.]trycloudflare[.]com", host):
        args.error("Use the current public sharing hostname only")
    main(host)
