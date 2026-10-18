"""命令行入口与运行时配置。"""

from __future__ import annotations

import argparse
import getpass
import logging
import sys
from pathlib import Path

from . import daemon_loop, get_gateway, load_credentials, login

LOG_DIR = Path.home() / ".yitwifi"


def setup_logging(debug: bool) -> None:
    """配置日志输出。

    调试模式下将日志输出到控制台；非调试模式仅保留 INFO 以上日志到文件。
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    console = logging.StreamHandler()
    console.setLevel(logging.DEBUG if debug else logging.INFO)
    console.setFormatter(formatter)
    root_logger.addHandler(console)

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(LOG_DIR / "app.log", encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)


def prompt_credentials(cli_user: str | None, cli_pass: str | None) -> tuple[str, str]:
    """从命令行、环境变量和 .env 中按优先级读取账号密码。"""
    username = cli_user
    password = cli_pass

    if not username or not password:
        env_user, env_pass = load_credentials()
        username = username or env_user
        password = password or env_pass

    if not username:
        username = input("账号: ").strip()
    if not password:
        password = getpass.getpass("密码: ")

    return username or "", password or ""


def build_parser() -> argparse.ArgumentParser:
    """创建程序参数解析器。"""
    parser = argparse.ArgumentParser(
        description="YIT 校园网自动登录 (Dr.COM) —— 开源社",
    )
    parser.add_argument("-u", "--username", help="登录账号")
    parser.add_argument("-p", "--password", help="登录密码")
    parser.add_argument(
        "-d",
        "--daemon",
        action="store_true",
        help="守护模式，断线自动重连",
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
    """程序主入口。返回 0 表示成功，非 0 表示失败。"""
    parser = build_parser()
    args, _ = parser.parse_known_args()

    setup_logging(args.debug)
    username, password = prompt_credentials(args.username, args.password)

    if not username or not password:
        print("[✗] 账号和密码不能为空")
        return 1

    if args.daemon:
        daemon_loop(username, password, args.interval)
        return 0

    print("=" * 44)
    print("   YIT 校园网自动登录 —— 开源社")
    print("=" * 44)
    print(f"   网关: {get_gateway()}")

    ok, msg = login(username, password)
    if ok:
        detail = f"seed 文件 → {msg}" if msg else ""
        print(f"  [✓] 登录成功! {detail}")
        return 0

    print(f"  [✗] {msg}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
