"""P2 App Shell 守护测试。

覆盖四块内容（对应 P2 App Shell 交付）：
1. 外壳组件：``ActivityBar`` / ``WorkspaceStack`` / ``TabbedPanel`` 三区 / ``AppShell``
   的导航、互斥、信号与无障碍基线；
2. 适配器：经典 Dock/Tab 布局 → 现代外壳的内容迁移、宿主属性不变性、
   切换回经典布局的完整还原（顺序 / 标题 / 显隐 / 内容）与重复切换；
3. 接线与会话：``ui_shell_mode`` 配置、``View`` 菜单切换动作、启动初始化、
   ``session_state`` v2 shell 键读写与 v1 回落、旧宿主 key 集合不扩张；
4. 样式与静态约束：``70_shell.qss`` 三主题选择器、外壳模块零内联样式/零硬编码色值。
"""

from __future__ import annotations

import re
import types
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QSettings, Qt, Signal
from PySide6.QtWidgets import (
    QDockWidget,
    QLabel,
    QMainWindow,
    QTabWidget,
    QWidget,
)

from mathlab.ui._mixin_ui_setup import UISetupMixin
from mathlab.ui.shell import (
    ActivityBar,
    AppShell,
    SidebarPanel,
    TabbedPanel,
    WorkspaceStack,
    capture_classic_snapshot,
    disable_modern_shell,
    enable_modern_shell,
    is_modern_shell_active,
)
from mathlab.ui.shell.adapters import _dock_content
from mathlab.utils.i18n_manager import t
from mathlab.utils.theme_manager import render_qss

_REPO_ROOT = Path(__file__).resolve().parents[3]
_UI_DIR = _REPO_ROOT / "mathlab" / "ui"
_SHELL_DIR = _UI_DIR / "shell"
_COLOR_HEX_RE = re.compile(r"#[0-9A-Fa-f]{6}\b")
_RGBA_RE = re.compile(r"\brgba?\(", re.IGNORECASE)


# ── 桩替身（隔离外部服务与重型面板）──────────────────────────────────────────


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


class _LightHost(QMainWindow, UISetupMixin):
    """轻量宿主：真实 QMainWindow + UISetupMixin 的切换方法，面板为 QLabel 桩。"""

    def __init__(self):
        super().__init__()
        self.central_tabs = QTabWidget()
        self.central_tabs.setObjectName("central_tabs")
        self.central_widget = QLabel("canvas", self)
        self.notebook = QLabel("notebook", self)
        self.geogebra_panel = QLabel("geogebra", self)
        self.jupyter_workspace = QLabel("jupyter", self)
        self.central_tabs.addTab(self.central_widget, t("main_window.geometry_tools"))
        self.central_tabs.addTab(self.notebook, t("notebook.title"))
        self.central_tabs.addTab(self.geogebra_panel, t("main_window.mini_geogebra"))
        self.central_tabs.addTab(self.jupyter_workspace, t("main_window.jupyter_workspace"))
        self.setCentralWidget(self.central_tabs)

        self._contents: dict[str, QWidget] = {}
        self.algebra_panel = self._add_dock(
            "algebra_panel", "dockAlgebra", "algebra_panel.title", Qt.LeftDockWidgetArea
        )
        self.properties_panel = self._add_dock(
            "properties_panel", "dockProperties", "properties_panel.title", Qt.RightDockWidgetArea
        )
        self.console = self._add_dock("console", "dockConsole", "console.title", Qt.BottomDockWidgetArea, shadow=True)
        self.math_console = self._add_dock(
            "math_console", "dockMathConsole", "math_console.title", Qt.BottomDockWidgetArea
        )
        self.function_explorer = self._add_dock(
            "function_explorer", "dockFunctionExplorer", "function_explorer.title", Qt.LeftDockWidgetArea
        )
        self.algo_vis_panel = self._add_dock(
            "algo_vis_panel", "dockAlgoVis", "algo_vis.title", Qt.RightDockWidgetArea, shadow=True
        )
        self.ai_tools_panel = self._add_dock(
            "ai_tools_panel", "dockAITools", "ai_tools.title", Qt.RightDockWidgetArea, shadow=True
        )
        self.tabifyDockWidget(self.console, self.math_console)
        self.console.raise_()
        self.tabifyDockWidget(self.algo_vis_panel, self.ai_tools_panel)
        self.function_explorer.hide()

    def _add_dock(self, attr, object_name, title_key, area, shadow=False):
        dock = QDockWidget(t(title_key), self)
        dock.setObjectName(object_name)
        content = QLabel(object_name, dock)
        dock.setWidget(content)
        self.addDockWidget(area, dock)
        setattr(self, attr, dock)
        if shadow:
            # 模拟 PythonConsole / AlgoVisPanel / AIToolsPanel 把 self.widget 赋成实例
            dock.widget = content
        self._contents[object_name] = content
        return dock


