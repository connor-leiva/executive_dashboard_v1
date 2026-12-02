"""S3-compatible bytes for lesson videos.

Resolution order, first match wins:

1. ``VIDEO_S3_*`` — a dedicated bucket. This is how a Railway bucket (or any other S3 API) is
   attached without mixing classroom video into the binder's objects.
2. ``R2_*`` — the Cloudflare R2 bucket the rest of the app already uses for documents, logos
   and handouts. Production already has these set; lesson video then needs no new service.
3. A directory on disk (``VIDEO_STORAGE_DIR``, else a temp dir). Dev and tests. A deploy
   throws that directory away, which is why a deployment is expected to have a bucket.

The interface is deliberately small: put a file, head it, sign a GET or a PUT, and run an S3
multipart upload. Callers enforce who may ask. This module does not know what a lesson is.
"""
from __future__ import annotations

import os
import shutil
import tempfile

from ..config import settings

_client = None
_client_key: tuple | None = None


def reset() -> None:
    """Drop the cached client. Tests change settings between cases."""
    global _client, _client_key
    _client = None
    _client_key = None


def _dedicated() -> bool:
    return bool(settings.VIDEO_S3_ENDPOINT and settings.VIDEO_S3_BUCKET
                and settings.VIDEO_S3_ACCESS_KEY_ID and settings.VIDEO_S3_SECRET_ACCESS_KEY)


def _r2() -> bool:
    return bool(settings.R2_ACCOUNT_ID and settings.R2_BUCKET
                and settings.R2_ACCESS_KEY_ID and settings.R2_SECRET_ACCESS_KEY)


def using_s3() -> bool:
    return _dedicated() or _r2()


def backend_name() -> str:
    if _dedicated():
        return "s3"
    if _r2():
        return "r2"
    return "filesystem"


def _endpoint() -> str:
    if _dedicated():
        return settings.VIDEO_S3_ENDPOINT.rstrip("/")
    return f"https://{settings.R2_ACCOUNT_ID}.r2.cloudflarestorage.com"


def _bucket() -> str:
    if _dedicated():
        return settings.VIDEO_S3_BUCKET
    return settings.R2_BUCKET


def _style() -> str:
    style = (settings.VIDEO_S3_URL_STYLE or "path").strip().lower()
    return style if style in ("path", "virtual") else "path"


def _s3_config(addressing_style: str):
    """Same checksum rule as binder storage: R2 rejects default CRC32 checksums on HEAD."""
    from botocore.config import Config
    base = {"signature_version": "s3v4", "s3": {"addressing_style": addressing_style},
            "retries": {"max_attempts": 3}}
    try:
        return Config(**base, request_checksum_calculation="when_required",
                      response_checksum_validation="when_required")
    except TypeError:
        return Config(**base)


def client():
    """A cached boto3 client. Imported lazily so tests that never touch a bucket don't need a call."""
    global _client, _client_key
    if not using_s3():
        raise RuntimeError("object storage is not configured")
    if _dedicated():
        key = ("s3", settings.VIDEO_S3_ENDPOINT, settings.VIDEO_S3_BUCKET,
               settings.VIDEO_S3_ACCESS_KEY_ID, settings.VIDEO_S3_REGION, _style())
        access, secret, region = (settings.VIDEO_S3_ACCESS_KEY_ID,
                                  settings.VIDEO_S3_SECRET_ACCESS_KEY,
                                  settings.VIDEO_S3_REGION or "auto")
    else:
        key = ("r2", settings.R2_ACCOUNT_ID, settings.R2_BUCKET, settings.R2_ACCESS_KEY_ID)
        access, secret, region = (settings.R2_ACCESS_KEY_ID, settings.R2_SECRET_ACCESS_KEY, "auto")
    if _client is not None and _client_key == key:
        return _client
    import boto3
    _client = boto3.client(
        "s3",
        endpoint_url=_endpoint(),
        aws_access_key_id=access,
        aws_secret_access_key=secret,
        region_name=region or "auto",
        config=_s3_config(_style() if _dedicated() else "path"),
    )
    _client_key = key
    return _client


def _root() -> str:
    base = settings.VIDEO_STORAGE_DIR or os.path.join(tempfile.gettempdir(), "axcion_lesson_videos")
    os.makedirs(base, exist_ok=True)
    return base


