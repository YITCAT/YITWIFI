"""网络探测：本机 IP、网关可达性、外网可用性。"""

from __future__ import annotations

import socket
import urllib.request
from urllib.parse import urlparse

from .config import normalize_gateway

_DEFAULT_PROBES = (
    "http://www.baidu.com",
    "http://www.qq.com",
)


def _gateway_host(gateway: str) -> str:
    return normalize_gateway(gateway).split(":", 1)[0]


def get_local_ip(gateway: str = "10.10.10.5") -> str:
    """用无连接 UDP 探测本机出口 IP，不产生实际流量。"""
    host = _gateway_host(gateway)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((host, 80))
            return sock.getsockname()[0]
    except OSError:
        return ""


def check_connectivity(
    host: str = "8.8.8.8", port: int = 80, timeout: float = 3
) -> bool:
    """TCP 端口连通性检测（保留公开 API）。"""
    if not host:
        return False
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect((host, int(port)))
            return True
    except (OSError, ValueError, TypeError):
        return False


def gateway_reachable(gateway: str, timeout: float = 3) -> bool:
    """检测认证网关是否可达，支持 host:port 写法。"""
    value = normalize_gateway(gateway)
    host, _, port = value.partition(":")
    return check_connectivity(host, int(port) if port else 80, timeout)


def check_internet(gateway: str | None = None, timeout: float = 2.5) -> bool:
    """HTTP 探测外网。

    认证页常把请求 302 到网关自身；只要最终落在网关就视为未认证。
    任一探测点返回 200 且最终主机不是网关，即判定在线。
    """
    gateway_host = _gateway_host(gateway) if gateway else ""
    for url in _DEFAULT_PROBES:
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:
                if getattr(response, "status", 200) != 200:
                    continue
                final_host = urlparse(response.geturl()).hostname or ""
                if gateway_host and final_host == gateway_host:
                    continue
                return True
        except Exception:
            continue
    return False
