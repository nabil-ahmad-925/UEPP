"""Source file storage: local directory or Supabase Storage."""
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import httpx

from uepp.config.settings import Settings
from uepp.core.errors import ConfigError


class Storage(Protocol):
    """The real code is in LocalStorage or SupabaseStorage, below."""

    def save(self, path: str, data: bytes) -> None: ...
    def load(self, path: str) -> bytes: ...
    def delete(self, path: str) -> None: ...


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def _resolve(self, path: str) -> Path:
        target = (self.root / path).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError("path escapes the storage root")
        return target

    def save(self, path: str, data: bytes) -> None:
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def load(self, path: str) -> bytes:
        return self._resolve(path).read_bytes()

    def delete(self, path: str) -> None:
        self._resolve(path).unlink(missing_ok=True)


class SupabaseStorage:
    def __init__(self, url: str, key: str, bucket: str):
        self.base = f"{url.rstrip('/')}/storage/v1/object/{bucket}"
        self.headers = {"Authorization": f"Bearer {key}", "apikey": key}

    def save(self, path: str, data: bytes) -> None:
        headers = {**self.headers, "Content-Type": "application/pdf", "x-upsert": "true"}
        httpx.post(f"{self.base}/{quote(path)}", content=data, headers=headers, timeout=120).raise_for_status()

    def load(self, path: str) -> bytes:
        response = httpx.get(f"{self.base}/{quote(path)}", headers=self.headers, timeout=120)
        response.raise_for_status()
        return response.content

    def delete(self, path: str) -> None:
        response = httpx.delete(f"{self.base}/{quote(path)}", headers=self.headers, timeout=60)
        if response.status_code != 404:   # a file that is already gone is fine
            response.raise_for_status()


def build_storage(settings: Settings) -> Storage:
    if settings.storage_backend == "local":
        return LocalStorage(settings.storage_dir)
    if not (settings.supabase_url and settings.supabase_service_key):
        raise ConfigError("Supabase storage needs UEPP_SUPABASE_URL and UEPP_SUPABASE_SERVICE_KEY")
    return SupabaseStorage(settings.supabase_url, settings.supabase_service_key, settings.storage_bucket)
