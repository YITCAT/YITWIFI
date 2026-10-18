"""
网络工具 —— 本机 IP 探测与 TCP 连通性检测

开源社
"""

import socket


def get_local_ip(gateway: str = "10.10.10.5") -> str:
    """通过 UDP 连接获取本机在局域网内的 IP 地址。

    原理：UDP 是无连接协议，connect() 仅绑定本地地址而不发送数据包，
    因此无需与网关完成 TCP 握手即可获取本地 IP。
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((gateway, 80))
            return sock.getsockname()[0]
    except OSError:
        return ""


def check_connectivity(host: str = "8.8.8.8", port: int = 80, timeout: float = 3) -> bool:
    """TCP 端口连通性检测。

    通过尝试建立 TCP 连接判断目标主机是否可达。
    默认检测 Google DNS (8.8.8.8:80)，兼顾准确性与速度。
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect((host, port))
            return True
    except OSError:
        return False