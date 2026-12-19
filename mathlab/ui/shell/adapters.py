"""经典布局 ↔ P2 App Shell 适配层。

职责：把已有面板（QDockWidget 里的内容控件 + ``central_tabs`` 的 Tab 页）
重新归属到 App Shell 的五个区域；切回经典布局时按快照完整还原。

约定：
- 面板对象、信号与 ``MainWindow`` 上的宿主属性引用（``algebra_panel`` /
  ``console`` / ``central_widget`` …）全程保持不变，仅切换其可见宿主；
- ``central_tabs`` 与全部 ``QDockWidget`` 对象保留存活，切回经典布局时
  重新挂回内容并 ``restoreState()`` 恢复停靠布局；
- 适配过程不修改面板内部状态，也不新增面板间耦合。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import QByteArray
from PySide6.QtWidgets import QDockWidget, QMainWindow, QWidget

from mathlab.ui.session_state import DEFAULT_HIDDEN_DOCKS, DEFAULT_VISIBLE_DOCKS
from mathlab.utils.i18n_manager import t
from mathlab.utils.logger import get_logger

from .app_shell import AppShell

logger = get_logger(__name__)

# (shell 工作区 key, host 属性名, i18n 标题 key)
_CENTRAL_WORKSPACE_BINDINGS: tuple[tuple[str, str, str], ...] = (
    ("canvas", "central_widget", "main_window.geometry_tools"),
    ("notebook", "notebook", "notebook.title"),
    ("geogebra", "geogebra_panel", "main_window.mini_geogebra"),
    ("jupyter", "jupyter_workspace", "main_window.jupyter_workspace"),
)

# (目标区域, shell 页 key, host 属性名, i18n 标题 key)
_DOCK_BINDINGS: tuple[tuple[str, str, str, str], ...] = (
    ("sidebar", "algebra", "algebra_panel", "algebra_panel.title"),
    ("sidebar", "functions", "function_explorer", "function_explorer.title"),
    ("inspector", "properties", "properties_panel", "properties_panel.title"),
    ("inspector", "algorithm", "algo_vis_panel", "algo_vis.title"),
    ("bottom", "python", "console", "console.title"),
    ("bottom", "math", "math_console", "math_console.title"),
    ("workspace", "ai", "ai_tools_panel", "ai_tools.title"),
)


@dataclass
class CentralTabSnapshot:
    """经典中央 Tab 页快照。"""

    key: str
    widget: QWidget
    title: str
    title_key: str | None


@dataclass
class DockSnapshot:
    """经典 Dock 面板快照（内容控件 + 目标区域）。"""

    group: str
    key: str
    title_key: str
    dock: QDockWidget
    content: QWidget
    window_title: str = ""


@dataclass
class ClassicSnapshot:
    """进入现代外壳前的经典布局快照，用于切回时完整还原。"""

    window_state: QByteArray | None = None
    central_index: int = 0
    central_tabs: list[CentralTabSnapshot] = field(default_factory=list)
    docks: list[DockSnapshot] = field(default_factory=list)


def is_modern_shell_active(win: QMainWindow) -> bool:
    """当前窗口是否处于现代 App Shell 模式。"""
    return isinstance(getattr(win, "shell", None), AppShell)


def _dock_content(dock: QWidget) -> QWidget | None:
    """取 ``QDockWidget`` 的内容控件。

    部分面板（PythonConsole / AlgoVisPanel / AIToolsPanel）把 ``self.widget``
    赋成 QWidget 实例，遮蔽了 ``QDockWidget.widget()`` 方法，因此这里先判实例
    再判可调用。
    """
    attr = getattr(dock, "widget", None)
    if isinstance(attr, QWidget):
        return attr
    if callable(attr):
        content = attr()
        if isinstance(content, QWidget):
            return content
    return None


def _resolve_central_binding(win: QMainWindow, widget: QWidget, index: int) -> tuple[str, str | None]:
    for key, attr, title_key in _CENTRAL_WORKSPACE_BINDINGS:
        if getattr(win, attr, None) is widget:
            return key, title_key
    return f"tab_{index}", None


def capture_classic_snapshot(win: QMainWindow) -> ClassicSnapshot:
    """记录当前经典布局（窗口状态 / 中央 Tab 顺序 / Dock 内容控件）。"""
    tabs = win.central_tabs
    snapshot = ClassicSnapshot(
        window_state=win.saveState(),
        central_index=tabs.currentIndex(),
    )
    for index in range(tabs.count()):
        widget = tabs.widget(index)
        key, title_key = _resolve_central_binding(win, widget, index)
        snapshot.central_tabs.append(
            CentralTabSnapshot(
                key=key,
                widget=widget,
                title=tabs.tabText(index),
                title_key=title_key,
            )
        )
    for group, key, attr, title_key in _DOCK_BINDINGS:
        dock = getattr(win, attr, None)
        if not isinstance(dock, QDockWidget):
            continue
        content = _dock_content(dock)
        if content is None:
            continue
        snapshot.docks.append(
            DockSnapshot(
                group=group,
                key=key,
                title_key=title_key,
                dock=dock,
                content=content,
                window_title=dock.windowTitle(),
            )
        )
    return snapshot


def _populate_shell(shell: AppShell, snapshot: ClassicSnapshot) -> None:
    """把快照中的页面控件挂进 App Shell 的五个区域。"""
    for item in snapshot.central_tabs:
        shell.add_workspace(item.key, item.title, item.widget, title_key=item.title_key)

    for item in snapshot.docks:
        title = t(item.title_key) or item.window_title
        if item.group == "sidebar":
            shell.add_sidebar_tab(item.key, title, item.content, title_key=item.title_key)
        elif item.group == "inspector":
            shell.add_inspector_tab(item.key, title, item.content, title_key=item.title_key)
        elif item.group == "bottom":
            shell.add_bottom_tab(item.key, title, item.content, title_key=item.title_key)
        elif item.group == "workspace":
            shell.add_workspace(item.key, title, item.content, title_key=item.title_key)


def enable_modern_shell(win: QMainWindow) -> AppShell | None:
    """切换到现代 App Shell；已启用时幂等返回既有外壳，失败返回 None。"""
    existing = getattr(win, "shell", None)
    if existing is not None:
        return existing

    central_tabs = getattr(win, "central_tabs", None)
    if central_tabs is None:
        logger.warning("窗口缺少 central_tabs，无法启用现代外壳")
        return None

    try:
        snapshot = capture_classic_snapshot(win)
        shell = AppShell(win)
        _populate_shell(shell, snapshot)

        # 清掉经典中央 Tab 页（控件已迁入 shell，QTabWidget 保留供切回）
        while central_tabs.count():
            central_tabs.removeTab(0)

        # 经典 Dock 区域整体隐藏（含插件动态 Dock），避免与现代外壳并排抢占空间
        for dock in win.findChildren(QDockWidget):
            dock.hide()

        win.takeCentralWidget()
        win.setCentralWidget(shell)
        win.shell = shell
        shell.classic_snapshot = snapshot
        return shell
    except Exception as e:
        logger.error("启用现代外壳失败，保持经典布局: %s", e, exc_info=True)
        return None


def _ensure_visible_docks(docks: list[DockSnapshot]) -> None:
    """还原后若所有 Dock 仍被隐藏（常见于在 modern 模式保存的会话），回落默认显隐。"""
    if not docks:
        return
    if any(not item.dock.isHidden() for item in docks):
        return
    for item in docks:
        name = item.dock.objectName()
        if name in DEFAULT_VISIBLE_DOCKS:
            item.dock.show()
        elif name in DEFAULT_HIDDEN_DOCKS:
            item.dock.hide()


def disable_modern_shell(win: QMainWindow) -> bool:
    """从现代 App Shell 还原经典布局；未启用或状态不完整时返回 False。"""
    shell = getattr(win, "shell", None)
    if shell is None:
        return False

    snapshot = getattr(shell, "classic_snapshot", None)
    central_tabs = getattr(win, "central_tabs", None)
    if not isinstance(shell, AppShell) or snapshot is None or central_tabs is None:
        logger.warning("现代外壳状态不完整，跳过还原")
        return False

    try:
        shell.clear_contents()

        for item in snapshot.docks:
            item.dock.setWidget(item.content)

        for item in snapshot.central_tabs:
            title = t(item.title_key) if item.title_key else item.title
            central_tabs.addTab(item.widget, title)
        if 0 <= snapshot.central_index < central_tabs.count():
            central_tabs.setCurrentIndex(snapshot.central_index)

        win.takeCentralWidget()
        win.setCentralWidget(central_tabs)
        if snapshot.window_state is not None:
            win.restoreState(snapshot.window_state)
        _ensure_visible_docks(snapshot.docks)

        # 释放快照持有的面板 / Dock 引用，避免外壳销毁前仍被旧布局快照牵住
        shell.classic_snapshot = None
        win.shell = None
        shell.setParent(None)
        shell.deleteLater()
        return True
    except Exception as e:
        logger.error("还原经典布局失败: %s", e, exc_info=True)
        return False