# ── 夹具 ─────────────────────────────────────────────────────────────────────


@pytest.fixture
def isolated_qsettings(tmp_path):
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path))
    yield
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "")


@pytest.fixture
def light_host(qtbot, isolated_qsettings):
    host = _LightHost()
    qtbot.addWidget(host)
    return host


@pytest.fixture
def main_window(qtbot, monkeypatch, isolated_qsettings):
    """真实 MainWindow 冷启动夹具（隔离 IPC / Jupyter / AutoSaver / 延迟初始化）。"""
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
    monkeypatch.setattr(ui_setup, "get_config", lambda key, default=None: default)
    writes: list[dict] = []
    monkeypatch.setattr(ui_setup, "update_config", lambda patch: writes.append(patch) or True)

    win = mw_mod.MainWindow()
    qtbot.addWidget(win)
    win._test_config_writes = writes
    yield win
    try:
        mw_mod.get_i18n().remove_language_change_listener(win._on_language_changed)
    except Exception:
        pass


# ── 1. 外壳组件 ──────────────────────────────────────────────────────────────


@pytest.mark.qt
def test_activity_bar_exclusive_navigation_and_signals(qtbot):
    bar = ActivityBar()
    qtbot.addWidget(bar)
    bar.show()
    qtbot.waitUntil(lambda: bar.isVisible(), timeout=3000)

    first = bar.add_item("canvas", "Canvas", tooltip="Geometry")
    second = bar.add_item("notebook", "Notebook")
    assert bar.keys() == ["canvas", "notebook"]
    assert bar.current_key() == "canvas"
    assert first.isChecked() and not second.isChecked()
    assert first.toolTip() == "Geometry"
    assert first.accessibleName() == "Geometry"
    assert second.accessibleName() == "Notebook"
    assert bar.button("missing") is None

    seen: list[str] = []
    bar.workspace_changed.connect(seen.append)
    qtbot.mouseClick(second, Qt.MouseButton.LeftButton)
    assert bar.current_key() == "notebook"
    assert seen == ["notebook"]
    assert second.isChecked() and not first.isChecked()

    # 点击当前项不重复发射
    qtbot.mouseClick(second, Qt.MouseButton.LeftButton)
    assert seen == ["notebook"]

    # 程序切换默认不发射，显式 emit=True 才发射
    assert bar.set_current("canvas") is True
    assert seen == ["notebook"]
    assert first.isChecked()
    assert bar.set_current("missing") is False
    assert bar.set_current("canvas", emit=True) is False

    bar.set_item_text("canvas", "Geometry", tooltip="Geometry Canvas")
    assert first.text() == "Geometry"
    assert first.toolTip() == "Geometry Canvas"
    assert first.accessibleName() == "Geometry Canvas"
    assert bar.count() == 2


@pytest.mark.qt
def test_workspace_stack_switch_emit_and_cleanup(qtbot):
    stack = WorkspaceStack()
    qtbot.addWidget(stack)
    a, b = QLabel("a"), QLabel("b")
    stack.add_workspace("canvas", a, title="Canvas")
    stack.add_workspace("notebook", b, title="Notebook")
    assert stack.keys() == ["canvas", "notebook"]
    assert stack.current_key() == "canvas"
    assert stack.currentWidget() is a
    assert a.accessibleName() == "Canvas"

    with pytest.raises(ValueError):
        stack.add_workspace("canvas", QLabel("dup"))

    seen: list[str] = []
    stack.current_workspace_changed.connect(seen.append)
    assert stack.set_current("missing") is False
    assert stack.set_current("notebook") is True
    assert stack.currentWidget() is b
    assert seen == []  # 程序切换默认静默
    assert stack.set_current("notebook") is False

    assert stack.set_current("canvas") is True
    assert stack.set_current("notebook", emit=True) is True
    assert seen == ["notebook"]
    assert stack.workspace("canvas") is a

    removed = stack.clear_workspaces()
    assert removed == [a, b]
    assert stack.keys() == []
    assert stack.current_key() is None
    assert stack.count() == 0


