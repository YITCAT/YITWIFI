"""
Dr.COM 认证服务器配置与凭证加载

开源社
"""

import logging
import os
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_GATEWAY = "10.10.10.5"


def _find_env_file() -> Path | None:
    """定位 .env 文件路径。

    按运行模式查找：
      - PyInstaller 打包后：exe 同级目录
      - 开发模式：项目根目录
    """
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).parent
        path = exe_dir / ".env"
        logger.debug("exe 目录: %s", exe_dir)
    else:
        path = Path(__file__).parent.parent / ".env"
        logger.debug("项目根目录: %s", path.parent)

    logger.debug("查找 .env: %s  →  %s", path, "存在" if path.exists() else "不存在")
    return path if path.exists() else None


def _parse_dotenv(path: Path | None) -> dict[str, str]:
    """解析 .env 文件为键值对，忽略注释行与空行。"""
    if path is None:
        return {}

    credentials: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        credentials[key.strip()] = value.strip().strip("\"'")
    return credentials


def get_gateway() -> str:
    """获取校园网关地址。

    优先级：环境变量 YIT_GATEWAY > .env 配置 > 默认值。
    """
    env_val = os.environ.get("YIT_GATEWAY")
    if env_val:
        return env_val

    credentials = _parse_dotenv(_find_env_file())
    return credentials.get("YIT_GATEWAY", DEFAULT_GATEWAY)


def get_base_url() -> str:
    """构建认证服务器基础 URL。"""
    return f"http://{get_gateway()}"


def get_login_page_url() -> str:
    """登录页面 URL。"""
    return f"{get_base_url()}/a79.htm"


def get_login_api_url() -> str:
    """登录接口 URL (JSONP 回调)。"""
    return f"{get_base_url()}/drcom/login"


def get_logout_url() -> str:
    """登出接口 URL，用于清除已有会话。"""
    return f"{get_base_url()}/drcom/logout"


def get_headers() -> dict[str, str]:
    """构建 HTTP 请求头，包含动态 Referer。"""
    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Referer": get_login_page_url(),
    }


def load_credentials() -> tuple[str | None, str | None]:
    """加载登录凭证。

    优先级：命令行参数 > 环境变量 > .env 配置。
    永远不会将凭证嵌入编译产物中。
    """
    credentials = _parse_dotenv(_find_env_file())
    logger.debug(".env 加载结果: %s", "有凭证" if credentials else "未找到 .env")

    username = (
        credentials.get("YIT_USERNAME")
        or credentials.get("USERNAME")
        or os.environ.get("YIT_USERNAME")
    )
    password = (
        credentials.get("YIT_PASSWORD")
        or credentials.get("PASSWORD")
        or os.environ.get("YIT_PASSWORD")
    )

    logger.debug("最终凭证: 账号=%s, 密码=%s", bool(username), bool(password))
    return username, password