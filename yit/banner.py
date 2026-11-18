"""终端标识与输出兼容层。

设计约束：

* 字形与 mooc 项目的 ``bootstrap.BANNER`` 完全一致：经典 FIGlet 风格 5 行标识；
* 只用 ASCII 可打印字符（空格、下划线、竖线、斜线、V），任何终端编码都不会乱码；
* 粗体单色，不用多色和额外装饰；
* 终端宽度不足时降级为单行文本，任何一行的可见宽度都不超过终端宽度；
* 颜色只在真实 TTY 且未被 NO_COLOR/TERM=dumb 禁用时启用；
* 关闭颜色后输出为纯文本，适合重定向、日志采集与自动化测试。
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from collections.abc import Sequence

__all__ = ["render", "print_banner", "strip_ansi", "visible_width"]

_RESET = "\033[0m"
_COLOR = "\033[1;90m"  # 粗体 + 中性灰，整块只启用一种样式
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
_WORD = "YITCAT"

# 与 D:/Agent_ProJect/mooc/moocpy/bootstrap.py 的 BANNER 逐字符一致。
# 原始字符串保留反斜杠，行首空格是字形的一部分，不能去掉。
_BANNER = r"""
 __   __  ___  _____   ____     _     _____
 \ \ / / |_ _||_   _| / ___|   / \   |_   _|
  \ V /   | |   | |  | |      / _ \    | |
   | |    | |   | |  | |___  / ___ \   | |
   |_|   |___|  |_|   \____|/_/   \_\  |_|
"""
_BANNER_LINES = _BANNER.strip("\n").splitlines()
_FULL_WIDTH = max(len(line) for line in _BANNER_LINES)


def strip_ansi(text: str) -> str:
    """移除 ANSI 颜色控制序列。"""
    return _ANSI_RE.sub("", text)


def visible_width(text: str) -> int:
    """返回文本在终端上占据的可见列数（不含控制序列）。"""
    return len(strip_ansi(text))


def _enable_windows_vt() -> None:
    """在 Windows 10+ 控制台启用虚拟终端序列，失败则静默降级。"""
    try:
        import ctypes

        kernel32 = getattr(ctypes, "windll", None)
        if kernel32 is None:
            return
        handle = kernel32.kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel32.kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass


def _color_enabled() -> bool:
    if os.environ.get("NO_COLOR") is not None:
        return False
    if os.environ.get("FORCE_COLOR", "") not in ("", "0"):
        return True
    if os.environ.get("TERM") == "dumb":
        return False
    stream = getattr(sys, "stdout", None)
    if stream is None or not hasattr(stream, "isatty") or not stream.isatty():
        return False
    if sys.platform == "win32":
        _enable_windows_vt()
    return True


def render(width: int | None = None, color: bool | None = None) -> str:
    """渲染 YITCAT 标识。

    ``width`` 为终端可见列数；省略时自动探测。宽度不足时降级为单行文本，
    保证输出不会换行错位。
    """
    columns = (
        shutil.get_terminal_size(fallback=(80, 24)).columns
        if width is None
        else width
    )
    columns = max(1, int(columns))
    use_color = _color_enabled() if color is None else bool(color)

    if columns < _FULL_WIDTH:
        text = _WORD[:columns] or "Y"
        return f"{_COLOR}{text}{_RESET}" if use_color else text

    return "\n".join(
        f"{_COLOR}{line}{_RESET}" if use_color else line
        for line in _BANNER_LINES
    )


def print_banner(
    extra_lines: Sequence[str] = (),
    *,
    stream=None,
    width: int | None = None,
    color: bool | None = None,
) -> None:
    """打印标识、附加信息行与一个空行。"""
    out = stream if stream is not None else sys.stdout
    print(render(width=width, color=color), file=out)
    for line in extra_lines:
        print(line, file=out)
    print(file=out)
