"""守护模式：定时检测网络，断线自动重连

开源社 (Kaiyuanshe) 开发
"""

import time

from .network import check_connectivity
from .login import login


def daemon_loop(username, password, interval=30):
    """守护循环：每隔 interval 秒检测公网 + 认证门户连通性

    公网 (8.8.8.8:80) 和认证门户 (10.10.10.5:80) 同时可达 → 在线
    任一不可达 → 判定断网，标记离线并等待下次检测后重连
    """
    online = False
    print("守护模式启动，按 Ctrl+C 退出\n")
    try:
        while True:
            # 分别检测公网与认证门户的可达性
            wan = check_connectivity("8.8.8.8", 80)
            portal = check_connectivity("10.10.10.5", 80)

            if wan and portal:
                # 网络恢复，且之前处于离线状态 → 自动重连
                if not online:
                    print("[!] 检测到断网，重新登录...")
                    online = login(username, password)
            else:
                # 首次检测到断网时输出提示
                if online:
                    print(f"[!] 网络断开 (公网={'✓' if wan else '✗'}, 门户={'✓' if portal else '✗'})")
                online = False

            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n守护模式已退出")