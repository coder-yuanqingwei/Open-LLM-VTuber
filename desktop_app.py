"""
大肥鱼 Mac 桌面版启动器

后台线程里跑 Open-LLM-VTuber 后端（uvicorn），
前台用 pywebview 开一个原生 macOS 窗口加载 Web UI。
关闭窗口即自动退出后端。
"""

import os
import sys
import shutil
import atexit
import asyncio
import threading
import socket
import webview  # pywebview


def _is_bundled() -> bool:
    """是否运行在 py2app 独立包里（Resources 只读）。"""
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(here) == "Resources" and os.path.basename(
        os.path.dirname(here)
    ) == "Contents":
        return True
    return bool(getattr(sys, "frozen", False))


def _resolve_root() -> str:
    """代码/资源所在目录（独立包为 Contents/Resources，源码运行为项目根）。"""
    here = os.path.dirname(os.path.abspath(__file__))
    if _is_bundled():
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        resources = os.path.abspath(os.path.join(exe_dir, "..", "Resources"))
        if os.path.isdir(resources):
            return resources
    return here


ROOT = _resolve_root()
sys.path.insert(0, ROOT)  # 保证能 import src 等包

# 需软链进可写目录的只读资源（体积大 / 纯读取）
_LINK_RESOURCES = [
    "frontend", "live2d-models", "backgrounds", "characters",
    "avatars", "prompts", "assets", "web_tool", "config_templates",
    "models", "model_dict.json", "upgrade_codes", "pyproject.toml",
]
# 需可写、首次启动从 Resources 复制出来的文件
_COPY_RESOURCES = ["conf.yaml", "conf.yaml.default"]


def _prepare_writable_workdir() -> str:
    """
    独立包装进 /Applications 后 Resources 只读，而后端要写 cache/、chat_history/，
    还可能改 conf.yaml。这里把工作目录迁到 ~/Library/Application Support/大肥鱼：
    只读资源用软链指回 Resources，可写文件首次复制出来，代码里的相对路径照常工作。
    """
    if not _is_bundled():
        return ROOT  # 源码 / .venv 启动器运行，项目目录本身可写

    workdir = os.path.expanduser("~/Library/Application Support/大肥鱼")
    os.makedirs(workdir, exist_ok=True)

    for name in _LINK_RESOURCES:
        src = os.path.join(ROOT, name)
        dst = os.path.join(workdir, name)
        if not os.path.exists(src) or os.path.islink(dst) or os.path.exists(dst):
            continue
        try:
            os.symlink(src, dst)
        except Exception:
            pass

    for name in _COPY_RESOURCES:
        src = os.path.join(ROOT, name)
        dst = os.path.join(workdir, name)
        if os.path.exists(src) and not os.path.exists(dst):
            try:
                shutil.copy2(src, dst)
            except Exception:
                pass

    return workdir


WORKDIR = _prepare_writable_workdir()
os.chdir(WORKDIR)

os.environ.setdefault("HF_HOME", os.path.join(WORKDIR, "models"))
os.environ.setdefault("MODELSCOPE_CACHE", os.path.join(WORKDIR, "models"))

from pathlib import Path  # noqa: E402

import uvicorn  # noqa: E402
import tomli  # noqa: E402
from loguru import logger  # noqa: E402

from src.open_llm_vtuber.server import WebSocketServer  # noqa: E402
from src.open_llm_vtuber.config_manager import Config, read_yaml, validate_config  # noqa: E402
from upgrade_codes.upgrade_manager import UpgradeManager  # noqa: E402


def get_version() -> str:
    with open("pyproject.toml", "rb") as f:
        return tomli.load(f)["project"]["version"]


import urllib.request

FRONTEND_PORT = 12393  # 前端把 WS/HTTP 地址硬编码成 12393，桌面版必须绑这个端口


def is_port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) != 0


def looks_like_vtuber_server(port: int) -> bool:
    """判断 12393 上是否已经跑着 Open-LLM-VTuber 服务，是则直接复用。"""
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/", timeout=2
        ) as resp:
            return b"Open-LLM-Vtuber" in resp.read(2048)
    except Exception:
        return False


def start_backend() -> tuple[int, "uvicorn.Server | None"]:
    """确保 12393 上有 VTuber 后端，返回 (port, uvicorn_server 或 None=复用现成的)。"""
    if not is_port_free(FRONTEND_PORT):
        if looks_like_vtuber_server(FRONTEND_PORT):
            logger.info(f"端口 {FRONTEND_PORT} 已有 VTuber 服务，直接复用。")
            return FRONTEND_PORT, None
        raise RuntimeError(
            f"端口 {FRONTEND_PORT} 被其他程序占用，无法启动。请关闭占用该端口的程序后重试。"
        )

    upgrade_manager = UpgradeManager()
    atexit.register(WebSocketServer.clean_cache)

    config: Config = validate_config(read_yaml("conf.yaml"))
    server = WebSocketServer(config=config)
    logger.info("Initializing server context...")
    asyncio.run(server.initialize())
    logger.info("Server context initialized.")

    uvicorn_server = uvicorn.Server(
        uvicorn.Config(
            app=server.app,
            host="127.0.0.1",
            port=FRONTEND_PORT,
            log_level="info",
        )
    )
    threading.Thread(target=uvicorn_server.run, name="backend", daemon=True).start()

    # 等后端就绪（最多 15 秒）
    import time

    for _ in range(75):
        if not is_port_free(FRONTEND_PORT):
            return FRONTEND_PORT, uvicorn_server
        time.sleep(0.2)
    raise RuntimeError("后端启动超时")


def main():
    logger.remove()
    logger.add(sys.stderr, level="INFO", format="<green>{time:HH:mm:ss}</green> | {message}")
    logger.info(f"大肥鱼桌面版 v{get_version()} 启动中…")

    try:
        port, uvicorn_server = start_backend()
    except Exception as e:
        logger.error(f"后端启动失败: {e}")
        webview.create_window(
            "大肥鱼 - 启动失败",
            html=f"<h1 style='font-family:sans-serif'>后端启动失败</h1><pre style='font-family:monospace'>{e}</pre>",
            width=560,
            height=360,
        )
        webview.start()
        return

    # 关窗口时停后端（复用现成服务时不关别人的）
    def on_closed():
        if uvicorn_server is None:
            logger.info("窗口关闭（后端为复用的外部服务，保持其运行）。")
            return
        logger.info("窗口关闭，正在停止后端…")
        uvicorn_server.should_exit = True

    window = webview.create_window(
        title="大肥鱼",
        url=f"http://127.0.0.1:{port}/",
        width=1440,
        height=900,
        min_size=(1024, 680),
        background_color="#101014",
    )
    window.events.closed += on_closed
    webview.start(gui="cocoa")  # macOS 原生 WKWebView


if __name__ == "__main__":
    main()
