"""MinIO / S3 object-storage helpers (synchronous — safe for RQ worker context)."""
from pathlib import Path

from api.core.config import get_settings


def _s3_client():
    """Return a boto3 S3 client pointed at MinIO, or None if MinIO is disabled."""
    s = get_settings()
    if not s.minio_endpoint:
        return None
    try:
        import boto3
        from botocore.config import Config as BotoConfig
    except ImportError:
        return None
    return boto3.client(
        "s3",
        endpoint_url=f"http://{s.minio_endpoint}",
        aws_access_key_id=s.minio_access_key,
        aws_secret_access_key=s.minio_secret_key,
        config=BotoConfig(signature_version="s3v4"),
        region_name="us-east-1",
    )


def _ensure_bucket(client, bucket: str) -> None:
    try:
        client.head_bucket(Bucket=bucket)
    except Exception:
        try:
            client.create_bucket(Bucket=bucket)
        except Exception:
            pass  # bucket may already exist with a race


def upload_and_sign(local_path: Path, object_key: str) -> str | None:
    """Upload *local_path* to MinIO and return a presigned GET URL.

    Returns None when MinIO is not configured (endpoint empty) or boto3 is
    unavailable — callers fall back to local-filesystem serving.
    """
    s = get_settings()
    client = _s3_client()
    if client is None:
        return None

    bucket = s.minio_bucket
    _ensure_bucket(client, bucket)
    client.upload_file(str(local_path), bucket, object_key)
    url: str = client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": object_key},
        ExpiresIn=s.minio_presigned_ttl_hours * 3600,
    )
    return url
