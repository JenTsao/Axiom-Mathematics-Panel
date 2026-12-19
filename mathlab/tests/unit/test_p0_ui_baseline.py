"""P0 UI 重构基线守护（架构级重构前置安全网）。

覆盖三类基线，任何一项变化都必须在同一 PR 内同步更新
``mathlab/docs/UI_REFACTOR_BASELINE.md`` 与本文件常量：

1. **外壳装配契约**：7 个静态 Dock + 4 个中央 Tab 的 objectName / 类 / 停靠区 /
   标题 i18n key / 默认显隐 / Tab 合并关系，以及真实面板装配、Tab 切换与
   真实 ``MainWindow`` 冷启动冒烟；
2. **依赖图谱契约**：面板经 ``self.window() / self.parent()`` 访问宿主属性的集合
   （AST 静态扫描），以及「UI 模块不得反向导入 main_window」的架构边界；
3. **三主题截图基线**：真实 ``MainWindow`` 装配体在 light / dark / sepia 下渲染
   非空、非纯色、两两像素差异显著且画布背景跟随主题；基线图落盘
   ``test-results/ui-baseline/``（已被 .gitignore 忽略，供人工评审）。

重型外部服务（Jupyter / IPC / AutoSaver / 延迟初始化）在夹具中以桩隔离；
全部 Qt 用例遵循 AGENTS.md §7：qtbot 管理生命周期、waitUntil 等待，禁 sleep。
"""

from __future__ import annotations

import ast
import json
import types
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QSettings, Qt, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDockWidget, QMainWindow, QWidget

from mathlab.ui._mixin_ui_setup import UISetupMixin
from mathlab.utils.i18n_manager import t
from mathlab.utils.theme_tokens import THEME_TOKENS

_REPO_ROOT = Path(__file__).resolve().parents[3]
_UI_DIR = _REPO_ROOT / "mathlab" / "ui"

# ── 基线 1：外壳装配契约（必须与 UI_REFACTOR_BASELINE.md §2 一致）───────────────

DOCK_CONTRACT: dict[str, dict] = {
    "dockAlgebra": {
        "attr": "algebra_panel",
        "module": "mathlab.ui.algebra_panel",
        "cls_name": "AlgebraPanel",
        "area": Qt.DockWidgetArea.LeftDockWidgetArea,
        "title_key": "algebra_panel.title",
        "default_visible": True,
    },
    "dockProperties": {
        "attr": "properties_panel",
        "module": "mathlab.ui.properties_panel",
        "cls_name": "PropertiesPanel",
        "area": Qt.DockWidgetArea.RightDockWidgetArea,
        "title_key": "properties_panel.title",
        "default_visible": True,
    },
    "dockConsole": {
        "attr": "console",
        "module": "mathlab.ui.console",
        "cls_name": "PythonConsole",
        "area": Qt.DockWidgetArea.BottomDockWidgetArea,
        "title_key": "console.title",
        "default_visible": True,
    },
    "dockMathConsole": {
        "attr": "math_console",
        "module": "mathlab.ui.math_console",
        "cls_name": "MathConsole",
        "area": Qt.DockWidgetArea.BottomDockWidgetArea,
        "title_key": "math_console.title",
        # 基线现状：MathConsole.__init__ 在标题后追加引擎后缀（retranslate_ui 会丢掉该后缀）
        "title_suffix": " (Octave / NumEngine)",
        "default_visible": False,
    },
    "dockFunctionExplorer": {
        "attr": "function_explorer",
        "module": "mathlab.ui.function_explorer_panel",
        "cls_name": "FunctionExplorerPanel",
        "area": Qt.DockWidgetArea.LeftDockWidgetArea,
        "title_key": "function_explorer.title",
        "default_visible": False,
    },
    "dockAlgoVis": {
        "attr": "algo_vis_panel",
        "module": "mathlab.ui.algo_vis_panel",
        "cls_name": "AlgoVisPanel",
        "area": Qt.DockWidgetArea.RightDockWidgetArea,
        "title_key": "algo_vis.title",
        "default_visible": True,
    },
    "dockAITools": {
        "attr": "ai_tools_panel",
        "module": "mathlab.ui.ai_tools_panel",
        "cls_name": "AIToolsPanel",
        "area": Qt.DockWidgetArea.RightDockWidgetArea,
        "title_key": "ai_tools.title",
        "default_visible": True,
    },
}