@pytest.mark.qt
def test_tabbed_panel_contract(qtbot):
    panel = TabbedPanel("mlTestRegion", "mlTestTabs")
    qtbot.addWidget(panel)
    assert panel.objectName() == "mlTestRegion"
    assert panel.tab_widget().objectName() == "mlTestTabs"
    assert panel.count() == 0

    panel.add_tab("algebra", "Algebra", QLabel("alg"))
    panel.add_tab("functions", "Functions", QLabel("fn"))
    assert panel.keys() == ["algebra", "functions"]
    assert panel.current_key() == "algebra"
    assert panel.tab_widget().tabText(0) == "Algebra"
    with pytest.raises(ValueError):
        panel.add_tab("algebra", "dup", QLabel("dup"))

    seen: list[str] = []
    panel.tab_changed.connect(seen.append)
    assert panel.set_current("missing") is False
    assert panel.set_current("functions") is True
    assert seen == []
    assert panel.set_current("algebra", emit=True) is True
    assert seen == ["algebra"]
    assert panel.set_current("algebra") is False

    panel.set_tab_title("functions", "Functions+")
    assert panel.tab_widget().tabText(1) == "Functions+"
    widgets = panel.clear_tabs()
    assert len(widgets) == 2
    assert panel.keys() == [] and panel.count() == 0
    assert panel.current_key() is None


@pytest.mark.qt
def test_sidebar_panel_uses_shell_object_names(qtbot):
    sidebar = SidebarPanel()
    qtbot.addWidget(sidebar)
    assert sidebar.objectName() == "mlShellSidebar"
    assert sidebar.tab_widget().objectName() == "mlShellSidebarTabs"


@pytest.mark.qt
def test_app_shell_regions_and_signal_forwarding(qtbot, monkeypatch):
    shell = AppShell()
    qtbot.addWidget(shell)
    assert shell.objectName() == "mlAppShell"
    assert shell.activity_bar.objectName() == "mlActivityBar"
    assert shell.workspace_stack.objectName() == "mlWorkspaceStack"
    assert shell.bottom_panel.objectName() == "mlShellBottom"
    assert shell.inspector.objectName() == "mlShellInspector"
    assert shell._horizontal_splitter.objectName() == "mlShellSplitter"
    assert shell._vertical_splitter.objectName() == "mlShellVerticalSplitter"

    canvas, notebook = QLabel("canvas"), QLabel("notebook")
    shell.add_workspace("canvas", "Canvas", canvas, title_key="main_window.geometry_tools")
    shell.add_workspace("notebook", "Notebook", notebook, title_key="notebook.title")
    shell.add_sidebar_tab("algebra", "Algebra", QLabel("alg"), title_key="algebra_panel.title")
    shell.add_inspector_tab("properties", "Properties", QLabel("prop"), title_key="properties_panel.title")
    shell.add_bottom_tab("python", "Python", QLabel("py"), title_key="console.title")

    assert shell.current_workspace() == "canvas"
    assert shell.activity_bar.current_key() == "canvas"
    assert shell.workspace_stack.workspace("notebook") is notebook

    seen: list[str] = []
    shell.workspace_changed.connect(seen.append)
    shell.activity_bar.button("notebook").click()
    assert shell.current_workspace() == "notebook"
    assert shell.activity_bar.current_key() == "notebook"
    assert seen == ["notebook"]

    assert shell.set_workspace("canvas") is True
    assert shell.activity_bar.current_key() == "canvas"
    assert shell.activity_bar.button("canvas").isChecked()

    import mathlab.ui.shell.app_shell as app_shell_mod

    monkeypatch.setattr(app_shell_mod, "t", lambda key: f"T:{key}")
    shell.retranslate_ui()
    assert shell.activity_bar.button("canvas").text() == "T:main_window.geometry_tools"
    assert shell.activity_bar.button("notebook").toolTip() == "T:notebook.title"
    assert shell.sidebar.tab_widget().tabText(0) == "T:algebra_panel.title"
    assert shell.inspector.tab_widget().tabText(0) == "T:properties_panel.title"
    assert shell.bottom_panel.tab_widget().tabText(0) == "T:console.title"

    shell.clear_contents()
    assert shell.workspace_stack.keys() == []
    assert shell.sidebar.keys() == [] and shell.inspector.keys() == [] and shell.bottom_panel.keys() == []


