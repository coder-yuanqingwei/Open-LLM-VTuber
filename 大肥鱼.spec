# -*- mode: python ; coding: utf-8 -*-
"""
大肥鱼 Mac 桌面版 PyInstaller 构建配置

用法:
    .venv/bin/pyinstaller 大肥鱼.spec --noconfirm

产出:
    dist/大肥鱼.app   （完全独立，含 Python 运行时 + 全部依赖 + 资源）
"""
import os

# 项目根（spec 文件所在目录）
ROOT = os.path.abspath(SPECPATH)

# 需要打进包的资源目录 -> (源路径, 包内目标路径)
RESOURCE_DIRS = [
    "frontend",
    "live2d-models",
    "backgrounds",
    "characters",
    "avatars",
    "prompts",
    "assets",
    "config_templates",
    "web_tool",
    "models",  # ASR 语音模型（228M），完全独立包必须带上
    "upgrade_codes",
]
datas = []
for d in RESOURCE_DIRS:
    src = os.path.join(ROOT, d)
    if os.path.isdir(src):
        datas.append((src, d))

# 顶层资源文件
for f in ["conf.yaml", "conf.yaml.default", "model_dict.json", "pyproject.toml"]:
    src = os.path.join(ROOT, f)
    if os.path.isfile(src):
        datas.append((src, "."))

# 需要显式收集数据文件/原生库的包（含原生库/模型清单）
collect_all_pkgs = ["sherpa_onnx", "onnxruntime"]

from PyInstaller.utils.hooks import collect_all, collect_submodules

# collect_all 返回 (datas, binaries, hiddenimports) 三元组
extra_binaries = []
extra_hidden = []
for pkg in collect_all_pkgs:
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
    datas += pkg_datas
    extra_binaries += pkg_binaries
    extra_hidden += pkg_hidden

# 只排除确定不用且体积大的包。命名空间包（azure/google/ruamel/opentelemetry 等）
# PyInstaller 能正确处理，且可能被依赖间接引用，故保留，避免缺模块报错。
# 本项目语音用 edge_tts + sherpa_onnx，LLM 用云端 sensenova，下列云端 SDK 确实不用。
EXCLUDES = [
    "torch", "matplotlib", "tkinter",
    "PyQt5", "PyQt6", "PySide2", "PySide6",
    "IPython", "jupyter", "pytest", "py2app",
    "msal", "elevenlabs", "cartesia", "groq", "minimax", "fish", "zhipu",
    "googleapiclient",
    # 注意：PyObjCTools 是 pywebview Cocoa 后端依赖，不能排除（排了会启动崩溃）
]

a = Analysis(
    [os.path.join(ROOT, "desktop_app.py")],
    pathex=[ROOT],
    binaries=extra_binaries,
    datas=datas,
    hiddenimports=(
        extra_hidden
        + collect_submodules("sherpa_onnx")
        + collect_submodules("onnxruntime")
        + [
            "webview",
            "uvicorn",
            "uvicorn.logging",
            "uvicorn.loops",
            "uvicorn.loops.auto",
            "uvicorn.protocols",
            "uvicorn.protocols.http",
            "uvicorn.protocols.http.auto",
            "uvicorn.protocols.websockets",
            "uvicorn.protocols.websockets.auto",
            "uvicorn.lifespan",
            "uvicorn.lifespan.on",
            "src.open_llm_vtuber.server",
            "src.open_llm_vtuber.config_manager",
            "upgrade_codes.upgrade_manager",
        ]
    ),
    excludes=EXCLUDES,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    followsydmlinks=True,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="大肥鱼",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # GUI 应用，不弹终端
    icon=os.path.join(ROOT, "appicon/dafeiyu.icns"),
)

app = BUNDLE(
    exe,
    a.binaries,
    a.datas,
    name="大肥鱼.app",
    icon=os.path.join(ROOT, "appicon/dafeiyu.icns"),
    bundle_identifier="com.yuanqingwei.dafeiyu",
    info_plist={
        "CFBundleName": "大肥鱼",
        "CFBundleDisplayName": "大肥鱼",
        "CFBundleShortVersionString": "1.2.1",
        "NSMicrophoneUsageDescription": "大肥鱼需要使用麦克风来听懂你说话，和你语音聊天。",
        "NSCameraUsageDescription": "大肥鱼需要使用摄像头来看到你（可选功能）。",
    },
)
