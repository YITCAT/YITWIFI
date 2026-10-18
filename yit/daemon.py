"""
守护进程 —— 周期性网络检测与自动重连

开源社
"""

import logging
import time

from .config import get_gateway
from .login import login
from .network import check_connectivity

logger = logging.getLogger(__name__)


def daemon_loop(username: str, password: str, interval: int = 30) -> None:
    """守护循环：每隔 interval 秒检测连通性，断线自动重连。

    判定逻辑：
      - 公网 (8.8.8.8:80) 与认证网关 同时可达 → 在线
      - 任一不可达 → 离线
      - 从离线恢复为在线时触发自动登录
    """
    gateway = get_gateway()
    online = False

    print("=" * 44)
    print("   YIT 校园网自动登录 —— 开源社")
    print("=" * 44)
    print(f"   网关: {gateway}  |  守护模式启动，按 Ctrl+C 退出\n")

    try:
        while True:
            wan_reachable = check_connectivity("8.8.8.8", 80)
            portal_reachable = check_connectivity(gateway, 80)

            if wan_reachable and portal_reachable:
                if not online:
                    print("[!] 网络恢复，正在登录...")
                    ok, msg = login(username, password)
                    if ok:
                        online = True
                        print("  [✓] 登录成功!")
                        logger.info("守护模式自动登录成功")
                    else:
                        online = False
                        print(f"  [✗] {msg}")
                        print("  [!] 将在下次检测时重试...")
                        logger.warning("守护模式自动登录失败: %s", msg)
            else:
                if online:
                    print(
                        "[!] 网络断开 "
                        f"(公网={'✓' if wan_reachable else '✗'}, "
                        f"门户={'✓' if portal_reachable else '✗'})"
                    )
                online = False

            time.sleep(interval)

    except KeyboardInterrupt:
        print("\n守护模式已退出")