# 中央 Tab 顺序契约（索引即基线；Jupyter 为软依赖，测试中以桩替身装配）
CENTRAL_TAB_CONTRACT: list[dict] = [
    {
        "index": 0,
        "attr": "central_widget",
        "module": "mathlab.ui.canvas",
        "cls_name": "GeometryCanvas",
        "title_key": "main_window.geometry_tools",
    },
    {
        "index": 1,
        "attr": "notebook",
        "module": "mathlab.ui.notebook_panel",
        "cls_name": "NotebookPanel",
        "title_key": "notebook.title",
    },
    {
        "index": 2,
        "attr": "geogebra_panel",
        "module": "mathlab.ui.geometry_panel",
        "cls_name": "GeometryPanel",
        "title_key": "main_window.mini_geogebra",
    },
    {
        "index": 3,
        "attr": "jupyter_workspace",
        "module": None,  # 软依赖：测试用 _StubJupyterPanel 替身
        "cls_name": None,
        "title_key": "main_window.jupyter_workspace",
    },
]

# ── 基线 2：面板 → 宿主依赖图谱（AST 静态扫描，可执行自证）──────────────────────

HOST_DEPENDENCY_BASELINE: dict[str, dict[str, list[str]]] = {
    "ai_tools_panel.py": {"AIToolsPanel": ["ai_manager", "canvas_tracker", "central_widget", "geometry_engine"]},
    "console.py": {"PythonConsole": ["ai_tools_panel"]},
    "preferences_dialog.py": {"PreferencesDialog": ["ai_manager", "autosaver"]},
}


# ── 桩替身（隔离重型外部服务）─────────────────────────────────────────────────


class _StubJupyterManager:
    """假 JupyterManager：不启动真实服务，立即返回失败（主线程仅走空安全分支）。"""

    _default_timeout = 1

    def __init__(self):
        self.url = "http://127.0.0.1:8899"
        self.port = 8899

    def start(self, timeout=None):
        return False

    def stop(self):
        pass


class _StubJupyterPanel(QWidget):
    """假 JupyterPanel：不创建 QWebEngineView。"""

    def __init__(self, url, parent=None):
        super().__init__(parent)
        self.url = url


class _StubIPCServer(QObject):
    """假 IPC 服务端：保留 command_received 信号契约，不监听端口。"""

    command_received = Signal(dict)

    def __init__(self, port=0, parent=None):
        super().__init__(parent)
        self.port = port

    def start(self):
        pass

    def stop(self):
        pass


class _StubAutoSaver:
    """假 AutoSaver：不写 autosave 目录、不读项目文件。"""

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


class _ShellHost(QMainWindow, UISetupMixin):
    """最小外壳宿主：真实面板 + 真实布局，不启动 IPC / Jupyter / 插件等外部依赖。"""

    def __init__(self):
        super().__init__()
        from mathlab.core.python_repl import PythonREPL

        self.python_repl = PythonREPL()
        self.cmd_manager = types.SimpleNamespace()
        self.ipc_client = None

    def handle_ai_explain(self, *args, **kwargs):
        pass

    def handle_console_plot(self, payload):
        pass

    def _show_command_palette(self):
        pass


# ── 夹具 ─────────────────────────────────────────────────────────────────────


