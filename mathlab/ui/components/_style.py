"""组件样式刷新辅助（P1 底座）。

仅负责在动态属性变化后重新 polish，让 QSS 的属性选择器生效；
组件样式一律写在 ``mathlab/ui/qss/60_components.qss``，不在 Python 侧设任何内联样式。
"""

from __future__ import annotations

from PySide6.QtWidgets import QWidget


def repolish(widget: QWidget) -> None:
    """重新应用控件样式并重绘（动态属性变更后调用）。"""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def set_dynamic_property(widget: QWidget, name: str, value) -> None:
    """设置动态属性并立即刷新样式（供 QSS ``[name="value"]`` 选择器消费）。"""
    widget.setProperty(name, value)
    repolish(widget)
