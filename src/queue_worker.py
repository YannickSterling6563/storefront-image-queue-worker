"""Queue-paced release planning for a storefront image backlog."""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.status = status
        self.detail = detail


class InfraiClient:
    base_url = "https://api.infrai.cc/v1"

    def __init__(self, key: str, opener: Any = urllib.request.urlopen):
        self.key = key
        self.opener = opener

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + path,
            data=payload,
            method=method,
            headers={
                "Authorization": f"Bearer {self.key}",
                "Content-Type": "application/json",
            },
        )
        for attempt in range(3):
            try:
                response = self.opener(request)
                raw = response.read().decode("utf-8")
                status = response.status
                headers = response.headers
            except urllib.error.HTTPError as error:
                raw = error.read().decode("utf-8")
                status = error.code
                headers = error.headers
            envelope = json.loads(raw)
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            if status == 429 and attempt < 2:
                retry_after = headers.get("Retry-After")
                time.sleep(float(retry_after) if retry_after else 2**attempt)
                continue
            if status >= 500:
                raise InfraiError("UPSTREAM_RESPONSE", envelope, status)
            return envelope
        raise InfraiError("RETRY_LIMIT", {"status": status}, status)

    def image_batch_status(self, batch_id: str) -> dict[str, Any]:
        return self.request("GET", f"/image/batch/status/{batch_id}")


@dataclass(frozen=True)
class ReleaseRequest:
    release: str
    image_ids: tuple[str, ...]
    queue: str


def release_plan(request: ReleaseRequest) -> list[dict[str, str]]:
    if not request.release.strip() or not request.queue.strip() or not request.image_ids:
        return []
    if any(not image_id.strip() for image_id in request.image_ids):
        return []
    return [{"release": request.release, "image_id": image_id} for image_id in request.image_ids]


def publish_release(client: InfraiClient, request: ReleaseRequest) -> list[dict[str, Any]]:
    messages = release_plan(request)
    return [
        client.request("POST", "/queue/publish", {"queue": request.queue, "payload": message})
        for message in messages
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Publish a storefront image release slice")
    parser.add_argument("--release", required=True)
    parser.add_argument("--images", required=True)
    parser.add_argument("--queue", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    request = ReleaseRequest(args.release, tuple(args.images.split(",")), args.queue)
    messages = release_plan(request)
    if not messages:
        raise SystemExit("release needs a name, queue, and non-empty image ids")
    if args.dry_run:
        print(json.dumps({"release": request.release, "messages": messages}))
        return
    key = os.environ.get("INFRAI_API_KEY")
    if not key:
        raise SystemExit("INFRAI_API_KEY is required for a live run")
    results = publish_release(InfraiClient(key), request)
    print(json.dumps({"release": request.release, "published": results}))


if __name__ == "__main__":
    main()
