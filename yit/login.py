"""Dr.COM 认证客户端。

公开 API 只有 :func:`login`，内部按「解析 → 组装 → 请求 → 落盘」分层，
便于独立测试；默认按 Dr.COM 网关要求使用 GET 传参，POST 为可选模式。
网络层基于标准库 urllib，不依赖第三方库。
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.error
from typing import Callable
from datetime import datetime, timezone
from pathlib import Path

from .config import (
    get_gateway,
    get_headers,
    get_login_api_url,
    get_login_page_url,
    get_logout_url,
)
from .http import Session
from .network import get_local_ip

logger = logging.getLogger(__name__)

SEED_DIR = Path.home() / ".yitwifi"
LOG_FILE = SEED_DIR / "login.log"
SEED_FILE = SEED_DIR / "seed"

DRCOM_ERRORS = {
    "0": "正常",
    "1": "服务器繁忙",
    "2": "账号或密码错误",
    "3": "账号已欠费或停机",
    "4": "账号已在其他地方登录",
    "5": "账号不存在",
    "inuse": "账号已在其他地方登录",
}

# 网关在「本机 IP 已认证在线」时返回这类提示；对用户而言登录目标已达成，
# 必须当作成功，否则守护模式会反复登出重登，把在线会话踢掉。
_ONLINE_MARKERS = ("online", "已在线", "已经在线", "is online")

# 网关在认证会话尚未完全释放/建立时返回这类瞬时错误（实测多次运行后就能成功）。
# 只需稍等重试，通常第二次认证即可通过，不应让用户反复手动运行程序。
_TRANSIENT_MARKERS = (
    "inuse",
    "login again",
    "userid error2",
    "limit exc",
    "checking lm",
    "server busy",
    "服务器繁忙",
    "网关返回了网页",
    "服务器返回空响应",
)

FORM_KEYS = ("rcn", "program_index", "page_index", "jsVersion", "v", "v4ip")
_FORM_KEY_LOOKUP = {key.lower(): key for key in FORM_KEYS}

_TAG_RE = re.compile(r"<(?:input|hidden)\b[^>]*>", re.IGNORECASE | re.DOTALL)
_ATTR_RE = re.compile(
    r"""([A-Za-z_:][-\w:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)')""",
    re.DOTALL,
)
_JSONP_RE = re.compile(r"^[A-Za-z_$][\w.$]*\s*\((.*)\)\s*$", re.DOTALL)
_MAX_SEED_BYTES = 1024 * 1024

# 认证服务器对同一账号短时间重复认证有节流，重试之间留一点间隔。
MAX_LOGIN_ATTEMPTS = 5
RETRY_DELAY = 0.8


def _use_post() -> bool:
    """显式开关：网关支持 POST 时才启用，默认沿用 Dr.COM 的 GET 协议。"""
    return os.environ.get("YIT_POST_LOGIN", "").strip() == "1"


def _redact(text: str, password: str) -> str:
    """移除日志文本中可能出现的凭证。"""
    cleaned = text
    if password:
        cleaned = cleaned.replace(password, "***")
    return re.sub(r"(?i)(upass=)[^&\s]+", r"\1***", cleaned)


def _mask_username(username: str) -> str:
    if len(username) <= 4:
        return username[:1] + "*" * max(0, len(username) - 1)
    return username[:2] + "*" * (len(username) - 4) + username[-2:]


def _write_login_log(
    username: str,
    local_ip: str,
    gateway: str,
    success: bool,
    status: str,
    detail: str,
    duration: float,
    password: str = "",
) -> None:
    """写入登录事件；凭证一律脱敏，不落明文。"""
    try:
        SEED_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        outcome = "SUCCESS" if success else "FAILURE"
        safe_detail = _redact(detail, password).replace("\n", " ")
        entry = (
            f"[{timestamp}] {outcome} user={_mask_username(username)} "
            f"ip={local_ip} gateway={gateway} status={status} "
            f"detail='{safe_detail}' elapsed={duration:.2f}s\n"
        )
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(entry)
    except OSError:
        logger.warning("无法写入登录日志: %s", LOG_FILE)


def _extract_form_params(html: str) -> dict[str, str]:
    """逐标签解析 input/hidden 属性，兼容属性顺序、大小写与换行。"""
    params: dict[str, str] = {}
    for tag in _TAG_RE.findall(html):
        attrs: dict[str, str] = {}
        for match in _ATTR_RE.finditer(tag):
            attrs[match.group(1).lower()] = match.group(2) or match.group(3) or ""
        raw_key = attrs.get("name", "").lower()
        key = _FORM_KEY_LOOKUP.get(raw_key)
        if key and key not in params:
            params[key] = attrs.get("value", "")
    return params


def _fetch_dynamic_params(session: Session) -> dict[str, str]:
    response = session.get(get_login_page_url(), headers=get_headers(), timeout=10)
    response.encoding = "utf-8"
    params = _extract_form_params(response.text)
    logger.debug("动态参数: %s", params or "未提取")
    return params


def _build_login_payload(
    username: str,
    password: str,
    dynamic: dict[str, str],
    local_ip: str,
) -> dict[str, str]:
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


def _parse_jsonp(body: str) -> dict | None:
    text = body.strip().rstrip(";").strip()
    match = _JSONP_RE.match(text)
    if match:
        text = match.group(1)
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def _resolve_error(data: dict) -> str:
    message = str(data.get("msga") or "").strip()
    if message:
        return message
    code = str(data.get("msg") or data.get("error") or "").strip()
    return DRCOM_ERRORS.get(code, f"未知错误 (code={code})" if code else "登录失败")