@pytest.fixture
def isolated_ui_settings(tmp_path, monkeypatch):
    """隔离 QSettings 与 theme_manager 对仓库 settings.json 的读写。"""
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path))
    import mathlab.utils.theme_manager as tm

    state = {"theme": "dark", "accent": ""}
    monkeypatch.setattr(tm, "load_settings", lambda: dict(state))
    monkeypatch.setattr(tm, "save_settings", lambda patch: state.update(patch))
    monkeypatch.setattr(tm, "_cached_theme", None)
    yield state
    tm._cached_theme = None
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "")


@pytest.fixture
def shell_host(qtbot, monkeypatch, isolated_ui_settings):
    """真实 7 Dock + 4 中央 Tab 装配体（Jupyter 以桩替身）。"""
    import mathlab.ui._mixin_ui_setup as ui_setup

    monkeypatch.setattr(ui_setup, "JupyterManager", _StubJupyterManager)
    monkeypatch.setattr(ui_setup, "JupyterPanel", _StubJupyterPanel)

    win = _ShellHost()
    qtbot.addWidget(win)
    win.setup_ui()
    win.setup_docks()
    return win


@pytest.fixture
def main_window(qtbot, monkeypatch, isolated_ui_settings):
    """真实 MainWindow 冷启动夹具：隔离 IPC / Jupyter / AutoSaver / 延迟初始化。"""
    import mathlab.core.canvas_tracker as canvas_tracker
    import mathlab.ui._mixin_ui_setup as ui_setup
    import mathlab.ui.main_window as mw_mod

    monkeypatch.setattr(ui_setup, "JupyterManager", _StubJupyterManager)
    monkeypatch.setattr(ui_setup, "JupyterPanel", _StubJupyterPanel)
    monkeypatch.setattr(mw_mod, "JupyterIPCServer", _StubIPCServer)
    monkeypatch.setattr(mw_mod, "JupyterIPCClient", lambda port: object())
    monkeypatch.setattr(mw_mod, "AutoSaver", _StubAutoSaver)
    monkeypatch.setattr(canvas_tracker, "CanvasShadowTracker", _StubCanvasTracker)
    monkeypatch.setattr(mw_mod.MainWindow, "_deferred_init", lambda self: None)

    win = mw_mod.MainWindow()
    qtbot.addWidget(win)
    yield win
    try:
        mw_mod.get_i18n().remove_language_change_listener(win._on_language_changed)
    except Exception:
        pass


# ── 1. 外壳装配契约与冒烟 ─────────────────────────────────────────────────────


@pytest.mark.qt
def test_shell_assembles_seven_docks_with_baseline_contract(shell_host):
    win = shell_host
    docks = {d.objectName(): d for d in win.findChildren(QDockWidget)}
    assert set(docks) == set(DOCK_CONTRACT), f"Dock 集合偏离基线: {sorted(set(docks) ^ set(DOCK_CONTRACT))}"

    for name, spec in DOCK_CONTRACT.items():
        dock = docks[name]
        assert getattr(win, spec["attr"]) is dock, f"{name} 未绑定到 host.{spec['attr']}"
        assert type(dock).__name__ == spec["cls_name"], f"{name} 面板类偏离基线: {type(dock).__name__}"
        assert type(dock).__module__ == spec["module"], f"{name} 面板模块偏离基线: {type(dock).__module__}"
        assert win.dockWidgetArea(dock) == spec["area"], f"{name} 停靠区偏离基线"
        expected_title = t(spec["title_key"]) + spec.get("title_suffix", "")
        assert dock.windowTitle() == expected_title, f"{name} 标题未走 i18n key {spec['title_key']}"
        # 注意：AlgoVisPanel / AIToolsPanel 把 self.widget 赋成 QWidget 实例，
        # 遮蔽了 QDockWidget.widget() 方法，因此这里用子控件存在性校验内容区。
        assert dock.findChildren(QWidget), f"{name} 缺少内容控件"

    # Tab 合并关系（底部控制台对 / 右侧算法与 AI 对）
    assert win.math_console in win.tabifiedDockWidgets(win.console)
    assert win.ai_tools_panel in win.tabifiedDockWidgets(win.algo_vis_panel)

    # setup_docks 阶段的默认显隐：函数探索器默认隐藏
    assert docks["dockFunctionExplorer"].isHidden()
    assert not docks["dockAlgebra"].isHidden()


