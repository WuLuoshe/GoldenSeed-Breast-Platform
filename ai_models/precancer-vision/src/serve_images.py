"""带 CORS 头的静态图片服务。

为什么需要：Label Studio 在前端用脚本加载图片，
静态服务器必须返回 Access-Control-Allow-Origin，否则报
"There was an issue loading URL from $image value"。

用法：python src/serve_images.py --dir datasets/pilot100/images --port 8090
"""
from __future__ import annotations

import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class CORSHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def log_message(self, fmt, *args):
        pass          # 静音，避免刷屏


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="datasets/pilot100/images")
    ap.add_argument("--port", type=int, default=8090)
    a = ap.parse_args()
    handler = functools.partial(CORSHandler, directory=a.dir)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), handler)
    print(f"图片服务已启动：http://127.0.0.1:{a.port}  目录={a.dir}", flush=True)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
