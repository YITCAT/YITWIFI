"""登录逻辑：获取动态参数 → 登录 → 接收 seed 文件（多进程）

开源社 (Kaiyuanshe) 开发
"""

import re
import json
import time
import logging
import requests
from pathlib import Path
from multiprocessing import Process, Queue

from .config import BASE_URL, LOGIN_PAGE, LOGIN_API, HEADERS
from .network import get_local_ip

logger = logging.getLogger(__name__)


def _fetch_dynamic_params(session):
    """访问登录页面，正则提取隐藏的校验字段"""
    resp = session.get(LOGIN_PAGE, headers=HEADERS, timeout=10)
    resp.encoding = "utf-8"
    html = resp.text

    params = {}
    keys = ["rcn", "program_index", "page_index", "jsVersion", "v", "v4ip"]
    for key in keys:
        m = re.search(rf'name="{key}"\s+value="([^"]*)"', html, re.IGNORECASE)
        if m:
            params[key] = m.group(1)
    return params


def _build_login_params(username, password, dynamic, local_ip):
    """组装 Dr.COM 登录所需的所有参数"""
    return {
        "callback": "dr1005",         # JSONP 回调函数名
        "DDDDD": username,            # 账号
        "upass": password,            # 密码
        "0MKKey": "123456",           # 固定校验键
        "R1": "0", "R2": "", "R3": "0", "R6": "0",
        "para": "00",
        "v4ip": dynamic.get("v4ip", local_ip),   # 本机 IPv4
        "v6ip": "",                               # 本机 IPv6（留空）
        "captcha": "",                            # 验证码（无需）
        "terminal_type": "1",                     # 终端类型：PC
        "lang": "zh-cn",
        "login_t": "0",
        "js_status": "0",
        "is_page": "1",
        "is_page_new": "2025",
        "rcn": dynamic.get("rcn", ""),
        "program_index": dynamic.get("program_index", ""),
        "page_index": dynamic.get("page_index", ""),
        "jsVersion": dynamic.get("jsVersion", ""),
        "v": dynamic.get("v", ""),
    }


def _save_seed_file(content):
    """保存校园网下发的 seed 文件到用户目录"""
    seed_dir = Path.home() / ".yitwifi"
    seed_dir.mkdir(exist_ok=True)
    seed_path = seed_dir / "seed"
    seed_path.write_bytes(content)
    return seed_path


def _parse_jsonp(body):
    """解析 JSONP 响应，剥离 dr1005() 包装 → 提取内层 JSON"""
    body = body.strip()
    if body.startswith("dr1005(") and body.endswith(")"):
        body = body[7:-1]
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None


# Dr.COM 错误码 → 中文消息映射
_MSG_MAP = {
    "0": "",
    "1": "认证服务器繁忙，请稍后重试",
    "2": "账号或密码错误",
    "3": "账号已欠费或停机",
    "4": "账号已在其他地方登录",
    "5": "账号不存在",
}


def _do_login(username, password, result: Queue):
    """子进程：获取动态参数 → 发起登录 → 解析响应 → 保存 seed 文件"""
    try:
        session = requests.Session()
        session.headers.update(HEADERS)

        # 第 1 步：获取登录页面中的动态校验参数
        dynamic = _fetch_dynamic_params(session)

        # 第 2 步：组装参数并请求登录接口
        login_params = _build_login_params(username, password, dynamic, get_local_ip())
        resp = session.get(LOGIN_API, params=login_params, headers=HEADERS, timeout=15)

        content_type = resp.headers.get("content-type", "")

        # 校园网下发了 seed 文件（非 JSON 文本）
        if "octet-stream" in content_type or "attachment" in content_type:
            seed_path = _save_seed_file(resp.content)
            result.put(("seed", str(seed_path)))
            return

        # 第 3 步：解析 JSONP 响应，判断登录结果
        resp.encoding = "utf-8"
        body = resp.text

        data = _parse_jsonp(body)
        if data is not None:
            # result=1 表示登录成功
            if data.get("result") == 1:
                result.put(("ok", ""))
                return
            # result=0 表示失败，翻译 msg 错误码
            msg_code = str(data.get("msg", ""))
            msg = _MSG_MAP.get(msg_code, f"未知错误 (msg={msg_code})")
            result.put(("fail", msg))
            return

        # 兜底：非标准 JSONP 格式的字符串匹配
        if '"error":"ok"' in body or '"result":1' in body:
            result.put(("ok", body[:200]))
            return

        m = re.search(r'"error"\s*:\s*"?([^",}]+)"?', body)
        msg = m.group(1) if m else body[:200]
        result.put(("fail", msg))

    except KeyboardInterrupt:
        result.put(("cancel", "用户取消"))
    except requests.ConnectionError:
        result.put(("error", "无法连接认证服务器，请确认已接入校园网"))
    except Exception as e:
        result.put(("error", str(e)))


def login(username, password, retries=3):
    """登录入口（多进程 + 自动重试）

    主进程负责展示等待动画，子进程执行实际登录逻辑。
    失败时最多重试 retries 次，每次间隔 2 秒。
    """
    print("=" * 44)
    print("   YIT 校园网自动登录 —— 开源社")
    print("=" * 44)

    for attempt in range(1, retries + 1):
        if attempt > 1:
            print(f"\n  第 {attempt} 次重试...")
            time.sleep(2)           # 重试前等待 2 秒，避免频繁请求

        # 启动子进程执行登录
        q = Queue()
        p = Process(target=_do_login, args=(username, password, q))
        p.start()

        # 主进程展示等待动画
        dots = 0
        while p.is_alive():
            time.sleep(0.4)
            dots += 1
            print(f"\r  等待校园网下发文件 {'.' * (dots % 4):<4}", end="", flush=True)

        p.join()
        print()

        if q.empty():
            print("  [✗] 登录进程异常退出")
            continue

        status, info = q.get()

        if status == "ok":
            print("  [✓] 登录成功!")
            return True
        elif status == "seed":
            print(f"  [✓] 登录成功! seed 文件 → {info}")
            return True
        elif status == "cancel":
            print("  [!] 已取消")
            return False
        elif status == "fail":
            print(f"  [✗] {info}")
        else:
            print(f"  [✗] {info}")

    print(f"\n  [!] 已重试 {retries} 次，全部失败")
    return False