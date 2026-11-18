"""YIT 校园网自动登录核心包。"""

from .config import get_gateway, load_credentials
from .daemon import daemon_loop
from .login import login
from .network import check_connectivity, check_internet, get_local_ip

__version__ = "0.2.0"

__all__ = [
    "login",
    "daemon_loop",
    "load_credentials",
    "get_gateway",
    "get_local_ip",
    "check_connectivity",
    "check_internet",
    "__version__",
]
