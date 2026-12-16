from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx


@dataclass
class InfraiError(Exception):
    code: str
    detail: dict[str, Any]
    status_code: int

    def __str__(self) -> str:
        return f"{self.code}: {self.detail.get('message', 'request rejected')}"


class InfraiStorage:
    """Small REST client whose call sites mirror the storage capability names."""

    def __init__(self, api_key: str | None = None, base_url: str = "https://api.infrai.cc") -> None:
        self.api_key = api_key or os.environ["INFRAI_API_KEY"]
        self.base_url = base_url.rstrip("/")
        self.http = httpx.Client(timeout=60.0)

    def close(self) -> None:
        self.http.close()

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        for attempt in range(4):
            try:
                response = self.http.request(
                    method=method,
                    url=self.base_url + path,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json=body,
                )
            except httpx.TransportError:
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
                continue

            envelope = response.json()
            if response.status_code == 429 and attempt < 3:
                retry_after = response.headers.get("Retry-After")
                time.sleep(float(retry_after) if retry_after else 2**attempt)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(str(error.get("code", "INFRAI_REQUEST_REJECTED")), error, response.status_code)
            if response.status_code >= 500:
                response.raise_for_status()
            return envelope.get("data") or {}
        raise RuntimeError("retry loop exhausted")

    def create_bucket(self, name: str) -> dict[str, Any]:
        return self._call("POST", "/v1/storage/bucket/create", {"name": name})

    def create_multipart(self, bucket: str, key: str, content_type: str) -> dict[str, Any]:
        return self._call(
            "POST",
            f"/v1/storage/multipart/create/{quote(bucket, safe='')}",
            {"key": key, "content_type": content_type},
        )

    def presign_part(self, upload_id: str, part_number: int) -> dict[str, Any]:
        return self._call(
            "POST",
            f"/v1/storage/multipart/presign_part/{quote(upload_id, safe='')}/{part_number}",
        )

    def complete_multipart(self, upload_id: str, parts: list[dict[str, Any]]) -> dict[str, Any]:
        return self._call(
            "POST",
            f"/v1/storage/multipart/complete/{quote(upload_id, safe='')}",
            {"parts": parts},
        )

    def abort_multipart(self, upload_id: str) -> dict[str, Any]:
        return self._call(
            "DELETE",
            f"/v1/storage/multipart/abort/{quote(upload_id, safe='')}",
        )


# Canonical call shape: infrai.storage.multipart.create
