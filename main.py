"""YIT 校园网自动登录 —— CLI 入口

开源社 (Kaiyuanshe) 开发
"""

import sys
import logging
import getpass

from yit import login, daemon_loop, load_credentials

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="YIT 校园网自动登录 (Dr.COM)")
    parser.add_argument("-u", "--username", help="登录账号")
    parser.add_argument("-p", "--password", help="登录密码")
    parser.add_argument("-d", "--daemon", action="store_true", help="守护模式，断线自动重连")
    parser.add_argument("-i", "--interval", type=int, default=30, help="守护模式检测间隔/秒 (默认 30)")
    parser.add_argument("--debug", action="store_true", help="显示调试信息")

    args, _ = parser.parse_known_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    username = args.username
    password = args.password

    if not username or not password:
        eu, ep = load_credentials()
        username = username or eu
        password = password or ep

    if not username:
        username = input("账号: ").strip()
    if not password:
        password = getpass.getpass("密码: ")

    if not username or not password:
        print("[✗] 账号和密码不能为空")
        sys.exit(1)

    if args.daemon:
        daemon_loop(username, password, args.interval)
    else:
        print("=" * 44)
        print("   YIT 校园网自动登录 —— 开源社")
        print("=" * 44)
        ok, msg = login(username, password)
        if ok:
            print(f"  [✓] 登录成功!" if msg == "" else f"  [✓] 登录成功! seed 文件 → {msg}")
        else:
            print(f"  [✗] {msg}")
        sys.exit(0 if ok else 1)