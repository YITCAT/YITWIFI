"""网络工具：本地 IP 与连通性检测

开源社 (Kaiyuanshe) 开发
"""

import socket


def get_local_ip():
    """通过 UDP 连接公网 DNS 获取本机局域网 IP"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        # 兜底：返回校园网常见网段 IP
        return "172.26.129.57"


def check_connectivity(host="8.8.8.8", port=80, timeout=3):
    """TCP 端口连通性检测，用于判断网络是否可达"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect((host, port))
            return True
    except Exception:
        return False