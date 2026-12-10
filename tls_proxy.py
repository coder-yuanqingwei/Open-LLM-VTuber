#!/usr/bin/env python3
"""轻量 TLS 代理：为局域网手机访问提供 HTTPS（浏览器麦克风权限要求安全上下文）。

用法：python3 tls_proxy.py [监听端口，默认 8443] [上游端口，默认 12393]
证书位于 certs/cert.pem + certs/key.pem（自签，含局域网 IP SAN）。
"""
import asyncio
import os
import ssl
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CERT = os.path.join(BASE_DIR, "certs", "cert.pem")
KEY = os.path.join(BASE_DIR, "certs", "key.pem")


async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except Exception:
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def handle(client_reader, client_writer, upstream_port):
    try:
        up_reader, up_writer = await asyncio.open_connection("127.0.0.1", upstream_port)
    except Exception:
        client_writer.close()
        return
    await asyncio.gather(
        pipe(client_reader, up_writer),
        pipe(up_reader, client_writer),
    )


async def main():
    listen_port = int(sys.argv[1]) if len(sys.argv) > 1 else 8443
    upstream_port = int(sys.argv[2]) if len(sys.argv) > 2 else 12393

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(CERT, KEY)

    async def handler(r, w):
        await handle(r, w, upstream_port)

    server = await asyncio.start_server(handler, "0.0.0.0", listen_port, ssl=ctx)
    print(f"TLS proxy: https://0.0.0.0:{listen_port} -> http://127.0.0.1:{upstream_port}", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
