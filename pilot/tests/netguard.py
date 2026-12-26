"""In-process socket guard for the pilot tests. A second layer only.

The real isolation is the network namespace CI and Mesh box-verify run the tests
in (`unshare -n`, plan §d :305). block() makes socket.socket.connect,
socket.socket.connect_ex, socket.create_connection and socket.getaddrinfo raise.
"""

from __future__ import annotations

import socket

_ORIGINALS: dict[str, object] = {}


class NetworkBlocked(OSError):
    """Raised by any guarded socket entry point while the guard is on."""


def _refuse(*_args, **_kwargs):
    raise NetworkBlocked("network access is blocked in pilot tests")


def block() -> None:
    """Turn the guard on. Idempotent."""
    if _ORIGINALS:
        return
    _ORIGINALS["socket.connect"] = socket.socket.connect
    _ORIGINALS["socket.connect_ex"] = socket.socket.connect_ex
    _ORIGINALS["create_connection"] = socket.create_connection
    _ORIGINALS["getaddrinfo"] = socket.getaddrinfo
    socket.socket.connect = _refuse  # type: ignore[method-assign]
    socket.socket.connect_ex = _refuse  # type: ignore[method-assign]
    socket.create_connection = _refuse  # type: ignore[assignment]
    socket.getaddrinfo = _refuse  # type: ignore[assignment]


def unblock() -> None:
    """Restore the originals (used only by test_netguard)."""
    if not _ORIGINALS:
        return
    socket.socket.connect = _ORIGINALS.pop("socket.connect")  # type: ignore[method-assign]
    socket.socket.connect_ex = _ORIGINALS.pop("socket.connect_ex")  # type: ignore[method-assign]
    socket.create_connection = _ORIGINALS.pop("create_connection")  # type: ignore[assignment]
    socket.getaddrinfo = _ORIGINALS.pop("getaddrinfo")  # type: ignore[assignment]


def is_blocked() -> bool:
    return bool(_ORIGINALS)
