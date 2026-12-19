#!/usr/bin/env python3
"""内部导入完整性检查（CI 守卫，见 ``.github/workflows/code-quality.yml``）。

纯 AST 扫描 ``mathlab/**/*.py``，不导入任何项目模块（零依赖），校验
``from mathlab... import ...`` 与 ``import mathlab...`` 指向的模块确实存在：

* 模块对应 ``<path>.py`` 或 ``<path>/__init__.py`` 之一即视为存在；
* 相对导入（``from .x import y``）由包结构自身保证，不在此检查；
* 语法错误同样计为失败。

用法::

    python mathlab/scripts/check_imports.py
    python mathlab/scripts/check_imports.py --report

退出码：0 全部通过；1 发现缺失模块或语法错误。
"""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):  # Windows GBK 控制台防假失败
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "mathlab"


def _iter_py_files():
    for path in sorted(SRC_DIR.rglob("*.py")):
        if "resources" in path.parts or "__pycache__" in path.parts:
            continue
        yield path


def _module_exists(module: str) -> bool:
    relative = Path(*module.split("."))
    return (REPO_ROOT / relative).with_suffix(".py").is_file() or (REPO_ROOT / relative / "__init__.py").is_file()


def check_internal_imports() -> tuple[list[str], list[str]]:
    """扫描全部内部导入。返回 ``(failures, reports)``。"""
    failures: list[str] = []
    reports: list[str] = []
    checked = 0
    file_count = 0

    for path in _iter_py_files():
        file_count += 1
        rel = path.relative_to(REPO_ROOT).as_posix()
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError as exc:
            failures.append(f"{rel}: 语法错误 - {exc}")
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.level:  # 相对导入
                    continue
                module = node.module or ""
                if not module.startswith("mathlab"):
                    continue
                checked += 1
                if not _module_exists(module):
                    failures.append(f"{rel}:{node.lineno}: 模块 {module} 不存在")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if not alias.name.startswith("mathlab"):
                        continue
                    checked += 1
                    if not _module_exists(alias.name):
                        failures.append(f"{rel}:{node.lineno}: 模块 {alias.name} 不存在")

    reports.append(f"扫描文件: {file_count} 个；内部导入: {checked} 处")
    return failures, reports


def main() -> int:
    parser = argparse.ArgumentParser(description="内部导入完整性检查")
    parser.add_argument("--report", action="store_true", help="输出检查报告")
    args = parser.parse_args()

    failures, reports = check_internal_imports()
    if args.report or failures:
        print("## 内部导入完整性报告\n")
        for line in reports:
            print(f"- {line}")
        print()
    if failures:
        print("[imports] FAIL")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("[imports] OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
