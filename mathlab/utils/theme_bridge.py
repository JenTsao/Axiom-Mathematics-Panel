"""WebEngine 主题桥 — 把设计 token 生成为 CSS 变量与注入脚本（P1 底座）。

WebEngine 渲染的页面（Omni-Bar / Monaco / Jupyter / ECharts）此前各写各的硬编码色值，
与 Qt QSS 的 ``THEME_TOKENS`` 真源脱节。本模块从同一份 token 生成 ``--ml-*`` 形式的
CSS 自定义属性，页面只需 ``var(--ml-bg-base)`` 即可随三主题切换。

约束：
- 纯字符串生成，**禁止 import Qt / 任何 mathlab 内部业务模块**（仅依赖 theme_tokens），可独立单测；
- Qt 侧调用方负责把脚本交给 ``QWebEnginePage.runJavaScript``（见 ``mathlab/ui/web_theme.py``）；
- 注入脚本是幂等的：反复调用只更新同一个 ``<style id="__mathlab_theme_bridge__">``；
- 未知主题名回落到 ``dark``，与 ``get_tokens()`` 约定一致。

命名规则（``token_to_css_var``）：
- 颜色 token ``bg.base`` → ``--ml-bg-base``；``fg.onAccent`` → ``--ml-fg-onaccent``；
- 非颜色 token 同前缀：``radius.md`` → ``--ml-radius-md``、``space.2`` → ``--ml-space-2``、
  ``size.base`` → ``--ml-size-base``、``motion.fast`` → ``--ml-motion-fast``、
  ``icon.size.md`` → ``--ml-icon-size-md``；
- 阴影 ``ELEVATION_TOKENS[theme][level]`` → ``--ml-elevation-<level>``（CSS ``box-shadow`` 值）；
- 层级 ``ZINDEX_TOKENS[k]`` → ``--ml-zindex-<k>``。
"""

from __future__ import annotations

import json

from mathlab.utils.theme_tokens import (
    ELEVATION_TOKENS,
    FONT_TOKENS,
    ICON_TOKENS,
    MOTION_TOKENS,
    SHAPE_TOKENS,
    SPACE_TOKENS,
    THEME_TOKENS,
    ZINDEX_TOKENS,
)

STYLE_ELEMENT_ID = "__mathlab_theme_bridge__"
THEME_ATTR = "data-mathlab-theme"
THEME_EVENT = "mathlab-theme-changed"
THEME_HOOK = "__mathlabApplyTheme"

_DEFAULT_THEME = "dark"


def resolve_theme_name(theme_name: str | None) -> str:
    """把未知 / 空主题名回落到 ``dark``。"""
    if theme_name in THEME_TOKENS:
        return str(theme_name)
    return _DEFAULT_THEME


def token_to_css_var(key: str) -> str:
    """``bg.base`` → ``--ml-bg-base``（点号/下划线转连字符并小写）。"""
    return "--ml-" + key.replace(".", "-").replace("_", "-").lower()


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    raw = hex_color.lstrip("#")
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def _elevation_to_box_shadow(spec: dict) -> str:
    r, g, b = _hex_to_rgb(str(spec["color"]))
    alpha = round(int(spec["alpha"]) / 255.0, 3)
    return f"{int(spec['dx'])}px {int(spec['dy'])}px {int(spec['blur'])}px rgba({r}, {g}, {b}, {alpha})"


def css_variables(theme_name: str | None = None) -> dict[str, str]:
    """返回指定主题的全部 Web CSS 变量（变量名 → 值，不含分号）。

    Args:
        theme_name: ``light`` / ``dark`` / ``sepia``；未知值回落 ``dark``。

    Returns:
        ``{"--ml-bg-base": "#0F172A", ..., "--ml-elevation-md": "0px 4px ...", ...}``
    """
    theme = resolve_theme_name(theme_name)
    variables: dict[str, str] = {}

    for key, value in THEME_TOKENS[theme].items():
        variables[token_to_css_var(key)] = value
    for key, value in SHAPE_TOKENS.items():
        variables[token_to_css_var(key)] = f"{value}px"
    for key, value in SPACE_TOKENS.items():
        variables[token_to_css_var(key)] = f"{value}px"
    for key, value in FONT_TOKENS.items():
        variables[token_to_css_var(key)] = f"{value}px"
    for key, value in ICON_TOKENS.items():
        variables[token_to_css_var(key)] = f"{value}px"
    for key, value in MOTION_TOKENS.items():
        variables[token_to_css_var("motion." + key)] = f"{value}ms"
    for key, value in ZINDEX_TOKENS.items():
        variables[token_to_css_var("zindex." + key)] = str(value)
    for level, spec in ELEVATION_TOKENS[theme].items():
        variables[token_to_css_var("elevation." + level)] = _elevation_to_box_shadow(spec)

    return variables


def build_css_variables(theme_name: str | None = None) -> str:
    """生成 ``:root { --ml-...: ...; }`` 形式的 CSS 文本（按变量名排序保证稳定）。"""
    variables = css_variables(theme_name)
    lines = [":root {"]
    for name in sorted(variables):
        lines.append(f"  {name}: {variables[name]};")
    lines.append("}")
    return "\n".join(lines)


def build_theme_injection_script(theme_name: str | None = None) -> str:
    """生成幂等的 JS 注入脚本（供 ``QWebEnginePage.runJavaScript`` 直接执行）。

    脚本行为：
    1. 创建 / 更新 ``<style id="__mathlab_theme_bridge__">`` 写入 CSS 变量；
    2. 在 ``document.documentElement`` 上设置 ``data-mathlab-theme``；
    3. 派发 ``mathlab-theme-changed`` 自定义事件（detail.theme）；
    4. 若页面定义了 ``window.__mathlabApplyTheme`` 钩子（Monaco / ECharts），调用之。
    """
    theme = resolve_theme_name(theme_name)
    css_json = json.dumps(build_css_variables(theme), ensure_ascii=False)
    theme_json = json.dumps(theme)
    style_id_json = json.dumps(STYLE_ELEMENT_ID)
    attr_json = json.dumps(THEME_ATTR)
    event_json = json.dumps(THEME_EVENT)
    hook_json = json.dumps(THEME_HOOK)

    return (
        "(function () {\n"
        f"  var css = {css_json};\n"
        f"  var theme = {theme_json};\n"
        f"  var styleId = {style_id_json};\n"
        f"  var attr = {attr_json};\n"
        f"  var eventName = {event_json};\n"
        f"  var hookName = {hook_json};\n"
        "  var el = document.getElementById(styleId);\n"
        "  if (!el) {\n"
        '    el = document.createElement("style");\n'
        "    el.id = styleId;\n"
        "    (document.head || document.documentElement).appendChild(el);\n"
        "  }\n"
        "  el.textContent = css;\n"
        "  if (document.documentElement) {\n"
        "    document.documentElement.setAttribute(attr, theme);\n"
        "  }\n"
        "  try {\n"
        "    window.dispatchEvent(new CustomEvent(eventName, { detail: { theme: theme } }));\n"
        "  } catch (err) {}\n"
        "  try {\n"
        "    if (typeof window[hookName] === 'function') {\n"
        "      window[hookName](theme);\n"
        "    }\n"
        "  } catch (err) {}\n"
        "})();\n"
    )
