"""Live HTTPS POST transport and lazy environment API-key provider.

Stdlib only (urllib). Never logs headers or secrets. Refuses non-HTTPS URLs
and non-POST methods.
"""

from __future__ import annotations

import math
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Mapping

from pilot.models.base import LiveCallRefused, RequestNotSent, Transport

DEFAULT_TIMEOUT_S = 60.0


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: it would resend the key header to another URL."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        raise urllib.error.HTTPError(req.full_url, code, "redirect refused", headers, fp)


_NO_REDIRECT_OPENER = urllib.request.build_opener(_RefuseRedirects)


def https_post_transport(
    method: str,
    url: str,
    headers: Mapping[str, str],
    body: bytes,
    timeout: float = DEFAULT_TIMEOUT_S,
) -> tuple[int, dict[str, str], bytes]:
    """Perform an HTTPS POST via urllib without logging headers or body.

    Returns (status_code, response_headers, response_body_bytes).
    HTTP error responses (4xx/5xx) are returned as status/headers/body tuples so
    the caller's retry logic can handle them. A URLError that is not an HTTPError
    (connect/send failure) is raised as RequestNotSent.
    """
    if not isinstance(method, str) or method.upper() != "POST":
        raise ValueError(f"transport only supports POST, got {method!r}")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise ValueError("transport requires an https:// URL")
    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or not math.isfinite(float(timeout))
        or float(timeout) <= 0
    ):
        raise ValueError("timeout must be a positive finite number")
    req = urllib.request.Request(
        url,
        data=bytes(body),
        headers={str(k): str(v) for k, v in headers.items()},
        method="POST",
    )
    try:
        with _NO_REDIRECT_OPENER.open(req, timeout=float(timeout)) as resp:
            status = int(resp.status)
            rheaders = {str(k): str(v) for k, v in resp.headers.items()}
            rbody = resp.read()
            return status, rheaders, rbody
    except urllib.error.HTTPError as exc:
        rheaders = {str(k): str(v) for k, v in exc.headers.items()} if exc.headers else {}
        try:
            rbody = exc.read()
        except Exception:  # noqa: BLE001
            rbody = b""
        return int(exc.code), rheaders, rbody
    except urllib.error.URLError as exc:
        # Checked against CPython 3.12/3.13 urllib.request.AbstractHTTPHandler.do_open,
        # default opener chain: URLError comes only from the connect/send phase
        # (do_open wraps h.request), so nothing reached the provider. Pre-connect
        # configuration errors (no host, unknown URL type) are unlikely because the
        # URL is an https:// code constant with a netloc; if one did occur it is
        # retried as RequestNotSent but never billed (it costs only wall time).
        # Response-phase errors (TimeoutError, RemoteDisconnected, IncompleteRead)
        # propagate raw.
        raise RequestNotSent(f"{type(exc).__name__}: {exc.reason!r}") from None


def make_https_transport(default_timeout: float = DEFAULT_TIMEOUT_S) -> Transport:
    """Return a Transport callable bound to a default timeout if caller omits or passes None."""

    def _transport(
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes,
        timeout: float,
    ) -> tuple[int, dict[str, str], bytes]:
        effective = default_timeout if timeout is None else timeout
        return https_post_transport(method, url, headers, body, effective)

    return _transport


def env_api_key_provider(
    env_var: str,
    env: Mapping[str, str] | None = None,
) -> Callable[[], str]:
    """Return a callable that reads `env_var` from the environment only when invoked."""

    def _provider() -> str:
        source = os.environ if env is None else env
        value = source.get(env_var, "")
        if not value:
            raise LiveCallRefused(f"live call refused: environment variable {env_var} is not set")
        return value

    return _provider
