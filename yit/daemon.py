"""守护模式：定时检测网络，断线自动重连

开源社 (Kaiyuanshe) 开发
"""

import time

from .network import check_connectivity
from .login import login
from .config import get_gateway


def daemon_loop(username, password, interval=30):
    """守护循环：每隔 interval 秒检测连通性，断线自动重连

    公网 + 认证门户同时可达 → 视为在线
    任一不可达 → 判定断网，下次检测到恢复时自动登录
    """
    gateway = get_gateway()
    online = False
    print("=" * 44)
    print("   YIT 校园网自动登录 —— 开源社")
    print("=" * 44)
    print(f"网关: {gateway}  |  守护模式启动，按 Ctrl+C 退出\n")

    try:
        while True:
            wan = check_connectivity("8.8.8.8", 80)
            portal = check_connectivity(gateway, 80)

            if wan and portal:
                if not online:
                    print("[!] 网络恢复，正在登录...")
                    ok, msg = login(username, password)
                    if ok:
                        online = True
                        print(f"  [✓] 登录成功!")
                    else:
                        online = False
                        print(f"  [✗] {msg}")
                        print("  [!] 将在下次检测时重试...")
            else:
                if online:
                    print(f"[!] 网络断开 (公网={'✓' if wan else '✗'}, 门户={'✓' if portal else '✗'})")
                online = False

            time.sleep(interval)

    except KeyboardInterrupt:
        print("\n守护模式已退出")