@pytest.mark.qt
def test_central_tabs_contract_and_switching(shell_host, qtbot):
    win = shell_host
    tabs = win.central_tabs
    assert win.centralWidget() is tabs
    assert tabs.objectName() == "central_tabs"
    assert tabs.count() == len(CENTRAL_TAB_CONTRACT) == 4

    for spec in CENTRAL_TAB_CONTRACT:
        idx = spec["index"]
        widget = tabs.widget(idx)
        assert widget is getattr(win, spec["attr"]), f"Tab[{idx}] 未绑定到 host.{spec['attr']}"
        if spec["cls_name"] is not None:
            assert type(widget).__name__ == spec["cls_name"], f"Tab[{idx}] 类偏离基线: {type(widget).__name__}"
            assert type(widget).__module__ == spec["module"], f"Tab[{idx}] 模块偏离基线: {type(widget).__module__}"
        assert tabs.tabText(idx) == t(spec["title_key"]), f"Tab[{idx}] 标题未走 i18n key {spec['title_key']}"

    win.show()
    qtbot.waitUntil(lambda: win.isVisible(), timeout=3000)
    for idx in (1, 2, 3, 0):
        tabs.setCurrentIndex(idx)
        qtbot.waitUntil(lambda i=idx: tabs.currentIndex() == i, timeout=2000)
        assert tabs.currentWidget() is tabs.widget(idx), f"切换 Tab[{idx}] 后当前页不符"
    assert tabs.currentIndex() == 0, "冷启动基线：几何画板必须位于索引 0"


@pytest.mark.qt
def test_main_window_boot_matches_baseline_shell(main_window, qtbot):
    """真实 MainWindow 冷启动：4 个中央 Tab + 7 个 Dock + 菜单/工具栏与默认布局。"""
    win = main_window
    win.resize(1280, 800)
    win.show()
    qtbot.waitUntil(lambda: win.isVisible(), timeout=3000)

    assert win.windowTitle() == t("main_window.title")
    tabs = win.central_tabs
    assert tabs.count() == len(CENTRAL_TAB_CONTRACT) == 4
    assert tabs.currentIndex() == 0, "冷启动必须落在几何画板（R-08 基线）"
    for spec in CENTRAL_TAB_CONTRACT:
        assert tabs.tabText(spec["index"]) == t(spec["title_key"])

    docks = {d.objectName(): d for d in win.findChildren(QDockWidget)}
    assert set(docks) == set(DOCK_CONTRACT)
    for name, spec in DOCK_CONTRACT.items():
        dock = docks[name]
        expected_title = t(spec["title_key"]) + spec.get("title_suffix", "")
        assert dock.windowTitle() == expected_title
        # 首启默认布局（session_state._apply_default_layout）显隐基线
        assert dock.isHidden() is (not spec["default_visible"]), f"{name} 默认显隐与基线不符"

    menu_titles = [a.text() for a in win.menuBar().actions()]
    assert menu_titles == [
        t("menu.file"),
        t("menu.edit"),
        t("menu.view"),
        t("menu.tools"),
        t("menu.ai"),
        t("menu.help"),
    ]
    assert win.toolbar.objectName() == "mainToolbar"
    assert len(win.tool_actions) == 6