# ── 2. 适配器：经典 ↔ 现代外壳 ───────────────────────────────────────────────


@pytest.mark.qt
def test_enable_modern_shell_migrates_all_regions_and_keeps_bindings(light_host, qtbot):
    host = light_host
    host.show()
    qtbot.waitUntil(lambda: host.isVisible(), timeout=3000)

    original = {
        "algebra": host._contents["dockAlgebra"],
        "functions": host._contents["dockFunctionExplorer"],
        "properties": host._contents["dockProperties"],
        "algorithm": host._contents["dockAlgoVis"],
        "python": host._contents["dockConsole"],
        "math": host._contents["dockMathConsole"],
        "ai": host._contents["dockAITools"],
    }
    assert _dock_content(host.ai_tools_panel) is original["ai"]

    shell = enable_modern_shell(host)
    assert isinstance(shell, AppShell)
    assert host.shell is shell
    assert is_modern_shell_active(host) is True
    assert host.centralWidget() is shell
    assert host.central_tabs.count() == 0
    assert enable_modern_shell(host) is shell  # 幂等

    # 工作区：4 个中央 Tab + AI 面板内容
    assert shell.workspace_stack.keys() == ["canvas", "notebook", "geogebra", "jupyter", "ai"]
    assert shell.workspace_stack.workspace("canvas") is host.central_widget
    assert shell.workspace_stack.workspace("notebook") is host.notebook
    assert shell.workspace_stack.workspace("geogebra") is host.geogebra_panel
    assert shell.workspace_stack.workspace("jupyter") is host.jupyter_workspace
    assert shell.workspace_stack.workspace("ai") is original["ai"]
    assert shell.current_workspace() == "canvas"
    assert shell.activity_bar.keys() == ["canvas", "notebook", "geogebra", "jupyter", "ai"]
    expected_labels = [
        t("main_window.geometry_tools"),
        t("notebook.title"),
        t("main_window.mini_geogebra"),
        t("main_window.jupyter_workspace"),
        t("ai_tools.title"),
    ]
    assert [shell.activity_bar.button(k).text() for k in shell.activity_bar.keys()] == expected_labels

    # 三侧标签页
    assert shell.sidebar.keys() == ["algebra", "functions"]
    assert shell.sidebar.widget("algebra") is original["algebra"]
    assert shell.sidebar.widget("functions") is original["functions"]
    assert shell.inspector.keys() == ["properties", "algorithm"]
    assert shell.inspector.widget("properties") is original["properties"]
    assert shell.inspector.widget("algorithm") is original["algorithm"]
    assert shell.bottom_panel.keys() == ["python", "math"]
    assert shell.bottom_panel.widget("python") is original["python"]
    assert shell.bottom_panel.widget("math") is original["math"]

    tab_widget = shell.sidebar.tab_widget()
    assert tab_widget.tabText(0) == t("algebra_panel.title")
    assert shell.inspector.tab_widget().tabText(1) == t("algo_vis.title")
    assert shell.bottom_panel.tab_widget().tabText(0) == t("console.title")
    assert shell.bottom_panel.tab_widget().tabText(1) == t("math_console.title")

    # 经典 Dock 全部隐藏，但宿主属性引用不变
    for dock in host.findChildren(QDockWidget):
        assert dock.isHidden(), f"{dock.objectName()} 在现代外壳下仍可见"
    assert host.algebra_panel is not None and host.console is not None
    assert host.ai_tools_panel is not None and host.central_tabs is not None


