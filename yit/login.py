"""登录逻辑：获取动态参数 → 登录 → 接收 seed 文件（多线程）

开源社 (Kaiyuanshe) 开发
"""

import re
import json
import time
import logging
import threading
from queue import Queue
from pathlib import Path

import requests

from .config import get_login_page_url, get_login_api_url, get_logout_url, get_headers, get_gateway
from .network import get_local_ip

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------

def _fetch_dynamic_params(session):
    """访问登录页面，正则提取隐藏的校验字段（此版本 Dr.COM 可能不需要，静默失败）"""
    url = get_login_page_url()
    resp = session.get(url, headers=get_headers(), timeout=10)
    resp.encoding = "utf-8"
    params = {}
    keys = ["rcn", "program_index", "page_index", "jsVersion", "v", "v4ip"]
    for key in keys:
        m = re.search(rf'''name=["']{key}["'].*?value=["']([^"']*)["']''', resp.text, re.IGNORECASE)
        if not m:
            m = re.search(rf'''value=["']([^"']*)["'].*?name=["']{key}["']''', resp.text, re.IGNORECASE)
        if m:
            params[key] = m.group(1)
    if params:
        logger.debug("动态参数: %s", params)
    else:
        logger.debug("动态参数: 未提取（此版本可能不需要）")
    return params


def _build_login_params(username, password, dynamic, local_ip):
    """组装 Dr.COM 登录参数"""
    return {
        "callback": "dr1005",
        "DDDDD": username,
        "upass": password,
        "0MKKey": "123456",
        "R1": "0", "R2": "", "R3": "0", "R6": "0",
        "para": "00",
        "v4ip": local_ip or dynamic.get("v4ip", ""),
        "v6ip": "",
        "captcha": "",
        "terminal_type": "1",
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
    """解析 JSONP：剥离 dr1005() 包装 → 内层 JSON"""
    body = body.strip()
    if body.startswith("dr1005(") and body.endswith(")"):
        body = body[7:-1]
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None


_MSG_MAP = {
    "0": "",
    "1": "服务器繁忙",
    "2": "账号或密码错误",
    "3": "账号已欠费或停机",
    "4": "账号已在其他地方登录",
    "5": "账号不存在",
}


def _parse_error(data):
    """从 Dr.COM 响应中提取人类可读的错误原因"""
    if data is None:
        return "无法解析服务器响应"
    msga = str(data.get("msga", "")).strip()
    if msga:
        return msga
    code = str(data.get("msg", ""))
    return _MSG_MAP.get(code, f"未知错误 (msg={code})")

# ---------------------------------------------------------------------------
# 登录线程
# ---------------------------------------------------------------------------

def _try_logout(username, password, session):
    """尝试登出旧的会话（静默，失败不影响后续登录）"""
    try:
        params = {
            "callback": "dr1004",
            "DDDDD": username,
            "upass": password,
            "0MKKey": "123456",
        }
        resp = session.get(get_logout_url(), params=params, headers=get_headers(), timeout=5)
        logger.debug("登出响应: %s", resp.text[:200])
    except Exception:
        pass


def _do_login(username, password, result: Queue):
    """在线程中执行登录（I/O 密集，线程即可）"""
    try:
        session = requests.Session()
        session.headers.update(get_headers())

        # 1. 先登出旧会话（设备切换场景：挤掉另一台已登录的设备）
        _try_logout(username, password, session)

        # 3. 获取动态参数
        dynamic = _fetch_dynamic_params(session)

        # 4. 短暂等待，避免 Dr.COM 因请求过快而拒绝
        time.sleep(1)

        # 5. 组装参数并请求登录
        gateway = get_gateway()
        local_ip = get_local_ip(gateway)
        logger.debug("本机 IP: %s, 网关: %s", local_ip, gateway)
        login_params = _build_login_params(username, password, dynamic, local_ip)

        resp = session.get(get_login_api_url(), params=login_params, headers=get_headers(), timeout=15)
        content_type = resp.headers.get("content-type", "")

        # 6. seed 文件
        if "octet-stream" in content_type or "attachment" in content_type:
            result.put(("seed", str(_save_seed_file(resp.content))))
            return

        # 7. 解析 JSONP
        resp.encoding = "utf-8"
        body = resp.text
        logger.debug("服务器响应: %s", body[:500])

        data = _parse_jsonp(body)
        if data is not None:
            if data.get("result") == 1:
                result.put(("ok", ""))
            else:
                result.put(("fail", _parse_error(data)))
            return

        if '"error":"ok"' in body or '"result":1' in body:
            result.put(("ok", ""))
            return

        m = re.search(r'"error"\s*:\s*"?([^",}]+)"?', body)
        result.put(("fail", m.group(1) if m else body[:200]))

    except KeyboardInterrupt:
        result.put(("cancel", ""))
    except requests.ConnectionError:
        result.put(("error", "无法连接认证服务器，请确认已接入校园网"))
    except Exception as e:
        result.put(("error", str(e)))

# ---------------------------------------------------------------------------
# 公开接口
# ---------------------------------------------------------------------------

def login(username, password):
    """单次登录，返回 (success: bool, message: str)"""
    q = Queue()
    t = threading.Thread(target=_do_login, args=(username, password, q), daemon=True)
    t.start()

    dots = 0
    while t.is_alive():
        time.sleep(0.4)
        dots += 1
        print(f"\r  等待校园网下发文件 {'.' * (dots % 4):<4}", end="", flush=True)

    t.join()
    print()

    if q.empty():
        return False, "登录线程异常退出"

    status, info = q.get()
    return status in ("ok", "seed"), info