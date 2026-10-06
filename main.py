import re
import os
import time
import socket
import getpass
import logging
import requests

logger = logging.getLogger(__name__)

BASE_URL = "http://10.10.10.5"
LOGIN_PAGE = f"{BASE_URL}/a79.htm"
LOGIN_API = f"{BASE_URL}/drcom/login"

HEADERS = {
    "accept": "*/*",
    "accept-encoding": "gzip, deflate",
    "accept-language": "zh-CN,zh;q=0.9,ru;q=0.8,en;q=0.7",
    "connection": "keep-alive",
    "host": "10.10.10.5",
    "referer": LOGIN_PAGE,
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36",
}


def get_local_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "172.26.129.57"


def check_connectivity(timeout=3):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(timeout)
            s.connect(("8.8.8.8", 80))
            return True
    except Exception:
        return False


def check_portal_connectivity(timeout=3):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            result = s.connect_ex(("10.10.10.5", 80))
            return result == 0
    except Exception:
        return False


def fetch_login_params(session):
    logger.info("正在访问登录页面获取动态参数...")
    try:
        resp = session.get(LOGIN_PAGE, headers=HEADERS, timeout=10)
        resp.encoding = "utf-8"
        html = resp.text

        params = {}

        patterns = {
            "rcn": r'name="rcn"\s+value="([^"]*)"',
            "program_index": r'name="program_index"\s+value="([^"]*)"',
            "page_index": r'name="page_index"\s+value="([^"]*)"',
            "jsVersion": r'name="jsVersion"\s+value="([^"]*)"',
            "v": r'name="v"\s+value="([^"]*)"',
            "v4ip": r'name="v4ip"\s+value="([^"]*)"',
        }

        for key, pattern in patterns.items():
            match = re.search(pattern, html, re.IGNORECASE)
            if match:
                params[key] = match.group(1)
                logger.debug("  %s = %s", key, params[key])

        logger.info("成功获取 %d 个动态参数", len(params))
        return params

    except KeyboardInterrupt:
        logger.info("用户中断操作")
        raise
    except requests.RequestException as e:
        logger.error("获取登录页面失败: %s", e)
        return {}


def login(username, password):
    logger.info("=" * 50)
    logger.info("  YIT 校园网自动登录脚本 (Dr.COM)")
    logger.info("=" * 50)

    local_ip = get_local_ip()
    logger.info("本机 IP: %s", local_ip)

    session = requests.Session()
    session.headers.update(HEADERS)

    params = fetch_login_params(session)

    login_params = {
        "callback": "dr1005",
        "DDDDD": username,
        "upass": password,
        "0MKKey": "123456",
        "R1": "0",
        "R2": "",
        "R3": "0",
        "R6": "0",
        "para": "00",
        "v4ip": params.get("v4ip", local_ip),
        "v6ip": "",
        "captcha": "",
        "terminal_type": "1",
        "lang": "zh-cn",
        "login_t": "0",
        "js_status": "0",
        "is_page": "1",
        "is_page_new": "2025",
        "rcn": params.get("rcn", "nbCAJ7Kr"),
        "program_index": params.get("program_index", "l5WrUG1761298833"),
        "page_index": params.get("page_index", "1ZWET41761298851"),
        "jsVersion": params.get("jsVersion", "4.2.2"),
        "v": params.get("v", "4849"),
    }

    logger.info("正在登录 (账号: %s)...", username)

    try:
        resp = session.get(LOGIN_API, params=login_params, headers=HEADERS, timeout=15)
        resp.encoding = "utf-8"
        body = resp.text

        logger.debug("服务器响应: %s", body[:200])

        if '"error":"ok"' in body or '"error":ok' in body or '"result":1' in body:
            logger.info("登录成功!")
            return True

        if '"error":' in body:
            try:
                error_match = re.search(r'"error"\s*:\s*"?([^",}]+)"?', body)
                if error_match:
                    logger.error("登录失败: %s", error_match.group(1))
                else:
                    logger.error("登录失败: %s", body[:300])
            except Exception:
                logger.error("登录失败: %s", body[:300])
        else:
            if "ok" in body.lower() or "success" in body.lower():
                logger.info("登录成功!")
                return True
            logger.error("无法解析响应: %s", body[:300])

        return False

    except KeyboardInterrupt:
        logger.info("用户中断操作")
        raise
    except requests.ConnectionError:
        logger.error("无法连接到认证服务器 (10.10.10.5)")
        logger.error("请确认您已连接到校园网")
        return False
    except requests.RequestException as e:
        logger.error("请求异常: %s", e)
        return False


def load_dotenv(path=".env"):
    data = {}
    if not os.path.isfile(path):
        logger.debug("未找到 .env 文件: %s", path)
        return data
    logger.debug("加载 .env 文件: %s", path)
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            data[key] = value
    logger.debug("从 .env 加载了 %d 个键", len(data))
    return data


def setup_logging(level=logging.INFO, log_file=None):
    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)
    logger.setLevel(level)

    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)
        logger.info("日志文件: %s", log_file)

    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="YIT 校园网自动登录脚本")
    parser.add_argument("-u", "--username", help="登录账号")
    parser.add_argument("-p", "--password", help="登录密码")
    parser.add_argument(
        "-d", "--daemon",
        action="store_true",
        help="启用心跳守护模式，断线后自动重连",
    )
    parser.add_argument(
        "-i", "--interval",
        type=int,
        default=30,
        help="心跳检测间隔，单位秒 (默认 30)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="日志级别 (默认 INFO)",
    )
    parser.add_argument(
        "--log-file",
        help="日志文件路径 (可选)",
    )

    args = parser.parse_args()

    log_level = getattr(logging, args.log_level)
    setup_logging(level=log_level, log_file=args.log_file)

    dotenv = load_dotenv()

    username = (
        args.username
        or dotenv.get("YIT_USERNAME")
        or dotenv.get("USERNAME")
        or os.environ.get("YIT_USERNAME")
    )
    password = (
        args.password
        or dotenv.get("YIT_PASSWORD")
        or dotenv.get("PASSWORD")
        or os.environ.get("YIT_PASSWORD")
    )

    if not username:
        username = input("账号: ").strip()
    if not password:
        password = getpass.getpass("密码: ")

    if not username or not password:
        logger.error("账号和密码不能为空")
        exit(1)

    try:
        success = login(username, password)
    except KeyboardInterrupt:
        logger.info("操作已取消")
        exit(1)

    if args.daemon:
        if success:
            logger.info("进入心跳守护模式，每 %d 秒检测一次网络状态", args.interval)
            logger.info("按 Ctrl+C 退出")
        else:
            logger.warning("首次登录失败，进入心跳重试模式，每 %d 秒重试一次", args.interval)
            logger.info("按 Ctrl+C 退出")

        try:
            while True:
                time.sleep(args.interval)

                wan_ok = check_connectivity()
                portal_ok = check_portal_connectivity()
                logger.debug("连通性检测: 公网=%s, 认证门户=%s", wan_ok, portal_ok)

                if wan_ok and portal_ok:
                    if not success:
                        logger.info("网络已恢复，尝试重新登录...")
                        success = login(username, password)
                    else:
                        logger.debug("网络正常，保持连接")
                else:
                    if not wan_ok:
                        logger.warning("公网不可达 (8.8.8.8)")
                    if not portal_ok:
                        logger.warning("认证门户不可达 (10.10.10.5)")
                    success = False
                    time.sleep(2)

        except KeyboardInterrupt:
            logger.info("心跳守护已退出")
            exit(0)
    else:
        exit(0 if success else 1)