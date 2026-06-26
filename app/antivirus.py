from __future__ import annotations

import os
import socket
import struct


class AntivirusUnavailable(RuntimeError):
    pass


class MalwareDetected(RuntimeError):
    pass


def scan_bytes(content: bytes) -> None:
    host = os.getenv("CLAMAV_HOST", "").strip()
    port = int(os.getenv("CLAMAV_PORT", "3310"))
    required = os.getenv("VIRUS_SCAN_REQUIRED", "false").lower() == "true"
    if not host:
        if required:
            raise AntivirusUnavailable("CLAMAV_HOST is required")
        return
    try:
        with socket.create_connection((host, port), timeout=10) as client:
            client.sendall(b"zINSTREAM\0")
            view = memoryview(content)
            chunk_size = 1024 * 1024
            for offset in range(0, len(content), chunk_size):
                chunk = view[offset : offset + chunk_size]
                client.sendall(struct.pack(">I", len(chunk)))
                client.sendall(chunk)
            client.sendall(struct.pack(">I", 0))
            response = client.recv(4096).decode("utf-8", errors="replace")
    except OSError as exc:
        if required:
            raise AntivirusUnavailable("ClamAV scanner is unavailable") from exc
        return
    if "FOUND" in response:
        raise MalwareDetected(response.strip())
    if "OK" not in response and required:
        raise AntivirusUnavailable(f"Unexpected ClamAV response: {response.strip()}")
