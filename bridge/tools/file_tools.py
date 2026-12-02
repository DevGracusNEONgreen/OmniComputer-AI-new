"""Narzędzia MCP: bezpieczne przeglądanie i tworzenie plików w workspace."""

from __future__ import annotations

import json

from mcp.server.fastmcp.exceptions import ToolError


def register(mcp, ctx) -> None:
    @mcp.tool()
    def list_allowed_files(path: str = ".") -> str:
        """Wyświetla nazwy plików w dozwolonym katalogu workspace (bez ich treści)."""
        assert ctx.services.files
        try:
            items = ctx.services.files.list(path)
        except (FileNotFoundError, RuntimeError) as exc:
            raise ToolError(str(exc)) from exc
        ctx.audit("bridge.files.listed", params={"path": path}, result={"count": len(items)})
        return json.dumps(
            [{"name": i["name"], "type": i["type"], "size": i["size"]} for i in items],
            ensure_ascii=False, indent=2,
        )

    @mcp.tool()
    def read_file(path: str) -> str:
        """Czyta plik z workspace. Wymaga zgody — treść trafia do klienta AI."""
        assert ctx.services.files
        ctx.services.files.resolve(path)  # walidacja sandboxu PRZED proszeniem o zgodę
        ctx.approve(
            "file_read",
            f"Udostępnić klientowi AI zawartość pliku '{path}'? Dane opuszczą ten komputer.",
            {"path": path},
            risk="high",
        )
        assert ctx.services.files
        try:
            result = ctx.services.files.read(path, max_bytes=ctx.settings.max_read_bytes)
        except (FileNotFoundError, RuntimeError) as exc:
            raise ToolError(str(exc)) from exc
        ctx.audit("bridge.file.shared", params={"path": path}, result={"bytes": result["size"]}, risk="high")
        return result["content"]

    @mcp.tool()
    def create_file(path: str, content: str) -> str:
        """Tworzy plik w workspace po zatwierdzeniu. Nie nadpisuje istniejących plików."""
        assert ctx.services.files
        ctx.services.files.resolve(path)  # walidacja sandboxu PRZED proszeniem o zgodę
        ctx.approve(
            "file_write",
            f"Utworzyć plik workspace/{path} ({len(content)} znaków)?",
            {"path": path, "chars": len(content)},
            risk="medium",
        )
        assert ctx.services.files
        try:
            result = ctx.services.files.write(path, content, overwrite=False, actor="bridge")
        except (FileExistsError, FileNotFoundError, RuntimeError) as exc:
            raise ToolError(str(exc)) from exc
        return json.dumps(result, ensure_ascii=False)
