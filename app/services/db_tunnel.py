"""SSH 跳板机端口转发，用于访问内网 MySQL（支持密钥或密码）。"""
from __future__ import annotations

import socket
import subprocess
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator


@dataclass(frozen=True)
class TunnelConfig:
    jump_host: str
    jump_user: str
    jump_port: int = 22
    jump_key_path: str | None = None
    jump_password: str | None = None
    remote_host: str = "127.0.0.1"
    remote_port: int = 3306
    local_port: int = 0


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_port(port: int, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return
        except OSError:
            time.sleep(0.2)
    raise TimeoutError(f"SSH tunnel local port {port} not ready")


@contextmanager
def ssh_tunnel(cfg: TunnelConfig) -> Iterator[int]:
    local_port = cfg.local_port or _pick_free_port()

    if cfg.jump_password or not cfg.jump_key_path:
        from sshtunnel import SSHTunnelForwarder

        kwargs: dict = {
            "ssh_address_or_host": (cfg.jump_host, cfg.jump_port),
            "ssh_username": cfg.jump_user,
            "remote_bind_address": (cfg.remote_host, cfg.remote_port),
            "local_bind_address": ("127.0.0.1", local_port),
        }
        if cfg.jump_password:
            kwargs["ssh_password"] = cfg.jump_password
        if cfg.jump_key_path:
            kwargs["ssh_pkey"] = cfg.jump_key_path

        tunnel = SSHTunnelForwarder(**kwargs)
        tunnel.start()
        try:
            bound_port = int(tunnel.local_bind_port)
            _wait_port(bound_port)
            yield bound_port
        finally:
            tunnel.stop()
        return

    cmd = [
        "ssh",
        "-N",
        "-o",
        "ExitOnForwardFailure=yes",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-L",
        f"{local_port}:{cfg.remote_host}:{cfg.remote_port}",
        "-p",
        str(cfg.jump_port),
        "-i",
        cfg.jump_key_path,
        f"{cfg.jump_user}@{cfg.jump_host}",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        _wait_port(local_port)
        yield local_port
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
