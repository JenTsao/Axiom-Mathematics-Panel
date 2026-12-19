"""Qt 侧 WebEngine 主题桥接小工具（P1 底座）。

把 ``mathlab.utils.theme_bridge`` 生成的脚本 / CSS 推送给 ``QWebEnginePage``。
本模块只依赖 ``runJavaScript(str)`` 鸭子接口，方便单测用假 page 直接验证；
不 import QtWebEngine，避免在无 WebEngine 环境导入失败。

注意：``check_ui_style.py`` 会对 ``mathlab/ui/**.py`` 统计颜色字面量，
因此本文件不写任何颜色字面量（全部由 theme_bridge / QSS 提供）。
"""

from __future__ import annotations

import json

from mathlab.utils.theme_bridge import build_theme_injection_script
from mathlab.utils.theme_manager import get_current_theme


def push_theme_to_page(page, theme_name: str | None = None) -> bool:
    """向页面注入主题 CSS 变量与钩子调用脚本。

    Args:
        page: 具备 ``runJavaScript(str)`` 方法的对象（通常是 ``QWebEnginePage``）。
        theme_name: 主题键；None 时取 ``get_current_theme()``。

    Returns:
        是否成功提交脚本；page 为 None 或无 ``runJavaScript`` 时返回 False。
    """
    if page is None:
        return False
    run_js = getattr(page, "runJavaScript", None)
    if not callable(run_js):
        return False
    run_js(build_theme_injection_script(theme_name or get_current_theme()))
    return True


def inject_css_to_page(page, css: str, style_id: str) -> bool:
    """向页面注入 / 更新一个具名 ``<style>`` 元素（幂等；仅结构 CSS 用）。

    Args:
        page: 具备 ``runJavaScript(str)`` 方法的对象。
        css: 样式文本（应通过 ``var(--ml-*)`` 引用主题变量，不写死颜色）。
        style_id: style 元素 id；重复调用只更新同一元素。

    Returns:
        是否成功提交脚本。
    """
    if page is None:
        return False
    run_js = getattr(page, "runJavaScript", None)
    if not callable(run_js):
        return False
    css_json = json.dumps(css, ensure_ascii=False)
    style_id_json = json.dumps(style_id)
    script = (
        "(function () {\n"
        f"  var css = {css_json};\n"
        f"  var styleId = {style_id_json};\n"
        "  var el = document.getElementById(styleId);\n"
        "  if (!el) {\n"
        '    el = document.createElement("style");\n'
        "    el.id = styleId;\n"
        "    (document.head || document.documentElement).appendChild(el);\n"
        "  }\n"
        "  el.textContent = css;\n"
        "})();\n"
    )
    run_js(script)
    return True
