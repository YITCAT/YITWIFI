"""常量与凭证加载

开源社 (Kaiyuanshe) 开发
"""

import os
import sys
from pathlib import Path

# 默认校园网关（可通过 YIT_GATEWAY 环境变量或 .env 覆盖）
DEFAULT_GATEWAY = "10.10.10.5"


def _find_env_file():
    """定位 .env 文件

    - 开发模式：项目根目录
    - 编译 exe 模式：exe 同目录（PyInstaller 设置 sys.frozen）
    - 都不存在则返回 None
    """
    if getattr(sys, "frozen", False):
        # 编译后的 exe，.env 应该在 exe 旁边
        path = Path(sys.executable).parent / ".env"
    else:
        # 开发中，从 yit/config.py 向上两级到项目根
        path = Path(__file__).parent.parent / ".env"
    return path if path.exists() else None


def _parse_dotenv(path):
    """解析 .env 文件返回 dict"""
    if path is None:
        return {}
    creds = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            creds[k.strip()] = v.strip().strip("\"'")
    return creds


def get_gateway():
    """获取校园网关地址

    优先级：环境变量 YIT_GATEWAY > .env 文件 > 默认值
    """
    env_val = os.environ.get("YIT_GATEWAY")
    if env_val:
        return env_val
    creds = _parse_dotenv(_find_env_file())
    return creds.get("YIT_GATEWAY", DEFAULT_GATEWAY)


def get_base_url():
    """获取认证服务器完整 URL"""
    gw = get_gateway()
    return f"http://{gw}"


def get_login_page_url():
    """获取登录页面 URL"""
    return f"{get_base_url()}/a79.htm"


def get_login_api_url():
    """获取登录接口 URL"""
    return f"{get_base_url()}/drcom/login"


def get_logout_url():
    """获取登出接口 URL（清掉其他设备的会话）"""
    return f"{get_base_url()}/drcom/logout"


def get_headers():
    """获取请求头（含动态 Referer）"""
    page = get_login_page_url()
    return {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": page,
    }


def load_credentials():
    """加载凭证

    优先级：环境变量 YIT_USERNAME / YIT_PASSWORD > .env 文件

    注意：编译的 exe 不会内嵌 .env，请将 .env 放在 exe 同目录下。
    """
    creds = _parse_dotenv(_find_env_file())
    username = (
        creds.get("YIT_USERNAME") or creds.get("USERNAME")
        or os.environ.get("YIT_USERNAME")
    )
    password = (
        creds.get("YIT_PASSWORD") or creds.get("PASSWORD")
        or os.environ.get("YIT_PASSWORD")
    )
    return username, password