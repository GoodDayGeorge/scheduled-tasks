"""把 public/ 目录用 HTTP 分享到局域网，手机连同 Wi-Fi 就能打开可筛选网页版。

用法：
  python qdii/serve.py            # 默认端口 8848，打印手机访问地址
  python qdii/serve.py --port 9000
  python qdii/serve.py --open     # 顺手在本机浏览器打开

页面是纯静态的（public/index.html 内嵌数据），手机加载一次就能筛选、排序、导出 CSV。
关掉窗口服务即停止；推送里的链接同样随之失效（daily.py 现场探测端口，不在线就不放链接）。
"""
from __future__ import annotations

import functools
import http.server
import os
import sys
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import netinfo

DEFAULT_PORT = 8848


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):  # 安静一点，只记录非 200
        try:
            status = args[1]
        except IndexError:
            status = ""
        if str(status).startswith(("4", "5")):
            super().log_message(fmt, *args)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # 每天重建，避免手机看到旧表
        super().end_headers()


def main():
    port = DEFAULT_PORT
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])

    data_dir = os.path.join(ROOT, "public")
    if not os.path.exists(os.path.join(data_dir, "index.html")):
        print("public/index.html 不存在，先跑一次 run_daily.bat 或 python qdii/site.py")
        return 1

    handler = functools.partial(Handler, directory=data_dir)
    try:
        httpd = http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)
    except OSError as e:
        print(f"端口 {port} 起不来（{e}）。换一个： python qdii/serve.py --port 8849")
        return 1

    ip = netinfo.lan_ip() or "127.0.0.1"
    url = f"http://{ip}:{port}/"
    print("可筛选网页版已启动（Ctrl+C 停止）")
    print(f"  手机/平板： {url}")
    for other in netinfo.local_ips():
        if other != ip:
            print(f"  备用地址： http://{other}:{port}/")
    print(f"  本机访问： http://127.0.0.1:{port}/")
    print()
    print("  手机打不开，按顺序排查：")
    print("   1) 手机连的是同一个 Wi-Fi 吗（不是流量、不是访客网络）")
    print("   2) Windows 防火墙拦了入站——用「管理员」PowerShell 跑一次：")
    print(f'      netsh advfirewall firewall add rule name="QDII dashboard" '
          f"dir=in action=allow protocol=TCP localport={port}")
    print("   3) 路由器开了「AP 隔离」，同一 Wi-Fi 也互不可见，关掉即可")
    if "--open" in sys.argv:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


if __name__ == "__main__":
    sys.exit(main())
