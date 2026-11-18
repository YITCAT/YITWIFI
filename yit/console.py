"""控制台兼容层：编码回退、状态标记与等待动画。"""

from __future__ import annotations

import sys
import threading
from types import TracebackType
from typing import IO

_GOOD, _BAD = "✓", "✗"
_ASCII_GOOD, _ASCII_BAD = "OK", "X"


def setup() -> None:
    """无法编码的字符用替代符输出，避免窄编码控制台崩溃。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(errors="replace")
        except (ValueError, OSError):
            pass


def _encodable(text: str) -> bool:
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    try:
        text.encode(encoding)
    except (UnicodeEncodeError, LookupError):
        return False
    return True


def mark(ok: bool) -> str:
    """当前编码不支持 Unicode 符号时回退为 ASCII。"""
    if _encodable(_GOOD if ok else _BAD):
        return _GOOD if ok else _BAD
    return _ASCII_GOOD if ok else _ASCII_BAD


class spinner:
    """仅在 TTY 下显示等待动画；重定向输出时完全静默。"""

    def __init__(
        self,
        text: str = "  正在连接校园网",
        *,
        stream: IO[str] | None = None,
        delay: float = 0.25,
    ) -> None:
        self.text = text
        self.stream = stream if stream is not None else sys.stdout
        self.delay = delay
        self._stop: threading.Event | None = None
        self._thread: threading.Thread | None = None
        self._active = False

    def __enter__(self) -> "spinner":
        if not getattr(self.stream, "isatty", lambda: False)():
            return self
        self._stop = threading.Event()
        self._active = True

        def tick() -> None:
            frame = 0
            while self._stop is not None and not self._stop.is_set():
                frame = (frame + 1) % 4
                print(
                    f"\r{self.text}{'.' * frame:<4}",
                    end="",
                    flush=True,
                    file=self.stream,
                )
                self._stop.wait(self.delay)

        self._thread = threading.Thread(target=tick, daemon=True)
        self._thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool:
        if not self._active:
            return False
        if self._stop is not None:
            self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1)
        blank = " " * (len(self.text) + 4)
        print(f"\r{blank}\r", end="", flush=True, file=self.stream)
        self._active = False
        return False
