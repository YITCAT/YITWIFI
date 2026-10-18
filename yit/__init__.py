"""YIT 校园网自动登录 —— 核心模块包

开源社 (Kaiyuanshe) 开发
"""

from .login import login
from .daemon import daemon_loop
from .config import load_credentials, get_gateway
from .network import get_local_ip, check_connectivity