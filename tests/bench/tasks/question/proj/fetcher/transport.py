import socket
from urllib.parse import urlparse


def send(url, timeout):
    u = urlparse(url)
    with socket.create_connection((u.hostname, u.port or 80), timeout=timeout) as s:
        s.sendall(f"GET {u.path or '/'} HTTP/1.0\r\nHost: {u.hostname}\r\n\r\n".encode())
        chunks = []
        while True:
            part = s.recv(65536)
            if not part:
                return b"".join(chunks)
            chunks.append(part)
