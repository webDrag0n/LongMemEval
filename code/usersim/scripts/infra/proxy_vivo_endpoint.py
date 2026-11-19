#!/usr/bin/env python3
"""本地反向代理：手机 gptagent -> adb reverse -> 本反代 -> vivo 内网 endpoint。

架构：
  手机 gptagent (provider=deepseek, apiUrl=http://localhost:8443/v1)
    -> adb reverse tcp:8443 tcp:8443 (USB 通道)
    -> 电脑本反代 (8443, 明文 HTTP)
    -> http://chatgpt-api-pre.vmic.xyz (电脑在内网可达)
    -> 真实模型

明文 HTTP：app 的 network_security_config 已允许 cleartextTraffic，无需证书。
"""
import http.server
import sys
import urllib.error
import urllib.request

LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = 8443
TARGET_BASE = "http://chatgpt-api-pre.vmic.xyz"
TARGET_HOST = "chatgpt-api-pre.vmic.xyz"
HOP_BY_HOP = {"connection", "keep-alive", "transfer-encoding",
              "content-length", "content-encoding", "upgrade"}


class ProxyHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _proxy(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(length) if length > 0 else None
        url = TARGET_BASE + self.path
        headers = {k: v for k, v in self.headers.items()
                   if k.lower() not in ("host", "content-length")}
        headers["Host"] = TARGET_HOST
        req = urllib.request.Request(url, data=body, headers=headers,
                                     method=self.command)
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                status = resp.status
                resp_body = resp.read()
                resp_headers = [(k, v) for k, v in resp.getheaders()
                                if k.lower() not in HOP_BY_HOP]
        except urllib.error.HTTPError as e:
            status = e.code
            resp_body = e.read() if e.fp else b""
            resp_headers = [(k, v) for k, v in e.headers.items()
                            if k.lower() not in HOP_BY_HOP]
        except Exception as e:  # noqa: BLE001
            msg = str(e).encode()
            self.send_response(502)
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
            return
        self.send_response(status)
        for k, v in resp_headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(resp_body)))
        self.end_headers()
        self.wfile.write(resp_body)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _proxy

    def log_message(self, fmt, *args):
        sys.stderr.write(f"[proxy] {self.command} {self.path} -> {fmt % args}\n")


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    print(f"[proxy] {LISTEN_HOST}:{LISTEN_PORT} -> {TARGET_BASE}", flush=True)
    Server((LISTEN_HOST, LISTEN_PORT), ProxyHandler).serve_forever()
