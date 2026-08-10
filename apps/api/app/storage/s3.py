"""S3-compatible object storage via presigned-style REST calls.

Implemented with httpx + AWS SigV4 to avoid a hard boto3 dependency.
Works against AWS S3 and MinIO. Requires S3_* environment variables.
"""
from __future__ import annotations

import datetime
import hashlib
import hmac
from urllib.parse import quote

import httpx

from app.storage.base import FileStorage


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


class S3Storage(FileStorage):
    def __init__(self, *, endpoint: str, access_key: str, secret_key: str, bucket: str, region: str = "us-east-1"):
        if not endpoint or not access_key or not secret_key:
            raise ValueError("S3 storage requires S3_ENDPOINT, S3_ACCESS_KEY and S3_SECRET_KEY")
        self._endpoint = endpoint.rstrip("/")
        self._access_key = access_key
        self._secret_key = secret_key
        self._bucket = bucket
        self._region = region

    def _request(self, method: str, key: str, body: bytes = b"", content_type: str = "") -> httpx.Response:
        now = datetime.datetime.now(datetime.timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        host = self._endpoint.split("://", 1)[-1]
        canonical_uri = f"/{self._bucket}/{quote(key)}"
        payload_hash = hashlib.sha256(body).hexdigest()

        headers = {
            "host": host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
        }
        if content_type:
            headers["content-type"] = content_type
        signed_headers = ";".join(sorted(headers))
        canonical_headers = "".join(f"{k}:{headers[k]}\n" for k in sorted(headers))
        canonical_request = (
            f"{method}\n{canonical_uri}\n\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
        )
        scope = f"{date_stamp}/{self._region}/s3/aws4_request"
        string_to_sign = (
            f"AWS4-HMAC-SHA256\n{amz_date}\n{scope}\n"
            + hashlib.sha256(canonical_request.encode()).hexdigest()
        )
        signing_key = _sign(
            _sign(_sign(_sign(f"AWS4{self._secret_key}".encode(), date_stamp), self._region), "s3"),
            "aws4_request",
        )
        signature = hmac.new(signing_key, string_to_sign.encode(), hashlib.sha256).hexdigest()
        headers["Authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self._access_key}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        response = httpx.request(
            method, f"{self._endpoint}{canonical_uri}", content=body or None, headers=headers, timeout=60
        )
        response.raise_for_status()
        return response

    def save(self, key: str, data: bytes, content_type: str) -> None:
        self._request("PUT", key, body=data, content_type=content_type)

    def load(self, key: str) -> bytes:
        return self._request("GET", key).content

    def delete(self, key: str) -> None:
        self._request("DELETE", key)
