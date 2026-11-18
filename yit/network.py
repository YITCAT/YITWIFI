"""网络探测：本机 IP、网关可达性、外网可用性。"""

from __future__ import annotations

import ipaddress
import socket
import urllib.request
from urllib.parse import urlparse

from .config import normalize_gateway

_DEFAULT_PROBES = (
    "http://www.baidu.com",
    "http://www.qq.com",
)

# 代理软件 TUN/fake-ip 模式常用的保留地址段，不能作为上报给网关的本机 IP。
_FAKE_IP_NETS = (
    ipaddress.ip_network("198.18.0.0/15"),  # Clash/Surge 默认 fake-ip 段
)


def _gateway_host(gateway: str) -> str:
    return normalize_gateway(gateway).split(":", 1)[0]


def _looks_like_fake_ip(value: str) -> bool:
    """判定是否为代理/TUN 虚拟地址（不可上报给认证网关）。"""
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return True
    if not isinstance(address, ipaddress.IPv4Address):
        return True
    if address.is_loopback or address.is_link_local or address.is_unspecified:
        return True
    return any(address in net for net in _FAKE_IP_NETS)


def _real_local_ip() -> str:
    """枚举本机真实网卡地址，挑一个可用于校园网上报的内网 IP。"""
    candidates: list[ipaddress.IPv4Address] = []
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        for info in infos:
            address = info[4][0]
            try:
                parsed = ipaddress.ip_address(address)
            except ValueError:
                continue
            if not _looks_like_fake_ip(address) and isinstance(
                parsed, ipaddress.IPv4Address
            ):
                candidates.append(parsed)
    except OSError:
        pass
    # 优先私有网段（校园网内网 IP），其次任意非虚拟地址。
    private = [c for c in candidates if c.is_private]
    chosen = (private or candidates or [None])[0]
    return str(chosen) if chosen is not None else ""


def get_local_ip(gateway: str = "10.10.10.5") -> str:
    """用无连接 UDP 探测本机出口 IP，不产生实际流量。

    开启 Clash/VPN 的 TUN 模式时，UDP 探测会命中虚拟网卡并得到
    ``198.18.0.1`` 之类的假 IP；此时回退到枚举真实网卡地址。
    """
    host = _gateway_host(gateway)
    detected = ""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((host, 80))
            detected = sock.getsockname()[0]
    except OSError:
        pass
    if detected and not _looks_like_fake_ip(detected):
        return detected
    return _real_local_ip() or detected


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

    与认证请求一样绕过系统代理：否则开着 Clash/VPN 时，代理会把探测请求
    代答成功，即使并未真正通过校园网认证，导致误判「已在线」而不去登录。
    """
    gateway_host = _gateway_host(gateway) if gateway else ""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for url in _DEFAULT_PROBES:
        try:
            with opener.open(url, timeout=timeout) as response:
                if getattr(response, "status", 200) != 200:
                    continue
                final_host = urlparse(response.geturl()).hostname or ""
                if gateway_host and final_host == gateway_host:
                    continue
                return True
        except Exception:
            continue
    return False
