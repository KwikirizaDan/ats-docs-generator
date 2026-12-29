"""Private file storage on local disk (a Docker volume in production). Nothing here is served."""

import shutil
import uuid
from pathlib import Path


class PrivateStorage:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()

    def _user_dir(self, user_id: int) -> Path:
        return self.root / "users" / str(int(user_id))

    def save(self, user_id: int, kind: str, ext: str, data: bytes) -> str:
        """Store bytes under a random name. Returns a path relative to the root."""
        folder = self._user_dir(user_id) / kind
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{uuid.uuid4().hex}{ext}"
        path.write_bytes(data)
        return path.relative_to(self.root).as_posix()

    def read(self, relative: str) -> bytes:
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("path escapes storage root")
        return path.read_bytes()

    def delete_user(self, user_id: int) -> None:
        shutil.rmtree(self._user_dir(user_id), ignore_errors=True)
