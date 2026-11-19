#!/usr/bin/env python3
"""LLM 反向代理：手机端 BlueClaw 无法直连 LLM URL 时，经电脑端转发。

网络路径：
  手机 BlueClaw → adb reverse → 电脑(此代理) → https://chatgpt-api-pre.vmic.xyz

用法：
  python3 scripts/llm_proxy.py --port 8888

手机端 BlueClaw 的 base_url 配置为：
  http://localhost:8888/v1

配套隧道（WSL2 环境）：
  # 1. adb reverse：手机 localhost:8888 → Windows localhost:8888
  adb reverse tcp:8888 tcp:8888
  # 2. 若代理跑在 WSL2，需 Windows 侧 portproxy 把 Windows:8888 转到 WSL2 IP:8888
  #    （或直接把本代理跑在 Windows 的 Python 上，省去这一步）

支持：普通 JSON 响应 + SSE 流式（stream=true）透传。
"""

from __future__ import annotations

import argparse
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("llm_proxy")

UPSTREAM = "https://chatgpt-api-pre.vmic.xyz"
# 禁用系统代理：WSL2/公司网常有 http_proxy，会让上游请求走错出口
NO_PROXY = {"http": None, "https": None}


class ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _forward(self, method: str) -> None:
        url = UPSTREAM + self.path
        length = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(length) if length else None

        # 透传除 Host/Content-Length 外的请求头
        headers = {k: v for k, v in self.headers.items()
                   if k.lower() not in ("host", "content-length", "connection")}

        is_stream = bool(body) and b'"stream"' in body and b'true' in body
        logger.info("%s %s (stream=%s, %d bytes)", method, self.path, is_stream, length)

        try:
            resp = requests.request(
                method, url, headers=headers, data=body,
                timeout=300, stream=is_stream, proxies=NO_PROXY)
        except Exception as e:  # noqa: BLE001
            logger.error("上游请求失败: %s", e)
            self.send_error(502, f"Bad Gateway: {e}")
            return

        self.send_response(resp.status_code)
        # 透传响应头（跳过分块/长度相关，由本 server 自行管理）
        skip = {"content-length", "transfer-encoding", "connection", "content-encoding"}
        for k, v in resp.headers.items():
            if k.lower() not in skip:
                self.send_header(k, v)

        if is_stream:
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for chunk in resp.iter_content(chunk_size=None):
                if not chunk:
                    continue
                self.wfile.write(f"{len(chunk):X}\r\n".encode())
                self.wfile.write(chunk)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        else:
            content = resp.content
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    def do_GET(self) -> None:
        self._forward("GET")

    def do_POST(self) -> None:
        self._forward("POST")

    def log_message(self, *args) -> None:
        pass  # 用自己的 logger


def main() -> None:
    parser = argparse.ArgumentParser(description="LLM 反向代理")
    parser.add_argument("--port", type=int, default=8888, help="监听端口")
    parser.add_argument("--host", default="0.0.0.0", help="监听地址")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), ProxyHandler)
    logger.info("LLM 反向代理已启动: http://%s:%d → %s",
                args.host, args.port, UPSTREAM)
    logger.info("手机端 base_url 配置为: http://localhost:%d/v1", args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("代理已停止")
        server.shutdown()


if __name__ == "__main__":
    main()
