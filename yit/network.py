"""网络工具：本地 IP 与连通性检测

开源社 (Kaiyuanshe) 开发
"""

import socket


def get_local_ip(gateway="10.10.10.5"):
    """通过 UDP 连接校园网关获取本机局域网 IP（网关始终可达，无需先登录）"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((gateway, 80))
            return s.getsockname()[0]
    except Exception:
        return ""


def check_connectivity(host="8.8.8.8", port=80, timeout=3):
    """TCP 端口连通性检测，用于判断网络是否可达"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect((host, port))
            return True
    except Exception:
        return False