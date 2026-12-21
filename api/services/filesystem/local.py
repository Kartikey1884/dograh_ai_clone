import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, BinaryIO, Dict, Optional

import aiofiles

from api.constants import BACKEND_API_ENDPOINT

from .base import BaseFileSystem


class LocalFileSystem(BaseFileSystem):
    """Local filesystem storage implementation with FastAPI upload/download URLs."""

    def __init__(self, base_path: str):
        self.base_path = os.path.abspath(base_path)
        os.makedirs(self.base_path, exist_ok=True)

    def _get_full_path(self, file_path: str) -> str:
        full_path = os.path.abspath(os.path.join(self.base_path, file_path))
        if not full_path.startswith(self.base_path):
            raise ValueError(f"Invalid file path: {file_path}")
        return full_path

    async def acreate_file(self, file_path: str, content: BinaryIO) -> bool:
        try:
            full_path = self._get_full_path(file_path)
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            data = await content.read()
            async with aiofiles.open(full_path, "wb") as f:
                await f.write(data)
            return True
        except Exception:
            return False

    async def aupload_file(self, local_path: str, destination_path: str) -> bool:
        try:
            full_dest_path = self._get_full_path(destination_path)
            os.makedirs(os.path.dirname(full_dest_path), exist_ok=True)
            async with (
                aiofiles.open(local_path, "rb") as src,
                aiofiles.open(full_dest_path, "wb") as dst,
            ):
                await dst.write(await src.read())
            return True
        except Exception:
            return False

    async def aget_signed_url(
        self,
        file_path: str,
        expiration: int = 3600,
        force_inline: bool = False,
        use_internal_endpoint: bool = False,
    ) -> Optional[str]:
        full_path = self._get_full_path(file_path)
        if not os.path.exists(full_path):
            return None
        base = BACKEND_API_ENDPOINT.rstrip("/")
        suffix = "?inline=true" if force_inline else ""
        return f"{base}/api/v1/storage/local/{file_path.lstrip('/')}{suffix}"

    async def aget_file_metadata(self, file_path: str) -> Optional[Dict[str, Any]]:
        try:
            full_path = self._get_full_path(file_path)
            if not os.path.exists(full_path):
                return None
            stat = os.stat(full_path)
            return {
                "size": stat.st_size,
                "created_at": datetime.fromtimestamp(stat.st_ctime, tz=UTC),
                "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=UTC),
                "etag": None,
                "content_type": None,
                "storage_class": "local",
            }
        except Exception:
            return None

    async def aget_presigned_put_url(
        self,
        file_path: str,
        expiration: int = 900,
        content_type: str = "application/octet-stream",
        max_size: int = 10_485_760,
    ) -> Optional[str]:
        base = BACKEND_API_ENDPOINT.rstrip("/")
        return f"{base}/api/v1/storage/local/{file_path.lstrip('/')}"

    async def adownload_file(self, source_path: str, local_path: str) -> bool:
        try:
            full_src = self._get_full_path(source_path)
            if not os.path.exists(full_src):
                return False
            Path(local_path).parent.mkdir(parents=True, exist_ok=True)
            async with (
                aiofiles.open(full_src, "rb") as src,
                aiofiles.open(local_path, "wb") as dst,
            ):
                await dst.write(await src.read())
            return True
        except Exception:
            return False

    async def acopy_file(self, source_path: str, destination_path: str) -> bool:
        try:
            full_src = self._get_full_path(source_path)
            full_dst = self._get_full_path(destination_path)
            if not os.path.exists(full_src):
                return False
            os.makedirs(os.path.dirname(full_dst), exist_ok=True)
            shutil.copy2(full_src, full_dst)
            return True
        except Exception:
            return False

    async def adelete_file(self, file_path: str) -> bool:
        try:
            full_path = self._get_full_path(file_path)
            if os.path.exists(full_path):
                os.unlink(full_path)
            return True
        except Exception:
            return False
