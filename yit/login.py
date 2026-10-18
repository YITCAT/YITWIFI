"""
Dr.COM 认证登录 —— 动态参数提取、JSONP 解析、seed 文件保存

开源社
"""

import json
import logging
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from queue import Queue

import requests

from .config import (
    get_gateway,
    get_headers,
    get_login_api_url,
    get_login_page_url,
    get_logout_url,
)
from .network import get_local_ip

logger = logging.getLogger(__name__)

_SEED_DIR = Path.home() / ".yitwifi"
_LOG_FILE = _SEED_DIR / "login.log"

_DRCOM_ERROR_MAP: dict[str, str] = {
    "0": "正常",
    "1": "服务器繁忙",
    "2": "账号或密码错误",
    "3": "账号已欠费或停机",
    "4": "账号已在其他地方登录",
    "5": "账号不存在",
}

_FORM_KEYS = ("rcn", "program_index", "page_index", "jsVersion", "v", "v4ip")

# ---------------------------------------------------------------------------
# 登录事件日志
# ---------------------------------------------------------------------------


def _write_login_log(
    username: str,
    local_ip: str,
    gateway: str,
    success: bool,
    status: str,
    detail: str,
    duration: float,
) -> None:
    """将登录事件写入 ~/.yitwifi/login.log。

    每条记录包含时间戳、用户名（脱敏）、IP、网关、结果与耗时。
    日志不会记录明文密码。
    """
    _SEED_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    masked_user = _mask_username(username)
    outcome = "SUCCESS" if success else "FAILURE"

    entry = (
        f"[{timestamp}] {outcome} "
        f"user={masked_user} "
        f"ip={local_ip} "
        f"gateway={gateway} "
        f"status={status} "
        f"detail='{detail}' "
        f"elapsed={duration:.2f}s\n"
    )

    try:
        with open(_LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(entry)
    except OSError:
        logger.warning("无法写入登录日志: %s", _LOG_FILE)


def _mask_username(username: str) -> str:
    """对用户名脱敏：保留首尾各 2 位，中间用 * 替换。"""
    if len(username) <= 4:
        return username[0] + "*" * (len(username) - 1)
    return username[:2] + "*" * (len(username) - 4) + username[-2:]


# ---------------------------------------------------------------------------
# 登录参数提取与组装
# ---------------------------------------------------------------------------


def _extract_form_params(html: str) -> dict[str, str]:
    """从登录页面 HTML 中正则提取隐藏表单字段。"""
    params: dict[str, str] = {}
    for key in _FORM_KEYS:
        pattern = (
            rf'''name=["\x27]{key}["\x27].*?value=["\x27]([^"\x27]*)["\x27]'''
        )
        match = re.search(pattern, html, re.IGNORECASE)
        if not match:
            match = re.search(pattern.replace("name", "value").replace("value", "name"), html, re.IGNORECASE)
        if match:
            params[key] = match.group(1)
    return params


def _fetch_dynamic_params(session: requests.Session) -> dict[str, str]:
    """请求登录页面，提取 Dr.COM 隐藏校验字段。"""
    url = get_login_page_url()
    resp = session.get(url, headers=get_headers(), timeout=10)
    resp.encoding = "utf-8"

    params = _extract_form_params(resp.text)
    if params:
        logger.debug("动态参数: %s", params)
    else:
        logger.debug("动态参数: 未提取（当前版本可能不需要）")
    return params


def _build_login_payload(
    username: str,
    password: str,
    dynamic: dict[str, str],
    local_ip: str,
) -> dict[str, str]:
    """组装 Dr.COM 登录请求体。"""
    return {
        "callback": "dr1005",
        "DDDDD": username,
        "upass": password,
        "0MKKey": "123456",
        "R1": "0",
        "R2": "",
        "R3": "0",
        "R6": "0",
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


# ---------------------------------------------------------------------------
# 响应解析与 seed 文件
# ---------------------------------------------------------------------------


def _save_seed_file(content: bytes) -> Path:
    """将认证服务器下发的 seed 文件持久化到 ~/.yitwifi/seed。"""
    _SEED_DIR.mkdir(parents=True, exist_ok=True)
    seed_path = _SEED_DIR / "seed"
    seed_path.write_bytes(content)
    return seed_path


def _parse_jsonp(body: str) -> dict | None:
    """解析 dr1005() 包装的 JSONP 响应为 dict。"""
    body = body.strip()
    if body.startswith("dr1005(") and body.endswith(")"):
        body = body[7:-1]
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None


def _resolve_error(data: dict | None) -> str:
    """从 Dr.COM 响应中提取人类可读的错误信息。"""
    if data is None:
        return "无法解析服务器响应，请重试"

    msga = str(data.get("msga", "")).strip()
    if msga:
        return msga

    code = str(data.get("msg", ""))
    return _DRCOM_ERROR_MAP.get(code, f"未知错误 (code={code})")


def _parse_login_response(body: str) -> tuple[str, str]:
    """解析登录响应，返回 (status, detail)。

    status 取值：ok | seed | fail | unknown
    """
    if not body:
        return ("fail", "服务器返回空响应")

    logger.debug("服务器响应: %s", body[:500])

    data = _parse_jsonp(body)
    if data is not None:
        if data.get("result") == 1:
            return ("ok", "")
        return ("fail", _resolve_error(data))

    if '"error":"ok"' in body or '"result":1' in body:
        return ("ok", "")

    match = re.search(r'"error"\s*:\s*"?([^",}]+)"?', body)
    return ("fail", match.group(1) if match else body[:200])


# ---------------------------------------------------------------------------
# 登录线程
# ---------------------------------------------------------------------------


def _perform_logout(
    username: str, password: str, session: requests.Session
) -> None:
    """静默登出已有会话，失败不抛出异常。"""
    try:
        params = {
            "callback": "dr1004",
            "DDDDD": username,
            "upass": password,
            "0MKKey": "123456",
        }
        resp = session.get(
            get_logout_url(), params=params, headers=get_headers(), timeout=5
        )
        logger.debug("登出响应: %s", resp.text[:200])
    except Exception:
        pass


def _do_login(username: str, password: str, result: Queue) -> None:
    """在独立线程中执行完整登录流程。

    流程：
      1. 创建 Session
      2. 登出旧会话（静默）
      3. 提取动态表单参数
      4. 提交登录请求
      5. 解析响应并写入登录日志
    """
    t_start = time.monotonic()
    gateway = get_gateway()
    local_ip = get_local_ip(gateway)

    try:
        session = requests.Session()
        session.headers.update(get_headers())

        _perform_logout(username, password, session)

        dynamic = _fetch_dynamic_params(session)

        time.sleep(1)

        logger.debug("本机 IP: %s, 网关: %s", local_ip, gateway)
        payload = _build_login_payload(username, password, dynamic, local_ip)

        resp = session.get(
            get_login_api_url(), params=payload, headers=get_headers(), timeout=15
        )
        content_type = resp.headers.get("content-type", "")

        elapsed = time.monotonic() - t_start

        if "octet-stream" in content_type or "attachment" in content_type:
            seed_path = _save_seed_file(resp.content)
            _write_login_log(username, local_ip, gateway, True, "seed", str(seed_path), elapsed)
            result.put(("seed", str(seed_path)))
            return

        resp.encoding = "utf-8"
        status, detail = _parse_login_response(resp.text)
        success = status in ("ok",)

        _write_login_log(username, local_ip, gateway, success, status, detail, elapsed)

        if success:
            result.put(("ok", ""))
        else:
            result.put(("fail", detail))

    except KeyboardInterrupt:
        result.put(("cancel", ""))
    except requests.ConnectionError:
        elapsed = time.monotonic() - t_start
        _write_login_log(username, local_ip, gateway, False, "error", "无法连接认证服务器", elapsed)
        result.put(("error", "无法连接认证服务器，请确认已接入校园网"))
    except Exception as exc:
        elapsed = time.monotonic() - t_start
        _write_login_log(username, local_ip, gateway, False, "error", str(exc), elapsed)
        result.put(("error", str(exc)))


# ---------------------------------------------------------------------------
# 公开 API
# ---------------------------------------------------------------------------


def login(username: str, password: str) -> tuple[bool, str]:
    """执行一次登录认证。

    Args:
        username: 学号 / 上网账号
        password: 明文密码（仅用于本次请求，不会落盘）

    Returns:
        (success, message) —— success 为 True 表示登录成功，
        message 为空字符串或 seed 文件路径。
    """
    queue: Queue = Queue()
    thread = threading.Thread(
        target=_do_login, args=(username, password, queue), daemon=True
    )
    thread.start()

    dots = 0
    while thread.is_alive():
        time.sleep(0.4)
        dots += 1
        print(f"\r  等待校园网下发文件 {'.' * (dots % 4):<4}", end="", flush=True)

    thread.join()
    print()

    if queue.empty():
        return False, "登录线程异常退出"

    status, info = queue.get()
    return status in ("ok", "seed"), info