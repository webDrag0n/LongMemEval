#!/usr/bin/env python3
"""正向代理（HTTP CONNECT 隧道）：手机全部流量经电脑转发到外网。

用途：手机 BlueClaw 无法直连 https://chatgpt-api-pre.vmic.xyz，
但电脑可以。手机把系统 HTTP 代理指向本代理，本代理用 CONNECT
建立到目标的 TCP 隧道，TLS 在手机↔上游之间端到端（本代理不解密，
无需安装 MITM 证书）。

网络路径：
  手机(设置全局代理 → localhost:8889)
    → adb reverse tcp:8889 → 电脑本代理:8889
    → 电脑直连 https://chatgpt-api-pre.vmic.xyz:443

支持：
  - CONNECT 方法（HTTPS 隧道，双向裸 TCP 转发）
  - 普通 HTTP 方法（GET/POST 等，直接转发）

用法：
  python3 scripts/forward_proxy.py --port 8889

配套：
  adb reverse tcp:8889 tcp:8889
  adb shell settings put global http_proxy localhost:8889
  # 撤销：adb shell settings put global http_proxy :0
"""

from __future__ import annotations

import argparse
import logging
import select
import socket
import threading
from urllib.parse import urlsplit

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("forward_proxy")

BUFSIZE = 65536
CONNECT_TIMEOUT = 30


def _recv_headers(sock: socket.socket) -> bytes:
    """读取到 \\r\\n\\r\\n（请求头结束）为止。"""
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(BUFSIZE)
        if not chunk:
            break
        data += chunk
        if len(data) > 1024 * 1024:  # 头部异常大，防御
            break
    return data


def _pipe(a: socket.socket, b: socket.socket) -> None:
    """双向转发 a<->b 直到任一端关闭。"""
    socks = [a, b]
    try:
        while True:
            r, _, x = select.select(socks, [], socks, 60)
            if x:
                break
            if not r:
                continue
            for s in r:
                other = b if s is a else a
                try:
                    data = s.recv(BUFSIZE)
                except OSError:
                    return
                if not data:
                    return
                try:
                    other.sendall(data)
                except OSError:
                    return
    finally:
        for s in socks:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                s.close()
            except OSError:
                pass


def _handle_connect(client: socket.socket, target: str) -> None:
    """CONNECT host:port —— 建立隧道。"""
    host, _, port_s = target.partition(":")
    port = int(port_s or 443)
    try:
        upstream = socket.create_connection((host, port), timeout=CONNECT_TIMEOUT)
    except OSError as e:
        logger.error("CONNECT %s:%d 失败: %s", host, port, e)
        client.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
        client.close()
        return
    client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
    logger.info("CONNECT %s:%d 隧道建立", host, port)
    _pipe(client, upstream)


def _handle_plain(client: socket.socket, method: str, url: str,
                  header_blob: bytes) -> None:
    """普通 HTTP 请求：解析绝对 URL，转发到目标。"""
    parts = urlsplit(url)
    host = parts.hostname
    port = parts.port or 80
    if not host:
        client.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n")
        client.close()
        return
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query

    # 重写请求行为 origin-form（path 而非绝对 URL）
    lines = header_blob.split(b"\r\n")
    lines[0] = f"{method} {path} HTTP/1.1".encode()
    rewritten = b"\r\n".join(lines)

    try:
        upstream = socket.create_connection((host, port), timeout=CONNECT_TIMEOUT)
    except OSError as e:
        logger.error("HTTP %s %s 连接失败: %s", method, url, e)
        client.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
        client.close()
        return
    logger.info("HTTP %s %s", method, url)
    upstream.sendall(rewritten)
    _pipe(client, upstream)


def _handle_client(client: socket.socket, addr) -> None:
    try:
        blob = _recv_headers(client)
        if not blob:
            client.close()
            return
        request_line = blob.split(b"\r\n", 1)[0].decode("latin-1", "replace")
        parts = request_line.split(" ")
        if len(parts) < 3:
            client.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n")
            client.close()
            return
        method, target = parts[0], parts[1]
        if method.upper() == "CONNECT":
            _handle_connect(client, target)
        else:
            _handle_plain(client, method, target, blob)
    except Exception as e:  # noqa: BLE001
        logger.error("处理客户端 %s 出错: %s", addr, e)
        try:
            client.close()
        except OSError:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="正向代理（HTTP CONNECT 隧道）")
    parser.add_argument("--port", type=int, default=8889, help="监听端口")
    parser.add_argument("--host", default="0.0.0.0", help="监听地址")
    args = parser.parse_args()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((args.host, args.port))
    srv.listen(128)
    logger.info("正向代理已启动: %s:%d（CONNECT 隧道 + HTTP 转发）",
                args.host, args.port)
    logger.info("手机设置: adb shell settings put global http_proxy localhost:%d",
                args.port)
    try:
        while True:
            client, addr = srv.accept()
            t = threading.Thread(target=_handle_client, args=(client, addr),
                                 daemon=True)
            t.start()
    except KeyboardInterrupt:
        logger.info("代理已停止")
    finally:
        srv.close()


if __name__ == "__main__":
    main()
