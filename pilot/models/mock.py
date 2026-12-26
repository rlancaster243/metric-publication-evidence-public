"""Offline clients: scripted mock, strict cassette replay, cassette recorder (brief §4.2).

Cassette format, one file per request: `<dir>/<request_sha256>.json` holding the
canonical JSON of {"request": Request.canonical(), "response": Response.to_dict()}
plus optional extra keys (the Gemini decision adapter stores "questions").

Replay is a strict match. A missing file, or a stored request whose canonical
hash differs from the live request's, raises CassetteMiss. CassetteClient never
constructs or calls a live client or transport.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from pilot.canonical import canonical_bytes, sha256_hex
from pilot.models.base import CassetteMiss, ModelClient, Request, Response

RESERVED_CASSETTE_KEYS = ("request", "response")


def cassette_path(directory: str | Path, req: Request) -> Path:
    return Path(directory) / f"{req.request_sha256()}.json"


def _refuse_constant(const: str) -> Any:
    raise ValueError(f"non-finite JSON constant refused: {const}")


def load_cassette(path: str | Path) -> dict:
    with open(path, "rb") as fh:
        data = json.loads(fh.read().decode("utf-8"), parse_constant=_refuse_constant)
    if not isinstance(data, dict) or "request" not in data or "response" not in data:
        raise CassetteMiss(f"malformed cassette: {Path(path).name}")
    return data


class MockClient:
    """Returns scripted responses in order and records every request.

    A script item that is an exception instance is raised instead of returned.
    """

    def __init__(self, script: Iterable[Response | BaseException] = ()):
        self._script = list(script)
        self.requests: list[Request] = []

    def complete(self, req: Request) -> Response:
        self.requests.append(req)
        if not self._script:
            raise IndexError("MockClient script exhausted")
        item = self._script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


class CassetteClient:
    """Strict replay from a cassette directory. Never falls back to live."""

    def __init__(self, directory: str | Path):
        self.directory = Path(directory)

    def complete(self, req: Request) -> Response:
        key = req.request_sha256()
        path = self.directory / f"{key}.json"
        if not path.is_file():
            raise CassetteMiss(f"no cassette for request_sha256 {key}")
        try:
            data = load_cassette(path)
        except (ValueError, UnicodeDecodeError) as exc:
            raise CassetteMiss(f"unreadable cassette for request_sha256 {key}: {type(exc).__name__}") from None
        if sha256_hex(data["request"]) != key:
            raise CassetteMiss(f"cassette {key}.json holds a different request")
        try:
            return Response.from_dict(data["response"])
        except (KeyError, TypeError, ValueError) as exc:
            raise CassetteMiss(f"cassette {key}.json has a malformed response: {type(exc).__name__}") from None


class RecordingClient:
    """Writes a cassette for whatever `inner` returns. Phase 1 tests use MockClient as inner.

    `extra(req)` may return extra JSON keys to store (not "request"/"response").
    An existing cassette with different bytes is never overwritten.
    """

    def __init__(
        self,
        inner: ModelClient,
        directory: str | Path,
        extra: Callable[[Request], Mapping[str, Any]] | None = None,
    ):
        self.inner = inner
        self.directory = Path(directory)
        self.extra = extra

    def complete(self, req: Request) -> Response:
        resp = self.inner.complete(req)
        record: dict[str, Any] = {}
        if self.extra is not None:
            for k, v in dict(self.extra(req)).items():
                if k in RESERVED_CASSETTE_KEYS:
                    raise ValueError(f"extra cassette key {k!r} is reserved")
                record[k] = v
        record["request"] = req.canonical()
        record["response"] = resp.to_dict()
        data = canonical_bytes(record)
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{req.request_sha256()}.json"
        if path.exists():
            if path.read_bytes() != data:
                raise FileExistsError(f"cassette {path.name} exists with different content")
            return resp
        fd, tmp = tempfile.mkstemp(dir=self.directory, prefix=".cassette-", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        return resp
