"""YIT 校园网自动登录 —— CLI 入口

开源社 (Kaiyuanshe) 开发
"""

import logging
import getpass

from yit import login, daemon_loop, load_credentials

if __name__ == "__main__":
    import argparse

    # 命令行参数定义
    parser = argparse.ArgumentParser(description="YIT 校园网自动登录 (Dr.COM)")
    parser.add_argument("-u", "--username", help="登录账号")
    parser.add_argument("-p", "--password", help="登录密码")
    parser.add_argument("-d", "--daemon", action="store_true", help="守护模式，断线自动重连")
    parser.add_argument("-i", "--interval", type=int, default=30, help="守护模式检测间隔/秒 (默认 30)")
    parser.add_argument("--debug", action="store_true", help="显示调试信息")
    args = parser.parse_args()

    # 日志：debug 模式显示详细信息，否则只显示警告以上
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    # 凭证获取：命令行 > 环境变量 > .env 文件 > 手动输入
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
        exit(1)

    # 根据模式运行
    if args.daemon:
        daemon_loop(username, password, args.interval)
    else:
        success = login(username, password)
        exit(0 if success else 1)