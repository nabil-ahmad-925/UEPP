"""Deterministic ids, so that a retried stage upserts the same rows."""
import hashlib
import uuid

_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "uepp")


def make_id(*parts: object) -> str:
    return str(uuid.uuid5(_NAMESPACE, "\x1f".join(str(p) for p in parts)))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
