"""Menedżer plików z sandboxem — żadna operacja nie wychodzi poza workspace."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..config import Settings
from ..security.audit import AuditLog
from ..security.permissions import PermissionDenied, PermissionManager


class FileManager:
    def __init__(self, settings: Settings, permissions: PermissionManager, audit: AuditLog):
        self.settings = settings
        self.permissions = permissions
        self.audit = audit
        self.workspace = settings.workspace_dir.resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)

    def resolve(self, path: str) -> Path:
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = self.workspace / candidate
        resolved = candidate.resolve()
        if not resolved.is_relative_to(self.workspace):
            raise PermissionDenied(
                f"Ścieżka {path!r} wykracza poza workspace {self.workspace}", "file_write"
            )
        return resolved

    def list(self, path: str = ".") -> list[dict[str, Any]]:
        self.permissions.check("file_list", {"path": path})
        directory = self.resolve(path)
        if not directory.exists() or not directory.is_dir():
            raise FileNotFoundError(f"Katalog nie istnieje: {directory}")
        items = []
        for entry in sorted(directory.iterdir(), key=lambda p: p.name.lower()):
            stat = entry.stat()
            items.append(
                {
                    "name": entry.name,
                    "path": str(entry.relative_to(self.workspace)),
                    "type": "directory" if entry.is_dir() else "file",
                    "size": stat.st_size if entry.is_file() else 0,
                    "modified": stat.st_mtime,
                }
            )
        self.audit.record("file.list", params={"path": path}, result={"count": len(items)})
        return items

    def read(self, path: str, max_bytes: int = 200_000) -> dict[str, Any]:
        self.permissions.check("file_read", {"path": path})
        target = self.resolve(path)
        if not target.is_file():
            raise FileNotFoundError(f"Plik nie istnieje: {target}")
        size = target.stat().st_size
        data = target.read_bytes()[:max_bytes]
        self.audit.record("file.read", params={"path": path}, result={"bytes": size})
        return {
            "path": str(target.relative_to(self.workspace)),
            "size": size,
            "truncated": size > max_bytes,
            "content": data.decode("utf-8", errors="replace"),
        }

    def write(self, path: str, content: str, overwrite: bool = False, confirm: bool = False, actor: str = "local") -> dict[str, Any]:
        exists = self.resolve(path).exists()
        if exists and overwrite:
            # Nadpisanie traktujemy jako operację destrukcyjną — wymaga confirm=true.
            self.permissions.check("file_delete", {"path": path, "confirm": confirm}, actor=actor)
        else:
            self.permissions.check("file_write", {"path": path}, actor=actor)
        target = self.resolve(path)
        if target.exists() and not overwrite:
            raise FileExistsError(f"Plik już istnieje: {target} (ustaw overwrite=true)")
        target.parent.mkdir(parents=True, exist_ok=True)
        data = content.encode("utf-8")
        target.write_bytes(data)
        result = {
            "path": str(target.relative_to(self.workspace)),
            "absolute": str(target),
            "bytes": len(data),
            "created": not exists,
        }
        self.audit.record(
            "file.write", category="file_write", params={"path": path},
            result=result, risk="medium", actor=actor,
        )
        return result

    def append(self, path: str, content: str, actor: str = "local") -> dict[str, Any]:
        self.permissions.check("file_write", {"path": path}, actor=actor)
        target = self.resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        data = content.encode("utf-8")
        existed = target.exists()
        with target.open("ab") as fh:
            fh.write(data)
        result = {
            "path": str(target.relative_to(self.workspace)),
            "bytes": len(data),
            "created": not existed,
        }
        self.audit.record("file.append", category="file_write", params={"path": path}, result=result, actor=actor)
        return result

    def mkdir(self, path: str, actor: str = "local") -> dict[str, Any]:
        self.permissions.check("file_write", {"path": path}, actor=actor)
        target = self.resolve(path)
        target.mkdir(parents=True, exist_ok=True)
        result = {"path": str(target.relative_to(self.workspace)), "created": True}
        self.audit.record("file.mkdir", category="file_write", params={"path": path}, result=result, actor=actor)
        return result

    def delete(self, path: str, confirm: bool = False, actor: str = "local") -> dict[str, Any]:
        self.permissions.check("file_delete", {"path": path, "confirm": confirm}, actor=actor)
        target = self.resolve(path)
        if not target.exists():
            raise FileNotFoundError(f"Nie ma takiego pliku: {target}")
        if target == self.workspace:
            raise PermissionDenied("Nie można usunąć całego workspace", "destructive")
        if target.is_dir():
            if any(target.iterdir()):
                raise ValueError("Katalog nie jest pusty — użyj bardziej precyzyjnej ścieżki")
            target.rmdir()
        else:
            target.unlink()
        result = {"path": path, "deleted": True}
        self.audit.record(
            "file.delete", category="destructive", params={"path": path, "confirm": confirm},
            result=result, risk="high", actor=actor, approved_by=actor if confirm else None,
        )
        return result