@pytest.mark.qt
def test_disable_modern_shell_restores_classic_layout_and_allows_retoggle(light_host, qtbot):
    host = light_host
    host.show()
    qtbot.waitUntil(lambda: host.isVisible(), timeout=3000)

    tabs = host.central_tabs
    tabs.setCurrentIndex(2)
    # 制造与默认布局不同的显隐，验证切回后精确还原而非套默认值
    host.function_explorer.show()
    host.properties_panel.hide()
    old_order = [tabs.widget(i) for i in range(tabs.count())]
    old_titles = [tabs.tabText(i) for i in range(tabs.count())]
    old_index = tabs.currentIndex()
    old_dock_visible = {
        name: not dock.isHidden()
        for name, dock in (
            ("dockAlgebra", host.algebra_panel),
            ("dockProperties", host.properties_panel),
            ("dockConsole", host.console),
            ("dockMathConsole", host.math_console),
            ("dockFunctionExplorer", host.function_explorer),
            ("dockAlgoVis", host.algo_vis_panel),
            ("dockAITools", host.ai_tools_panel),
        )
    }
    expected_contents = dict(host._contents)

    snap = capture_classic_snapshot(host)
    assert [item.key for item in snap.central_tabs] == ["canvas", "notebook", "geogebra", "jupyter"]
    assert len(snap.docks) == 7

    shell = enable_modern_shell(host)
    assert shell is not None
    shell.set_workspace("notebook")

    assert disable_modern_shell(host) is True
    assert disable_modern_shell(host) is False  # 已还原，幂等返回 False
    assert host.shell is None
    assert is_modern_shell_active(host) is False
    assert host.centralWidget() is tabs
    assert tabs.count() == 4
    assert [tabs.widget(i) for i in range(tabs.count())] == old_order
    assert [tabs.tabText(i) for i in range(tabs.count())] == old_titles
    assert tabs.currentIndex() == old_index

    docks = {
        "dockAlgebra": host.algebra_panel,
        "dockProperties": host.properties_panel,
        "dockConsole": host.console,
        "dockMathConsole": host.math_console,
        "dockFunctionExplorer": host.function_explorer,
        "dockAlgoVis": host.algo_vis_panel,
        "dockAITools": host.ai_tools_panel,
    }
    for name, dock in docks.items():
        assert _dock_content(dock) is expected_contents[name], f"{name} 内容未还原"
        assert (not dock.isHidden()) == old_dock_visible[name], f"{name} 显隐未还原"

    # 再次切换现代外壳仍可正常工作（新 AppShell 实例）
    shell2 = enable_modern_shell(host)
    assert shell2 is not None and shell2 is not shell
    assert shell2.workspace_stack.keys() == ["canvas", "notebook", "geogebra", "jupyter", "ai"]
    assert shell2.sidebar.widget("algebra") is expected_contents["dockAlgebra"]
    assert disable_modern_shell(host) is True


@pytest.mark.qt
def test_modern_shell_with_real_ui_setup_panels(qtbot, monkeypatch, isolated_qsettings):
    """真实 UISetupMixin 装配的 7 Dock + 4 Tab 可迁入现代外壳并完整还原。"""
    import mathlab.ui._mixin_ui_setup as ui_setup

    monkeypatch.setattr(ui_setup, "JupyterManager", _StubJupyterManager)
    monkeypatch.setattr(ui_setup, "JupyterPanel", _StubJupyterPanel)

    class _RealHost(QMainWindow, UISetupMixin):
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

    host = _RealHost()
    qtbot.addWidget(host)
    host.setup_ui()
    host.setup_docks()

    # 真实面板存在 self.widget 遮蔽（PythonConsole / AlgoVisPanel / AIToolsPanel）
    ai_content = _dock_content(host.ai_tools_panel)
    assert ai_content is not None
    math_content = _dock_content(host.math_console)
    assert math_content is not None

    shell = enable_modern_shell(host)
    assert shell is not None
    assert shell.workspace_stack.workspace("ai") is ai_content
    assert shell.bottom_panel.widget("math") is math_content
    # 内容已迁出 dock，以 shell 侧持有为准
    assert shell.sidebar.widget("algebra") is not None
    assert shell.inspector.widget("algorithm") is not None

    assert disable_modern_shell(host) is True
    assert host.central_tabs.count() == 4
    assert _dock_content(host.ai_tools_panel) is ai_content
    assert _dock_content(host.math_console) is math_content
    assert _dock_content(host.console) is not None
    assert _dock_content(host.properties_panel) is not None


