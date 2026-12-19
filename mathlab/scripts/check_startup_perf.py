#!/usr/bin/env python3
"""启动性能守卫（CI 守卫，见 ``.github/workflows/perf.yml``）。

在隔离环境下测量并校验冷启动关键路径，避免「启动变慢」悄悄回归：

* **P1 入口导入耗时**：在干净子进程中测量 ``import mathlab.main`` 的耗时。
* **P2 启动期重依赖泄漏**：入口导入完成后不得加载 sympy / matplotlib / scipy /
  sklearn / networkx / openai / pythonnet(clr) / jedi / requests 等重型库
  （它们都应按需加载，见各模块的延迟导入注释）。
* **P3 MainWindow 装配耗时**：隔离 Jupyter / IPC / AutoSaver / 延迟初始化后，
  测量真实 ``MainWindow()`` 的构造耗时与首屏展示耗时。
* **P4 隐藏面板不提前创建 WebEngine**：``JupyterPanel`` / ``LatexChatWidget`` /
  ``AutocompleteTextEdit`` 构造后，子控件中不得出现 ``QWebEngineView``；
  MainWindow 冷启动同样不得创建任何 ``QWebEngineView``。

耗时阈值采用棘轮思路（当前实测 × 充足余量），只允许继续变快，不允许明显回退；
P2/P4 为确定性硬门禁，不受 runner 性能波动影响。

用法::

    python mathlab/scripts/check_startup_perf.py
    python mathlab/scripts/check_startup_perf.py --report --json test-results/perf-results.json

Linux 无显示环境（CI）请配合 xvfb：``xvfb-run --auto-servernum python …``。
退出码：0 全部通过；1 有阈值被突破或门禁失败。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):  # Windows GBK 控制台防假失败
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]

# ── 阈值（毫秒，只降不升）──────────────────────────────────────────────────────
# 数值按「23 倍余量」设定：本机实测 import≈0.6s / init≈0.5s / show≈0.2s，
# 给共享 CI runner 预留充足波动空间；真正防止回退的是 P2 / P4 结构门禁。
THRESHOLDS_MS = {
    "import_ms": 4000,
    "mainwindow_init_ms": 4000,
    "first_show_ms": 6000,
}

# 启动期不应当被导入的重型依赖（应全部按需加载）
HEAVY_MODULES = (
    "sympy",
    "matplotlib",
    "scipy",
    "sklearn",
    "networkx",
    "openai",
    "clr",
    "jedi",
    "requests",
    "onnxruntime",
    "torch",
    "pandas",
    "jupyter_client",
)


# ─────────────────────────────────────────────────────────────────────────────
# 子进程：真实测量入口导入 / MainWindow 装配 / 隐藏面板 WebEngine 门禁
# ─────────────────────────────────────────────────────────────────────────────
def _run_boot_child(out_path: str) -> None:
    """在被测子进程中执行真实测量并写 JSON；不依赖父进程的任何 Qt 状态。"""
    import platform
    import time

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    # P1：入口导入耗时（计时前不导入任何项目模块）
    t0 = time.perf_counter()
    import mathlab.main  # noqa: F401  触发真实入口导入链

    import_ms = (time.perf_counter() - t0) * 1000.0

    # P2：入口导入后不得加载重型依赖
    heavy_loaded = sorted(mod for mod in HEAVY_MODULES if mod in sys.modules)

    from PySide6.QtCore import QObject, QSettings, Signal
    from PySide6.QtWidgets import QApplication, QWidget

    # 隔离 QSettings 与配置写入，避免污染仓库 settings.json / 用户配置
    tmp_dir = tempfile.mkdtemp(prefix="mathlab-startup-perf-")
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tmp_dir)
    import mathlab.utils.config_manager as cm

    setattr(cm, "update_config", lambda patch: None)
    setattr(cm, "save_config", lambda data: None)
    import mathlab.utils.theme_manager as tm

    setattr(tm, "load_settings", lambda: {"theme": "dark", "accent": ""})
    setattr(tm, "save_settings", lambda patch: None)
    tm._cached_theme = None

    app = QApplication(sys.argv[:1])  # noqa: F841 - 保留引用直到进程退出

    # ── 桩替身：隔离重型外部服务（与 test_p0_ui_baseline.py 夹具一致）──────────
    class _StubJupyterManager:
        _default_timeout = 1

        def __init__(self):
            self.url = "http://127.0.0.1:8899"
            self.port = 8899

        def start(self, timeout=None):
            return False

        def stop(self):
            pass

    class _StubJupyterPanel(QWidget):
        def __init__(self, url, parent=None):
            super().__init__(parent)
            self.url = url

    class _StubIPCServer(QObject):
        command_received = Signal(dict)

        def __init__(self, port=0, parent=None):
            super().__init__(parent)
            self.port = port

        def start(self):
            pass

        def stop(self):
            pass

    class _StubAutoSaver:
        def __init__(self, main_window, interval_ms=None):
            self.main_window = main_window

        def check_and_recover(self):
            pass

        def clean_up(self):
            pass

        def reload_interval(self):
            return 60_000

    class _StubCanvasTracker:
        def __init__(self, engine, debounce_ms=800):
            self.engine = engine

    import mathlab.core.canvas_tracker as canvas_tracker
    import mathlab.ui.main_window as mw_mod
    from mathlab.ui import _mixin_ui_setup as ui_setup

    # 用 setattr 做桩替换：这些模块属性在运行时会被替换，静态类型检查下原属性为类型对象/方法
    setattr(ui_setup, "JupyterManager", _StubJupyterManager)
    setattr(ui_setup, "JupyterPanel", _StubJupyterPanel)
    setattr(mw_mod, "JupyterIPCServer", _StubIPCServer)
    setattr(mw_mod, "JupyterIPCClient", lambda port: object())
    setattr(mw_mod, "AutoSaver", _StubAutoSaver)
    setattr(canvas_tracker, "CanvasShadowTracker", _StubCanvasTracker)
    setattr(mw_mod.MainWindow, "_deferred_init", lambda self: None)

    # ── P4：隐藏面板构造后不得提前创建 QWebEngineView ─────────────────────────
    from PySide6.QtWebEngineWidgets import QWebEngineView

    from mathlab.ui.code_editor import AutocompleteTextEdit
    from mathlab.ui.jupyter_panel import JupyterPanel
    from mathlab.ui.latex_chat_widget import LatexChatWidget

    def _count_views(widget) -> int:
        return len(widget.findChildren(QWebEngineView))

    t_probe = time.perf_counter()
    lazy_counts: dict[str, int] = {}

    jupyter_panel = JupyterPanel("http://127.0.0.1:8888")
    lazy_counts["JupyterPanel"] = _count_views(jupyter_panel)
    jupyter_panel.deleteLater()

    chat_widget = LatexChatWidget()
    lazy_counts["LatexChatWidget"] = _count_views(chat_widget)
    chat_widget.deleteLater()

    editor = AutocompleteTextEdit()
    lazy_counts["AutocompleteTextEdit"] = _count_views(editor)
    editor.deleteLater()
    lazy_probe_ms = (time.perf_counter() - t_probe) * 1000.0

    # ── P3：真实 MainWindow 装配 + 首屏展示耗时 ───────────────────────────────
    t_init = time.perf_counter()
    window = mw_mod.MainWindow()
    mainwindow_init_ms = (time.perf_counter() - t_init) * 1000.0

    mainwindow_views = _count_views(window)

    t_show = time.perf_counter()
    window.show()
    app.processEvents()
    first_show_ms = (time.perf_counter() - t_show) * 1000.0

    result = {
        "python": platform.python_version(),
        "platform": sys.platform,
        "import_ms": round(import_ms, 1),
        "mainwindow_init_ms": round(mainwindow_init_ms, 1),
        "first_show_ms": round(first_show_ms, 1),
        "lazy_probe_ms": round(lazy_probe_ms, 1),
        "heavy_modules_loaded": heavy_loaded,
        "mainwindow_webengine_views": mainwindow_views,
        "lazy_panel_webengine_views": lazy_counts,
    }
    Path(out_path).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.stdout.flush()
    # 直接退出：跳过 Qt / 后台线程的清理等待，确保基准测量不被收尾耗时拖住
    os._exit(0)


# ─────────────────────────────────────────────────────────────────────────────
# 父进程：拉起子进程、校验阈值、输出报告
# ─────────────────────────────────────────────────────────────────────────────
def _run_child(timeout: int = 120) -> dict:
    fd, out_path = tempfile.mkstemp(prefix="mathlab-startup-perf-", suffix=".json")
    os.close(fd)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    cmd = [sys.executable, str(Path(__file__).resolve()), "--boot-child", "--boot-out", out_path]
    try:
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"启动性能子进程超过 {timeout}s 未返回: {exc}") from exc
    if proc.returncode != 0:
        tail = "\n".join((proc.stderr or proc.stdout or "").splitlines()[-30:])
        raise RuntimeError(f"启动性能子进程异常退出（code={proc.returncode}）：\n{tail}")
    try:
        return json.loads(Path(out_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"无法读取子进程测量结果: {exc}") from exc
    finally:
        try:
            os.remove(out_path)
        except OSError:
            pass


def evaluate(result: dict) -> tuple[list[str], list[str]]:
    """基于阈值与结构门禁评估测量结果，返回 ``(report_lines, failures)``。"""
    reports: list[str] = []
    failures: list[str] = []

    reports.append(
        f"运行环境: Python {result.get('python')} / {result.get('platform')} "
        f"(lazy probe {result.get('lazy_probe_ms', 0):.1f} ms)"
    )

    for key, label in (
        ("import_ms", "import mathlab.main"),
        ("mainwindow_init_ms", "构造 MainWindow"),
        ("first_show_ms", "首屏 show + processEvents"),
    ):
        value = float(result.get(key, 0.0))
        threshold = THRESHOLDS_MS[key]
        ok = value <= threshold
        reports.append(f"{label:<28}: {value:8.1f} ms / 阈值 {threshold} ms {'[OK]' if ok else '[FAIL]'}")
        if not ok:
            failures.append(f"{key} 达到 {value:.1f} ms，超过阈值 {threshold} ms（启动路径出现明显回退）")

    heavy = result.get("heavy_modules_loaded") or []
    reports.append(f"启动期重依赖泄漏         : {heavy if heavy else '无'}")
    if heavy:
        failures.append(f"P2 入口导入阶段加载了重型依赖 {heavy}，请改为按需导入")

    mainwindow_views = int(result.get("mainwindow_webengine_views", 0))
    reports.append(f"MainWindow 内 QWebEngineView : {mainwindow_views}")
    if mainwindow_views != 0:
        failures.append(f"P4 MainWindow 冷启动创建了 {mainwindow_views} 个 QWebEngineView，应延迟到面板可见时再创建")

    lazy_counts = result.get("lazy_panel_webengine_views") or {}
    lazy_text = " / ".join(f"{name}={count}" for name, count in lazy_counts.items()) or "（无）"
    reports.append(f"隐藏面板提前创建视图数   : {lazy_text}")
    eager = {name: count for name, count in lazy_counts.items() if int(count) != 0}
    if eager:
        failures.append(f"P4 隐藏面板构造时提前创建了 QWebEngineView: {eager}")

    return reports, failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MathLab 启动性能守卫")
    parser.add_argument("--report", action="store_true", help="输出详细测量报告")
    parser.add_argument("--json", metavar="PATH", help="将测量结果与判定写入 JSON 文件（供 CI 上传）")
    parser.add_argument("--boot-child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--boot-out", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.boot_child:
        if not args.boot_out:
            print("--boot-child 需要 --boot-out", file=sys.stderr)
            return 1
        _run_boot_child(args.boot_out)
        return 0

    try:
        result = _run_child()
    except RuntimeError as exc:
        print(f"[启动性能守卫] 测量失败: {exc}", file=sys.stderr)
        return 1

    reports, failures = evaluate(result)

    print("启动性能守卫报告")
    print("=" * 60)
    for line in reports:
        print(line)
    if args.report:
        print("-" * 60)
        print("原始测量数据:")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    print("=" * 60)

    if failures:
        print(f"结果: 失败（{len(failures)} 项）")
        for item in failures:
            print(f"  - {item}")
    else:
        print("结果: 全部通过 [OK]")

    if args.json:
        payload = {"result": result, "report": reports, "failures": failures, "passed": not failures}
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
