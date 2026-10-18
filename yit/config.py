"""常量与凭证加载

开源社 (Kaiyuanshe) 开发
"""

import os
from pathlib import Path

# Dr.COM 认证服务器地址
BASE_URL = "http://10.10.10.5"
LOGIN_PAGE = f"{BASE_URL}/a79.htm"     # 登录页面（提取动态参数）
LOGIN_API = f"{BASE_URL}/drcom/login"  # 登录接口

# 请求头，模拟浏览器
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": LOGIN_PAGE,
}


def load_credentials():
    """加载凭证，优先级：环境变量 > .env 文件"""
    env_path = Path(__file__).parent.parent / ".env"
    creds = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                creds[k.strip()] = v.strip().strip("\"'")

    # 支持 YIT_USERNAME / USERNAME 两种键名
    username = (
        creds.get("YIT_USERNAME") or creds.get("USERNAME")
        or os.environ.get("YIT_USERNAME")
    )
    password = (
        creds.get("YIT_PASSWORD") or creds.get("PASSWORD")
        or os.environ.get("YIT_PASSWORD")
    )
    return username, password