# ── 3. 接线与会话 ────────────────────────────────────────────────────────────


@pytest.mark.qt
def test_set_modern_shell_persists_config_and_syncs_action(light_host, monkeypatch, qtbot):
    from PySide6.QtGui import QAction

    import mathlab.ui._mixin_ui_setup as ui_setup

    host = light_host
    writes: list[dict] = []
    monkeypatch.setattr(ui_setup, "update_config", lambda patch: writes.append(patch) or True)
    action = QAction(t("view.modern_shell"), host)
    action.setCheckable(True)
    host.modern_shell_action = action

    assert host.set_modern_shell(True) is True
    assert host.shell is not None
    assert action.isChecked() is True
    assert writes == [{"ui_shell_mode": "modern"}]

    # 幂等调用不重复写配置
    assert host.set_modern_shell(True) is True
    assert writes == [{"ui_shell_mode": "modern"}]

    assert host.set_modern_shell(False) is True
    assert host.shell is None
    assert action.isChecked() is False
    assert writes[-1] == {"ui_shell_mode": "classic"}


@pytest.mark.qt
def test_init_ui_shell_honors_config_mode(light_host, monkeypatch):
    import mathlab.ui._mixin_ui_setup as ui_setup

    host = light_host
    monkeypatch.setattr(
        ui_setup,
        "get_config",
        lambda key, default=None: "modern" if key == "ui_shell_mode" else default,
    )
    host._init_ui_shell()
    assert is_modern_shell_active(host) is True


@pytest.mark.qt
def test_session_v2_shell_keys_and_v1_fallback(light_host, qtbot, isolated_qsettings):
    from mathlab.ui import session_state as ss

    assert ss.SCHEMA_VERSION == 2
    host = light_host
    host.show()
    qtbot.waitUntil(lambda: host.isVisible(), timeout=3000)

    # 经典布局：不写 shell 专属 key，原有 key 集合保持不变
    ss.save_session(host)
    settings = ss.make_settings()
    keys = set(settings.allKeys())
    for key in (
        ss.KEY_SCHEMA_VERSION,
        ss.KEY_GEOMETRY,
        ss.KEY_WINDOW_STATE,
        ss.KEY_LAST_TAB,
        ss.KEY_FIRST_RUN,
    ):
        assert key in keys, f"save_session 未写入 {key}"
    assert not any(k.startswith("shell/") for k in keys), "经典布局不应写 shell 专属会话键"
    assert ss.KEY_WHITE_PAPER not in keys

    # 旧 v1 会话：schema 不符回落默认布局
    settings.setValue(ss.KEY_SCHEMA_VERSION, 1)
    settings.sync()
    other = _LightHost()
    qtbot.addWidget(other)
    other.central_tabs.setCurrentIndex(2)
    assert ss.restore_session(other) is False
    assert other.central_tabs.currentIndex() == 0

    # 现代外壳：写入并恢复 shell 页签
    shell = enable_modern_shell(host)
    assert shell is not None
    shell.set_workspace("notebook")
    shell.sidebar.set_current("functions")
    shell.inspector.set_current("algorithm")
    shell.bottom_panel.set_current("math")
    ss.save_session(host)
    settings = ss.make_settings()
    assert settings.value(ss.KEY_SHELL_WORKSPACE, "", type=str) == "notebook"
    assert settings.value(ss.KEY_SHELL_SIDEBAR_TAB, "", type=str) == "functions"
    assert settings.value(ss.KEY_SHELL_INSPECTOR_TAB, "", type=str) == "algorithm"
    assert settings.value(ss.KEY_SHELL_BOTTOM_TAB, "", type=str) == "math"

    restarted = _LightHost()
    qtbot.addWidget(restarted)
    assert restarted.set_modern_shell(True, persist=False) is True
    restored_shell = restarted.shell
    assert restored_shell.workspace_stack.current_key() == "notebook"
    assert restored_shell.activity_bar.current_key() == "notebook"
    assert restored_shell.sidebar.current_key() == "functions"
    assert restored_shell.inspector.current_key() == "algorithm"
    assert restored_shell.bottom_panel.current_key() == "math"

    # 恢复默认布局：清空 QSettings 且 shell 页签回到首个
    ss.reset_session(restarted)
    assert restored_shell.workspace_stack.current_key() == "canvas"
    assert restored_shell.activity_bar.current_key() == "canvas"
    assert restored_shell.sidebar.current_key() == "algebra"
    assert restored_shell.inspector.current_key() == "properties"
    assert restored_shell.bottom_panel.current_key() == "python"
    # 现代外壳下恢复默认布局不得把经典 Dock 重新显示出来
    for dock in restarted.findChildren(QDockWidget):
        assert dock.isHidden()


