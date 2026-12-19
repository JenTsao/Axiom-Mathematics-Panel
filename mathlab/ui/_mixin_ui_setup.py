"""UI 布局组装与面板切换 Mixin。

将 MainWindow 中与 UI 构建、Dock 面板创建和面板显隐切换
相关的方法提取到此模块，降低主窗口文件的体积与复杂度。
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QDockWidget, QTabWidget

from .ai_tools_panel import AIToolsPanel
from .algebra_panel import AlgebraPanel
from .algo_vis_panel import AlgoVisPanel
from .animations import fade_in, fade_out
from .canvas import GeometryCanvas
from .command_bar import CommandPalette
from .console import PythonConsole
from .function_explorer_panel import FunctionExplorerPanel
from .math_console import MathConsole
from .notebook_panel import NotebookPanel
from .properties_panel import PropertiesPanel

# Soft dependencies
try:
    from mathlab.core.jupyter_manager import JupyterManager
    from mathlab.ui.jupyter_panel import JupyterPanel
except ImportError:
    JupyterPanel = None
    JupyterManager = None

from mathlab.ui.session_state import restore_shell_session
from mathlab.ui.shell import disable_modern_shell, enable_modern_shell
from mathlab.utils.config_manager import get_config, update_config
from mathlab.utils.i18n_manager import t
from mathlab.utils.logger import get_logger

logger = get_logger(__name__)


class UISetupMixin:
    """MainWindow Mixin：UI 布局组装与面板切换。"""

    def setup_ui(self):
        self.central_tabs = QTabWidget()
        self.central_tabs.setObjectName("central_tabs")

        self.central_widget = GeometryCanvas(self)
        self.notebook = NotebookPanel(self)
        self.notebook.ai_explain_requested.connect(self.handle_ai_explain)

        try:
            from .geometry_panel import GeometryPanel

            self.geogebra_panel = GeometryPanel(self)
            if hasattr(self.geogebra_panel, "canvas"):
                self.geogebra_panel.canvas.ipc_client = self.ipc_client
        except ImportError:
            self.geogebra_panel = None

        # R-08：Tab 序调整为 画板 → Notebook → Mini GeoGebra → Jupyter（冷启动落在画板）
        self.central_tabs.addTab(self.central_widget, t("main_window.geometry_tools") or "Geometry Canvas")
        self.central_tabs.addTab(self.notebook, t("notebook.title") or "Interactive Notebook")
        if self.geogebra_panel:
            self.central_tabs.addTab(self.geogebra_panel, t("main_window.mini_geogebra"))

        # ── 🌌 JupyterLab 嵌入工作区 ────────────────────────────────────────────
        self._init_jupyter_tab()

        self.setCentralWidget(self.central_tabs)

    def _init_jupyter_tab(self):
        """在后台线程启动 JupyterLab，避免阻塞 UI 初始化"""
        self.jupyter_mgr = None
        self.jupyter_workspace = None

        if JupyterManager is None or JupyterPanel is None:
            logger.warning("JupyterManager / JupyterPanel 未能导入，Jupyter 标签页已跳过。")
            return

        try:
            self.jupyter_mgr = JupyterManager()
            # 创建面板（此时服务还未就绪，面板显示加载动画）
            self.jupyter_workspace = JupyterPanel(self.jupyter_mgr.url, self)
            self.central_tabs.addTab(self.jupyter_workspace, t("main_window.jupyter_workspace"))

            # 在后台线程启动服务，就绪后触发页面加载
            import threading

            def _start_and_load():
                success = self.jupyter_mgr.start(timeout=getattr(self.jupyter_mgr, "_default_timeout", 30))
                # 切回主线程执行 UI 操作（Qt 要求 UI 操作在主线程）
                from PySide6.QtCore import QMetaObject, Qt

                if success:
                    QMetaObject.invokeMethod(
                        self.jupyter_workspace,
                        "load_workspace",
                        Qt.ConnectionType.QueuedConnection,
                    )
                else:
                    # 启动失败，在主线程中安全地显示错误
                    def _show_error():
                        if hasattr(self.jupyter_workspace, "_card"):
                            self.jupyter_workspace._card.show_error(
                                t("errors.jupyter_start_failed").format(self.jupyter_mgr.port)
                            )

                    from PySide6.QtCore import QTimer

                    QTimer.singleShot(0, _show_error)

            t_jupyter = threading.Thread(target=_start_and_load, daemon=True, name="JupyterStartup")
            t_jupyter.start()
            logger.info("JupyterLab 后台启动线程已派发，端口：%s", self.jupyter_mgr.port)

        except Exception as exc:
            logger.warning("Jupyter 初始化失败（不影响其他功能）：%s", exc)

    def setup_docks(self):
        # R-14/UI-10：Dock 标题不再 .upper()；每个 Dock 必须 setObjectName
        # （restoreState / QSS 选择器 / 测试定位三者共同依赖，§10）
        self.algebra_panel = AlgebraPanel(self)
        self.algebra_panel.setObjectName("dockAlgebra")
        self.addDockWidget(Qt.LeftDockWidgetArea, self.algebra_panel)
        self.algebra_panel.setWindowTitle(t("algebra_panel.title"))

        self.properties_panel = PropertiesPanel(self)
        self.properties_panel.setObjectName("dockProperties")
        self.addDockWidget(Qt.RightDockWidgetArea, self.properties_panel)
        self.properties_panel.setWindowTitle(t("properties_panel.title"))

        self.console = PythonConsole(self)
        self.console.setObjectName("dockConsole")
        self.addDockWidget(Qt.BottomDockWidgetArea, self.console)
        self.console.setWindowTitle(t("console.title"))
        self.console.set_python_repl(self.python_repl)

        # ── 数学控制台（Octave / NumEngine 交互终端）────────────────────────────
        self.math_console = MathConsole(self)
        self.math_console.setObjectName("dockMathConsole")
        self.addDockWidget(Qt.BottomDockWidgetArea, self.math_console)
        # 与 Python Console 合并为 Tab（底部共享一个停靠区）
        self.tabifyDockWidget(self.console, self.math_console)
        # 默认显示 Python Console（让 math_console 在背景 Tab）
        self.console.raise_()

        # 函数探索器面板（重型面板，默认隐藏 — §5.3）
        self.function_explorer = FunctionExplorerPanel(self)
        self.function_explorer.setObjectName("dockFunctionExplorer")
        self.addDockWidget(Qt.LeftDockWidgetArea, self.function_explorer)
        self.function_explorer.setWindowTitle(t("function_explorer.title"))
        self.function_explorer.hide()  # 默认隐藏

        # R-15：算法可视化 / AI 工具默认可见（右侧 Tab 组）
        self.algo_vis_panel = AlgoVisPanel(self)
        self.algo_vis_panel.setObjectName("dockAlgoVis")
        self.addDockWidget(Qt.RightDockWidgetArea, self.algo_vis_panel)
        self.algo_vis_panel.setWindowTitle(t("algo_vis.title"))

        self.ai_tools_panel = AIToolsPanel(self)
        self.ai_tools_panel.setObjectName("dockAITools")
        self.addDockWidget(Qt.RightDockWidgetArea, self.ai_tools_panel)
        self.ai_tools_panel.setWindowTitle(t("ai_tools.title"))

        self.tabifyDockWidget(self.algo_vis_panel, self.ai_tools_panel)

        # ── 命令面板（悬浮层，必须在 setup_docks 结尾创建） ───────────────────────
        self.cmd_palette = CommandPalette(self.cmd_manager, self)

        # R-18：统一经 ShortcutRegistry 注册 Ctrl+Shift+P（带 WebEngine 焦点保护），
        # 释放 Ctrl+P 给标准打印/嵌入式页面，避免双绑与劫持
        registry = getattr(self, "shortcut_registry", None)
        if registry is not None:
            registry.register(
                "command_palette.show",
                "Ctrl+Shift+P",
                self._show_command_palette,
                description="Show Command Palette",
            )
        else:
            palette_shortcut = QShortcut(QKeySequence("Ctrl+Shift+P"), self)
            palette_shortcut.activated.connect(self._show_command_palette)

        # ── ✨ 信号接线：数学控制台 plot() 命令 → ECharts 渲染 ────────────────
        # math_console.bridge.signals 是 BridgeSignals(QObject)，
        # plot_requested 发射一个包含 x/y/type/title 的 dict。
        self.math_console.bridge.signals.plot_requested.connect(self.handle_console_plot)

    def _refresh_notebook_ui(self) -> None:
        # 暴力清空 UI 然后让其重新为空
        from mathlab.core.notebook import CellType

        layout = self.notebook.canvas_layout
        while layout.count() > 1:  # 结尾有弹簧
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.notebook.ui_cells.clear()
        # add_new_cell 接收 CellType 枚举（此前误传 NotebookCell 实例）
        self.notebook.add_new_cell(CellType.CODE)

    def show_toast(self, message: str, level: str = "info", duration_ms: int = 3200) -> None:
        """在主窗口右下角展示非模态 Toast 通知（R-16 / UI-14）。"""
        if not message:
            return
        mgr = getattr(self, "toast_manager", None)
        if mgr is None:
            from .toast import ToastManager

            mgr = ToastManager(self)
            self.toast_manager = mgr
        mgr.show_toast(message, level=level, duration_ms=duration_ms)

    def _toggle_widget(self, widget, visible: bool, raise_first: bool = False) -> None:
        """面板显隐 + 淡入淡出的统一实现（供各 toggle_* 包装调用）。

        ``raise_first=True`` 时先提到最前，用于后台 Tab / 右侧 dock 的面板。
        """
        if visible:
            widget.show()
            if raise_first:
                widget.raise_()
            fade_in(widget)
        else:
            fade_out(widget, callback=widget.hide)

    def toggle_algebra_panel(self, visible: bool) -> None:
        self._toggle_widget(self.algebra_panel, visible)

    def toggle_properties_panel(self, visible: bool) -> None:
        self._toggle_widget(self.properties_panel, visible)

    def toggle_console(self, visible: bool) -> None:
        self._toggle_widget(self.console, visible)

    def toggle_algo_vis_panel(self, visible: bool) -> None:
        self._toggle_widget(self.algo_vis_panel, visible, raise_first=True)

    def toggle_ai_tools_panel(self, visible: bool) -> None:
        self._toggle_widget(self.ai_tools_panel, visible, raise_first=True)

    def toggle_function_explorer(self, visible: bool) -> None:
        self._toggle_widget(self.function_explorer, visible, raise_first=True)

    def toggle_math_console(self, visible: bool) -> None:
        self._toggle_widget(self.math_console, visible, raise_first=True)

    def toggle_notebook_panel(self, visible: bool) -> None:
        self._toggle_widget(self.notebook, visible, raise_first=True)

    # ─────────────────────────────────────────────────────────────────────
    # P2 App Shell（现代外壳模式）
    # ─────────────────────────────────────────────────────────────────────
    def _init_ui_shell(self) -> None:
        """启动时按配置 ``ui_shell_mode`` 决定是否启用现代外壳（默认经典布局）。"""
        try:
            mode = get_config("ui_shell_mode", "classic")
            self.set_modern_shell(mode == "modern", persist=False)
        except Exception as e:
            logger.error("初始化 UI 外壳模式失败: %s", e, exc_info=True)

    def set_modern_shell(self, enabled: bool, persist: bool = True) -> bool:
        """在经典布局与现代 App Shell 之间切换；返回是否处于目标模式。"""
        enabled = bool(enabled)
        current = getattr(self, "shell", None) is not None
        if enabled == current:
            self._sync_shell_action(enabled)
            return True
        try:
            if enabled:
                ok = enable_modern_shell(self) is not None
            else:
                ok = disable_modern_shell(self)
        except Exception as e:
            logger.error("切换 UI 外壳模式失败: %s", e, exc_info=True)
            ok = False
        if not ok:
            self._sync_shell_action(current)
            return False
        if enabled:
            restore_shell_session(self)
        self._sync_shell_action(enabled)
        if persist:
            update_config({"ui_shell_mode": "modern" if enabled else "classic"})
        return True

    def _sync_shell_action(self, enabled: bool) -> None:
        """同步 View 菜单勾选态（不触发 triggered 信号）。"""
        action = getattr(self, "modern_shell_action", None)
        if action is not None and action.isChecked() != enabled:
            action.setChecked(enabled)

    # ─────────────────────────────────────────────────────────────────────
    # ECharts 图表串联棕函数
    # ─────────────────────────────────────────────────────────────────────
    def add_dynamic_panel(self, panel_name: str, widget, icon=None):
        """允许插件添加一个新的 UI 面板到主窗口侧边栏"""
        dock = QDockWidget(panel_name, self)
        dock.setObjectName(f"dock_dynamic_{panel_name}")
        dock.setWidget(widget)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        if hasattr(self, "ai_tools_panel"):
            self.tabifyDockWidget(self.ai_tools_panel, dock)
        if getattr(self, "shell", None) is not None:
            # P2：现代外壳激活时经典 Dock 区整体隐藏，新动态面板先不弹出
            dock.hide()
        else:
            dock.show()
        return dock
