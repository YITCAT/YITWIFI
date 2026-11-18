"""命令行入口与运行时配置。"""

from __future__ import annotations

import argparse
import getpass
import logging
import sys
from pathlib import Path

from . import banner, console
from .config import get_gateway, load_credentials
from .daemon import daemon_loop
from .login import login
from .network import check_internet

LOG_DIR = Path.home() / ".yitwifi"


def setup_logging(debug: bool) -> None:
    """调试日志输出到控制台；常规日志只写文件。"""
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(logging.DEBUG if debug else logging.INFO)
    stream_handler.setFormatter(formatter)
    root.addHandler(stream_handler)

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(LOG_DIR / "app.log", encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)


def prompt_credentials(cli_user: str | None, cli_pass: str | None) -> tuple[str, str]:
    """按命令行 > 环境变量 > .env > 交互输入读取凭证。"""
    env_user, env_pass = load_credentials()
    username = cli_user or env_user
    password = cli_pass or env_pass
    if not username:
        username = input("账号: ").strip()
    if not password:
        password = getpass.getpass("密码: ")
    return username or "", password or ""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="YIT 校园网自动登录 (Dr.COM) —— 开源社",
    )
    parser.add_argument("-u", "--username", help="登录账号")
    parser.add_argument("-p", "--password", help="登录密码（建议使用环境变量）")
    parser.add_argument(
        "-d", "--daemon", action="store_true", help="守护模式，断线自动重连"
    )
    parser.add_argument(
        "-i",
        "--interval",
        type=int,
        default=30,
        help="守护模式检测间隔（秒），默认 30",
    )
    parser.add_argument("--debug", action="store_true", help="显示调试信息")
    return parser


def main() -> int:
    console.setup()
    parser = build_parser()
    args, _ = parser.parse_known_args()
    setup_logging(args.debug)

    if args.password:
        logging.getLogger(__name__).warning(
            "命令行传递密码会暴露在进程列表中，建议改用 YIT_PASSWORD 或 .env"
        )

    username, password = prompt_credentials(args.username, args.password)
    if not username or not password:
        print("[✗] 账号和密码不能为空")
        return 1

    if args.daemon:
        daemon_loop(username, password, args.interval)
        return 0

    gateway = get_gateway()
    banner.print_banner([f"  网关: {gateway}"])

    # 已登录时外网可直接访问，此时不要再次发起认证：登录流程会先发
    # 登出请求再重新认证，容易把当前会话踢掉并误报「无法连接认证服务器」。
    if check_internet(gateway):
        print(f"  [{console.mark(True)}] 已连接校园网，无需重复登录")
        return 0

    with console.spinner():
        ok, message = login(username, password)
    if ok:
        detail = f"seed 文件 → {message}" if message else ""
        print(f"  [{console.mark(True)}] 登录成功! {detail}")
        return 0
    print(f"  [{console.mark(False)}] {message}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
