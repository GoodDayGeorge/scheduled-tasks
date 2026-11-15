"""局域网 IP 探测：serve.py 用来生成访问地址，daily.py 用来判断网页版是否在线。"""
from __future__ import annotations

import socket


def lan_ip() -> str | None:
    """返回本机在局域网中的 IPv4 地址（不真正发包，只查路由选路）。"""
    for probe in ("8.8.8.8", "223.5.5.5", "1.1.1.1"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect((probe, 80))
                ip = s.getsockname()[0]
            finally:
                s.close()
            if ip and not ip.startswith("127."):
                return ip
        except OSError:
            continue
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and not ip.startswith("169.254."):
                return ip
    except OSError:
        pass
    return None


def local_ips() -> list[str]:
    """本机所有可用的 IPv4（主用地址排在最前），用于列出可尝试的访问地址。"""
    ips: list[str] = []
    primary = lan_ip()
    if primary:
        ips.append(primary)
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip.startswith(("127.", "169.254.")) or ip in ips:
                continue
            ips.append(ip)
    except OSError:
        pass
    return ips


def port_open(host: str, port: int, timeout: float = 0.3) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False
