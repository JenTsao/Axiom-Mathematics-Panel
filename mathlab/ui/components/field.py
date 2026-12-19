"""表单字段组件（P1 底座）：可见标签 + 输入控件 + 辅助/错误文案。"""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QLineEdit, QVBoxLayout, QWidget

from ._style import set_dynamic_property


class Field(QWidget):
    """带标签与辅助文案的字段容器。

    - 标签通过 ``setBuddy`` 与输入控件关联（可访问性 / 快捷键聚焦）；
    - 错误态通过动态属性 ``state="error"`` 交给 QSS 着色，无内联样式。
    """

    def __init__(
        self,
        label: str,
        input_widget: QWidget | None = None,
        helper: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("mlField")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._label = QLabel(label, self)
        self._label.setObjectName("mlFieldLabel")
        layout.addWidget(self._label)

        self._input: QWidget = input_widget if input_widget is not None else QLineEdit(self)
        if self._input.accessibleName() == "":
            self._input.setAccessibleName(label)
        self._label.setBuddy(self._input)
        layout.addWidget(self._input)

        self._helper_label = QLabel(helper, self)
        self._helper_label.setObjectName("mlFieldHelper")
        self._helper_label.setWordWrap(True)
        self._helper_label.setProperty("state", "normal")
        self._helper_label.setVisible(bool(helper))
        layout.addWidget(self._helper_label)

    def input_widget(self) -> QWidget:
        return self._input

    def line_edit(self) -> QLineEdit | None:
        """当输入控件为 ``QLineEdit`` 时返回之，否则 None。"""
        return self._input if isinstance(self._input, QLineEdit) else None

    def label_widget(self) -> QLabel:
        return self._label

    def helper_text(self) -> str:
        return self._helper_label.text()

    def set_helper(self, text: str) -> None:
        """设置普通辅助文案（同时清除错误态）。"""
        self._helper_label.setText(text)
        self._helper_label.setVisible(bool(text))
        set_dynamic_property(self._helper_label, "state", "normal")

    def set_error(self, text: str) -> None:
        """设置错误文案（空字符串等价于清除错误）。"""
        self._helper_label.setText(text)
        self._helper_label.setVisible(bool(text))
        set_dynamic_property(self._helper_label, "state", "error" if text else "normal")

    def clear_error(self) -> None:
        self.set_helper("")
