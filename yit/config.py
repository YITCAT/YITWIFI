"""配置与凭证加载。

规则集中在这里：调用方只依赖公开函数，不直接读取环境变量或 .env。
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_GATEWAY = "10.10.10.5"
_ENCODINGS = ("utf-8-sig", "gbk", "utf-16")
_USER_KEYS = ("YIT_USERNAME", "USERNAME")
_PASSWORD_KEYS = ("YIT_PASSWORD", "PASSWORD")


def _find_env_file() -> Path | None:
    """定位 .env：打包后取 exe 同级目录，开发时取项目根目录。"""
    if getattr(sys, "frozen", False):
        path = Path(sys.executable).resolve().parent / ".env"
    else:
        path = Path(__file__).resolve().parent.parent / ".env"
    logger.debug("查找 .env: %s", path)
    return path if path.is_file() else None


def _read_dotenv_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    for encoding in _ENCODINGS:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _parse_dotenv(path: Path | None) -> dict[str, str]:
    """解析 KEY=VALUE，忽略注释、空行与无效行，并去除成对引号。"""
    if path is None:
        return {}
    result: dict[str, str] = {}
    for line in _read_dotenv_text(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1].strip()
        if key:
            result[key] = value
    return result


def normalize_gateway(value: str | None) -> str:
    """把网关写法归一化为 host[:port]。

    ``http://10.10.10.5``、``10.10.10.5:8080/`` 都能正确处理。
    """
    text = (value or "").strip()
    if not text:
        return DEFAULT_GATEWAY
    lowered = text.lower()
    for scheme in ("https://", "http://"):
        if lowered.startswith(scheme):
            text = text[len(scheme):]
            break
    return text.rstrip("/") or DEFAULT_GATEWAY


def get_gateway() -> str:
    """网关优先级：YIT_GATEWAY 环境变量 > .env > 默认值。"""
    env_value = os.environ.get("YIT_GATEWAY")
    if env_value:
        return normalize_gateway(env_value)
    return normalize_gateway(_parse_dotenv(_find_env_file()).get("YIT_GATEWAY"))


def get_base_url() -> str:
    return f"http://{get_gateway()}"


def get_login_page_url() -> str:
    return f"{get_base_url()}/a79.htm"


def get_login_api_url() -> str:
    return f"{get_base_url()}/drcom/login"


def get_logout_url() -> str:
    return f"{get_base_url()}/drcom/logout"


def get_headers() -> dict[str, str]:
    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Referer": get_login_page_url(),
    }


def _first(config: dict[str, str], env_key: str, keys: tuple[str, ...]) -> str | None:
    env_value = os.environ.get(env_key)
    if env_value:
        return env_value.strip()
    for key in keys:
        if config.get(key):
            return config[key]
    return None


def load_credentials() -> tuple[str | None, str | None]:
    """凭证优先级：环境变量 > .env > 空。

    命令行参数由 :mod:`yit.cli` 在此之上覆盖。旧键 USERNAME/PASSWORD
    仅从 .env 兼容，避免与系统环境变量意外碰撞。
    """
    config = _parse_dotenv(_find_env_file())
    username = _first(config, "YIT_USERNAME", _USER_KEYS)
    password = _first(config, "YIT_PASSWORD", _PASSWORD_KEYS)
    logger.debug("凭证加载: user=%s, password=%s", bool(username), bool(password))
    return username, password