@pytest.mark.qt
def test_view_menu_action_toggles_modern_shell_on_real_main_window(main_window, qtbot):
    win = main_window
    win.resize(1000, 700)
    win.show()
    qtbot.waitUntil(lambda: win.isVisible(), timeout=3000)

    action = win.modern_shell_action
    assert action in win.view_menu.actions()
    assert action.isCheckable()
    assert action.isChecked() is False
    assert action.text() == t("view.modern_shell")
    assert getattr(win, "shell", None) is None

    action.trigger()
    qtbot.waitUntil(lambda: getattr(win, "shell", None) is not None, timeout=3000)
    assert action.isChecked() is True
    assert win.centralWidget() is win.shell
    assert win.central_tabs.count() == 0
    shell = win.shell
    assert shell.workspace_stack.keys() == ["canvas", "notebook", "geogebra", "jupyter", "ai"]
    assert shell.sidebar.keys() == ["algebra", "functions"]
    assert shell.inspector.keys() == ["properties", "algorithm"]
    assert shell.bottom_panel.keys() == ["python", "math"]
    assert win._test_config_writes[-1] == {"ui_shell_mode": "modern"}

    # 现代外壳下刷新文案（central_tabs 为空）不得抛错，且 shell 标签跟随 i18n
    win.retranslate_ui()
    assert shell.activity_bar.button("canvas").text() == t("main_window.geometry_tools")
    assert shell.sidebar.tab_widget().tabText(0) == t("algebra_panel.title")

    action.trigger()
    qtbot.waitUntil(lambda: getattr(win, "shell", None) is None, timeout=3000)
    assert action.isChecked() is False
    assert win.centralWidget() is win.central_tabs
    assert win.central_tabs.count() == 4
    assert win.central_tabs.currentIndex() == 0
    assert win._test_config_writes[-1] == {"ui_shell_mode": "classic"}


# ── 4. 样式与静态约束 ─────────────────────────────────────────────────────────


@pytest.mark.unit
@pytest.mark.parametrize("theme", ["light", "dark", "sepia"])
def test_shell_qss_selectors_present_all_themes(theme):
    qss = render_qss(theme)
    for selector in (
        "QWidget#mlAppShell",
        "QFrame#mlActivityBar",
        "QToolButton#mlActivityButton",
        "QToolButton#mlActivityButton:checked",
        "QStackedWidget#mlWorkspaceStack",
        "QWidget#mlShellSidebar",
        "QWidget#mlShellInspector",
        "QWidget#mlShellBottom",
        "QTabWidget#mlShellSidebarTabs::pane",
        "QTabWidget#mlShellInspectorTabs::pane",
        "QTabWidget#mlShellBottomTabs::pane",
        "QSplitter#mlShellSplitter::handle:horizontal",
        "QSplitter#mlShellVerticalSplitter::handle:vertical",
    ):
        assert selector in qss, f"{theme} 缺少 shell 选择器 {selector}"


@pytest.mark.unit
def test_shell_modules_have_no_inline_style_or_raw_colors():
    files = sorted(_SHELL_DIR.rglob("*.py"))
    assert files, "ui/shell 目录为空"
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert ".setStyleSheet(" not in text, f"{path.name} 出现内联样式调用"
        assert not _COLOR_HEX_RE.findall(text), f"{path.name} 出现硬编码 HEX"
        assert not _RGBA_RE.findall(text), f"{path.name} 出现硬编码 rgba()"