@pytest.mark.qt
def test_toolbar_icon_only_controls_have_accessible_names(main_window):
    """无障碍基线（ui-ux-pro-max §1）：纯图标控件必须同时有 tooltip 与 accessibleName。"""
    win = main_window
    for action in list(win.tool_actions) + [win._zoom_in_action, win._zoom_out_action]:
        assert action.toolTip().strip(), f"{action.text()} 缺少 tooltip"
        btn = win.toolbar.widgetForAction(action)
        assert btn is not None
        assert btn.accessibleName().strip(), f"{action.text()} 缺少 accessibleName"
    for btn in (win.lang_btn, win.settings_btn):
        assert btn.toolTip().strip()
        assert btn.accessibleName().strip()


# ── 2. 依赖图谱与架构边界（纯静态）───────────────────────────────────────────


def _is_window_or_parent_call(node: ast.AST) -> bool:
    """判断节点是否为 ``self.window()`` / ``self.parent()``。"""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    return (
        isinstance(func, ast.Attribute)
        and func.attr in ("window", "parent")
        and isinstance(func.value, ast.Name)
        and func.value.id == "self"
    )


def _scan_host_dependencies(ui_dir: Path) -> dict[str, dict[str, list[str]]]:
    """AST 扫描：收集各 UI 类经 ``self.window()/self.parent()`` 访问的宿主属性名。"""
    result: dict[str, dict[str, list[str]]] = {}
    for py in sorted(ui_dir.glob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            deps: set[str] = set()
            for item in node.body:
                if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                aliases: set[str] = set()
                for sub in ast.walk(item):
                    if isinstance(sub, ast.Assign) and _is_window_or_parent_call(sub.value):
                        for target in sub.targets:
                            if isinstance(target, ast.Name):
                                aliases.add(target.id)
                    elif isinstance(sub, ast.AnnAssign) and _is_window_or_parent_call(sub.value):
                        if isinstance(sub.target, ast.Name):
                            aliases.add(sub.target.id)
                for sub in ast.walk(item):
                    if isinstance(sub, ast.Attribute):
                        if isinstance(sub.value, ast.Name) and sub.value.id in aliases:
                            deps.add(sub.attr)
                        elif _is_window_or_parent_call(sub.value):
                            deps.add(sub.attr)
                    elif (
                        isinstance(sub, ast.Call)
                        and isinstance(sub.func, ast.Name)
                        and sub.func.id == "getattr"
                        and len(sub.args) >= 2
                    ):
                        target, attr_name = sub.args[0], sub.args[1]
                        if (
                            isinstance(target, ast.Name)
                            and target.id in aliases
                            and isinstance(attr_name, ast.Constant)
                            and isinstance(attr_name.value, str)
                        ):
                            deps.add(attr_name.value)
            if deps:
                result.setdefault(py.name, {})[node.name] = sorted(deps)
    return result


@pytest.mark.unit
def test_panel_host_dependencies_match_baseline():
    derived = _scan_host_dependencies(_UI_DIR)
    assert derived == HOST_DEPENDENCY_BASELINE, (
        "面板对宿主属性的依赖偏离基线；如属有意重构，请同步更新 "
        "HOST_DEPENDENCY_BASELINE 与 mathlab/docs/UI_REFACTOR_BASELINE.md"
    )


@pytest.mark.unit
def test_ui_modules_do_not_import_main_window():
    """架构边界：除 main_window.py 自身外，UI 模块不得导入 main_window。"""
    offenders: list[str] = []
    for py in sorted(_UI_DIR.glob("*.py")):
        if py.name == "main_window.py":
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if module == "mathlab.ui.main_window" or (node.level > 0 and module == "main_window"):
                    offenders.append(f"{py.name}:{node.lineno}")
                elif module == "mathlab.ui" and any(alias.name == "main_window" for alias in node.names):
                    offenders.append(f"{py.name}:{node.lineno}")
                elif node.level > 0 and not module and any(alias.name == "main_window" for alias in node.names):
                    offenders.append(f"{py.name}:{node.lineno}")
            elif isinstance(node, ast.Import):
                if any(alias.name == "mathlab.ui.main_window" for alias in node.names):
                    offenders.append(f"{py.name}:{node.lineno}")
    assert offenders == [], f"UI 模块不得反向导入 main_window：{offenders}"


# ── 3. 三主题截图基线（真实 MainWindow 装配体）─────────────────────────────────


def _pixel_diff_ratio(img_a: QImage, img_b: QImage, step: int = 8) -> float:
    """抽样计算两张同尺寸 QImage 的像素差异比例（0.0 ~ 1.0）。"""
    assert img_a.size() == img_b.size()
    total = 0
    diff = 0
    for y in range(0, img_a.height(), step):
        for x in range(0, img_a.width(), step):
            total += 1
            if img_a.pixel(x, y) != img_b.pixel(x, y):
                diff += 1
    return diff / max(1, total)


def _unique_pixel_count(img: QImage, step: int = 12) -> int:
    """抽样统计截图中的不同像素色值数量，防止全黑/全白死图。"""
    colors = set()
    for y in range(0, img.height(), step):
        for x in range(0, img.width(), step):
            colors.add(img.pixel(x, y))
    return len(colors)


@pytest.mark.qt
def test_three_themes_render_real_shell_baseline(main_window, qtbot, qapp):
    """light / dark / sepia：真实外壳渲染非空、非纯色、两两差异显著且画布随主题刷新。"""
    import mathlab.utils.theme_manager as tm

    win = main_window
    win.resize(1280, 800)
    win.show()
    qtbot.waitUntil(lambda: win.isVisible(), timeout=3000)
    qtbot.wait(30)

    artifact_dir = _REPO_ROOT / "test-results" / "ui-baseline"
    artifact_dir.mkdir(parents=True, exist_ok=True)

    prev_theme = tm.get_current_theme()
    images: dict[str, QImage] = {}
    manifest: dict = {"window": {}, "themes": {}}
    try:
        for theme in ("light", "dark", "sepia"):
            assert tm.set_theme(theme) is True
            qtbot.wait(30)

            qss = qapp.styleSheet()
            assert "${" not in qss, f"{theme} 渲染后仍有未替换占位符"
            assert THEME_TOKENS[theme]["bg.base"] in qss, f"{theme} 的 bg.base 未注入 app styleSheet"

            canvas = win.central_widget
            assert canvas._theme_name == theme, f"{theme} 主题信号未到达画布"
            expected_bg = THEME_TOKENS[theme]["bg.canvas"].upper()
            actual_bg = canvas.scene_obj.backgroundBrush().color().name().upper()
            assert actual_bg == expected_bg, f"{theme} 画布背景未跟随主题: {actual_bg} ≠ {expected_bg}"

            pixmap = win.grab()
            assert not pixmap.isNull(), f"{theme} 截图为空"
            img = pixmap.toImage()
            assert img.width() >= 800 and img.height() >= 600, f"{theme} 截图尺寸异常: {img.width()}x{img.height()}"
            unique = _unique_pixel_count(img)
            assert unique >= 8, f"{theme} 渲染疑似纯色死图（unique={unique}）"
            images[theme] = img

            assert pixmap.save(str(artifact_dir / f"shell_{theme}.png"), "PNG")
            manifest["window"] = {"width": img.width(), "height": img.height()}
            manifest["themes"][theme] = {
                "unique_colors": unique,
                "bg_base": THEME_TOKENS[theme]["bg.base"],
                "artifact": f"shell_{theme}.png",
            }
    finally:
        tm.set_theme(prev_theme)
        tm._cached_theme = None

    diffs: dict[str, float] = {}
    for a, b in (("light", "dark"), ("light", "sepia"), ("dark", "sepia")):
        ratio = _pixel_diff_ratio(images[a], images[b], step=8)
        diffs[f"{a}_vs_{b}"] = round(ratio, 4)
        assert ratio > 0.15, f"主题 {a} 与 {b} 像素差异过小（{ratio:.2%}），主题链路可能失效"
    manifest["pairwise_diff_ratio"] = diffs
    (artifact_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