def _local_path(key: str) -> str:
    base = os.path.realpath(_root())
    full = os.path.realpath(os.path.join(base, key))
    if full != base and not full.startswith(base + os.sep):
        raise ValueError("storage key escapes the storage root")
    return full


def put_file(key: str, path: str, content_type: str) -> None:
    """Copy a file on disk to the bucket or the local store. Streams; does not read it all."""
    if using_s3():
        client().upload_file(path, _bucket(), key, ExtraArgs={"ContentType": content_type})
        return
    dest = _local_path(key)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copyfile(path, dest)


def put_bytes(key: str, data: bytes, content_type: str) -> None:
    if using_s3():
        client().put_object(Bucket=_bucket(), Key=key, Body=data, ContentType=content_type)
        return
    dest = _local_path(key)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as fh:
        fh.write(data)


def head(key: str) -> dict | None:
    """``{"size": int, "content_type": str}`` or None when the object is absent."""
    if using_s3():
        from botocore.exceptions import ClientError
        try:
            found = client().head_object(Bucket=_bucket(), Key=key)
        except ClientError:
            return None
        return {"size": int(found.get("ContentLength") or 0),
                "content_type": found.get("ContentType") or ""}
    try:
        path = _local_path(key)
    except ValueError:
        return None
    if not os.path.isfile(path):
        return None
    return {"size": os.path.getsize(path), "content_type": ""}


def read_prefix(key: str, n: int = 32) -> bytes:
    if using_s3():
        obj = client().get_object(Bucket=_bucket(), Key=key, Range=f"bytes=0-{n - 1}")
        return obj["Body"].read()
    with open(_local_path(key), "rb") as fh:
        return fh.read(n)


def delete(key: str) -> None:
    if using_s3():
        try:
            client().delete_object(Bucket=_bucket(), Key=key)
        except Exception:
            pass
        return
    try:
        os.remove(_local_path(key))
    except OSError:
        pass


def presign_get(key: str, *, expires: int, content_type: str, filename: str) -> str:
    return client().generate_presigned_url(
        "get_object",
        Params={
            "Bucket": _bucket(),
            "Key": key,
            "ResponseContentType": content_type,
            "ResponseContentDisposition": f'inline; filename="{filename}"',
        },
        ExpiresIn=expires,
    )


def presign_put(key: str, *, expires: int, content_type: str) -> str:
    return client().generate_presigned_url(
        "put_object",
        Params={"Bucket": _bucket(), "Key": key, "ContentType": content_type},
        ExpiresIn=expires,
    )


def create_multipart(key: str, content_type: str) -> str:
    resp = client().create_multipart_upload(
        Bucket=_bucket(), Key=key, ContentType=content_type)
    return resp["UploadId"]


def presign_part(key: str, upload_id: str, number: int, *, expires: int) -> str:
    return client().generate_presigned_url(
        "upload_part",
        Params={"Bucket": _bucket(), "Key": key, "UploadId": upload_id, "PartNumber": number},
        ExpiresIn=expires,
    )


def multipart_open(key: str, upload_id: str) -> bool:
    """Whether this multipart upload still exists. A resumed upload whose id expired must start over."""
    from botocore.exceptions import ClientError
    try:
        client().list_parts(Bucket=_bucket(), Key=key, UploadId=upload_id, MaxParts=1)
        return True
    except ClientError:
        return False


def complete_multipart(key: str, upload_id: str, parts: list[dict]) -> None:
    client().complete_multipart_upload(
        Bucket=_bucket(), Key=key, UploadId=upload_id,
        MultipartUpload={"Parts": [
            {"ETag": part["etag"], "PartNumber": int(part["number"])}
            for part in sorted(parts, key=lambda p: int(p["number"]))
        ]},
    )


def abort_multipart(key: str, upload_id: str) -> None:
    from botocore.exceptions import ClientError
    try:
        client().abort_multipart_upload(Bucket=_bucket(), Key=key, UploadId=upload_id)
    except ClientError:
        pass


def open_local(key: str):
    """A binary file handle positioned at the start. Caller closes it. Filesystem backend only."""
    return open(_local_path(key), "rb")