def _is_online_message(text: str) -> bool:
    """是否为「本机已在线」类提示（等价于登录成功）。"""
    lowered = str(text or "").lower()
    return any(marker in lowered for marker in _ONLINE_MARKERS)


def _is_transient_failure(status: str, detail: str) -> bool:
    """是否为网关会话尚未就绪导致的瞬时失败（值得重试）。"""
    if status == "error":
        return True
    if status != "fail":
        return False
    lowered = str(detail or "").lower()
    return any(marker in lowered for marker in _TRANSIENT_MARKERS)


def _parse_login_response(body: str) -> tuple[str, str]:
    """返回 (ok|fail, detail)。"""
    if not body or not body.strip():
        return "fail", "服务器返回空响应"

    if body.lstrip().lower().startswith(("<!doctype", "<html")):
        return "fail", "网关返回了网页而非认证结果，请确认登录方式是否兼容"

    data = _parse_jsonp(body)
    if data is not None:
        result = data.get("result")
        if result in (1, "1", True):
            return "ok", ""
        error = str(data.get("error") or "").strip().lower()
        if error in ("ok", "0"):
            return "ok", ""
        if data.get("clientip") and error in ("", "ok"):
            return "ok", ""
        # 网关在 IP 已认证在线时返回 clientip online/msga 提示，视为成功。
        if _is_online_message(data.get("msga")) or _is_online_message(
            data.get("msg")
        ) or _is_online_message(error):
            return "ok", ""
        return "fail", _resolve_error(data)

    compact = body.replace(" ", "")
    if '"error":"ok"' in compact or '"result":1' in compact or '"result":"1"' in compact:
        return "ok", ""
    if _is_online_message(body):
        return "ok", ""
    match = re.search(r'"error"\s*:\s*"([^"]+)"', body)
    return "fail", match.group(1) if match else _redact(body[:200], "")


def _save_seed_file(content: bytes) -> Path:
    if not content or len(content) > _MAX_SEED_BYTES:
        raise ValueError("认证服务器下发的 seed 文件为空或过大")
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    temporary = SEED_FILE.with_suffix(".tmp")
    temporary.write_bytes(content)
    temporary.replace(SEED_FILE)
    return SEED_FILE


def _send(session: Session, url: str, payload: dict[str, str]):
    """默认 GET（与 Dr.COM 网关兼容）；显式开启时才改用 POST body。"""
    if _use_post():
        return session.post(url, data=payload, headers=get_headers(), timeout=15)
    return session.get(url, params=payload, headers=get_headers(), timeout=15)


def _perform_logout(session: Session, username: str, password: str) -> None:
    payload = {
        "callback": "dr1004",
        "DDDDD": username,
        "upass": password,
        "0MKKey": "123456",
    }
    try:
        response = _send(session, get_logout_url(), payload)
        logger.debug("登出响应: %s", _redact(response.text[:200], password))
    except Exception:
        logger.debug("登出失败（忽略）", exc_info=True)


def _do_login(
    username: str, password: str, *, logout: bool = True
) -> tuple[str, str]:
    started = time.monotonic()
    gateway = get_gateway()
    local_ip = get_local_ip(gateway)
    session = Session()
    session.headers.update(get_headers())
    try:
        if logout:
            _perform_logout(session, username, password)
        dynamic = _fetch_dynamic_params(session)
        payload = _build_login_payload(username, password, dynamic, local_ip)
        response = _send(session, get_login_api_url(), payload)

        content_type = response.headers.get("content-type", "")
        if "octet-stream" in content_type or "attachment" in content_type:
            path = _save_seed_file(response.content)
            status, detail = "seed", str(path)
        else:
            response.encoding = "utf-8"
            status, detail = _parse_login_response(response.text)
    except (urllib.error.URLError, OSError):
        status, detail = "error", "无法连接认证服务器，请确认已接入校园网"
    except Exception as exc:
        status, detail = "error", _redact(str(exc), password)
    finally:
        session.close()

    elapsed = time.monotonic() - started
    _write_login_log(
        username,
        local_ip,
        gateway,
        status in ("ok", "seed"),
        status,
        detail,
        elapsed,
        password,
    )
    return status, detail


def _attempt_login(
    username: str,
    password: str,
    *,
    logout: bool = True,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[str, str]:
    """执行一次完整尝试，并对瞬时失败做退避重试。

    首次尝试先登出旧会话（设备切换场景）；若随后收到 ``inuse, login again``
    等会话尚未释放的提示，说明旧会话正在退出，稍等后重试即可，无需用户手动重复运行。
    """
    attempts = max(1, int(MAX_LOGIN_ATTEMPTS))
    last_status, last_detail = "error", "登录失败"
    for attempt in range(attempts):
        # 首次先登出旧会话（设备切换）；重试时不再登出，避免把刚建立的会话踢掉。
        status, detail = _do_login(username, password, logout=logout and attempt == 0)
        if status in ("ok", "seed") or not _is_transient_failure(status, detail):
            return status, detail
        last_status, last_detail = status, detail
        logger.debug("登录瞬时失败（第 %d/%d 次）: %s", attempt + 1, attempts, detail)
        if attempt + 1 < attempts:
            sleep(RETRY_DELAY)
    return last_status, last_detail


def login(username: str, password: str) -> tuple[bool, str]:
    """执行一次登录，返回 ``(是否成功, 说明或 seed 路径)``。"""
    if not username or not password:
        return False, "账号和密码不能为空"
    status, detail = _attempt_login(username, password)
    return status in ("ok", "seed"), detail
