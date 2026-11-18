"""守护模式：周期性判定在线状态并在未认证时自动登录。"""

from __future__ import annotations

import logging
import time
from typing import Callable

from . import banner, console
from .config import get_gateway, normalize_gateway
from .login import login
from .network import check_internet, gateway_reachable

logger = logging.getLogger(__name__)

InternetProbe = Callable[[str | None], bool]
GatewayProbe = Callable[[str], bool]
LoginFn = Callable[[str, str], tuple[bool, str]]
SleepFn = Callable[[float], None]


def daemon_loop(
    username: str,
    password: str,
    interval: int = 30,
    *,
    internet_probe: InternetProbe | None = None,
    gateway_probe: GatewayProbe | None = None,
    login_fn: LoginFn | None = None,
    sleep: SleepFn | None = None,
) -> None:
    """守护循环。

    判定顺序：

    1. 外网探测通过 → 在线，不重复登录；
    2. 网关不可达 → 物理断网，只等待；
    3. 网关可达但外网不通 → 被认证页拦截，触发登录。
    """
    safe_interval = max(1, int(interval))
    gateway = normalize_gateway(get_gateway())
    online_fn = internet_probe or check_internet
    portal_fn = gateway_probe or gateway_reachable
    auth_fn = login_fn or login
    nap = sleep or time.sleep
    online = False

    banner.print_banner(
        [f"  网关: {gateway}  |  守护模式启动，按 Ctrl+C 退出"]
    )

    try:
        while True:
            try:
                if online_fn(gateway):
                    online = True
                elif not portal_fn(gateway):
                    if online:
                        print("[!] 网络断开（认证网关不可达），等待恢复...")
                    online = False
                else:
                    if online:
                        print("[!] 网络断开，正在重新登录...")
                    online = False
                    print("[!] 外网不可用，正在登录...")
                    ok, message = auth_fn(username, password)
                    if ok:
                        online = True
                        print(f"  [{console.mark(True)}] 登录成功!")
                        logger.info("守护模式自动登录成功")
                    else:
                        print(f"  [{console.mark(False)}] {message}")
                        print("  [!] 将在下次检测时重试...")
                        logger.warning("守护模式自动登录失败: %s", message)
            except Exception:
                logger.exception("守护循环单次检测异常")
                online = False
            nap(safe_interval)
    except KeyboardInterrupt:
        print("\n守护模式已退出")
