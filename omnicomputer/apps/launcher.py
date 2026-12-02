"""Bezpieczne uruchamianie aplikacji — wyłącznie z allowlisty, bez shell=True."""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..logging import get_logger
from ..security.audit import AuditLog
from ..security.permissions import PermissionDenied, PermissionManager

log = get_logger("apps.launcher")

CREATE_NEW_PROCESS_GROUP = 0x00000200
DETACHED_PROCESS = 0x00000008
PROCESS_TERMINATE = 0x0001


class AppLauncher:
    def __init__(self, permissions: PermissionManager, audit: AuditLog):
        self.permissions = permissions
        self.audit = audit
        self._processes: dict[int, subprocess.Popen] = {}

    def list_apps(self) -> list[dict[str, Any]]:
        return [
            {"name": name, **info, "allowed": True}
            for name, info in sorted(self.permissions.allowlist.items())
        ]

    def resolve(self, command: str) -> str | None:
        """Znajduje plik wykonywalny bez użycia powłoki."""
        if ":" in command:  # np. ms-settings: — obsłużone przez os.startfile
            return command
        found = shutil.which(command)
        if found:
            return found
        system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
        candidate = system32 / command
        if candidate.exists():
            return str(candidate)
        return None

    def launch(
        self,
        name: str,
        args: list[str] | None = None,
        actor: str = "local",
        approved_by: str | None = None,
    ) -> dict[str, Any]:
        name = name.strip().lower()
        self.permissions.check("launch_app", {"name": name}, actor=actor)
        info = self.permissions.allowlist[name]
        command = info["command"]
        args = [str(a) for a in (args or [])]
        resolved = self.resolve(command)
        if resolved is None:
            raise FileNotFoundError(f"Nie znaleziono pliku wykonywalnego: {command}")

        try:
            if ":" in command:
                os.startfile(command)  # type: ignore[attr-defined]
                pid = None
            else:
                process = subprocess.Popen(
                    [resolved, *args],
                    shell=False,
                    creationflags=CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS,
                    close_fds=True,
                )
                pid = process.pid
                self._processes[pid] = process
        except OSError as exc:
            self.audit.record(
                "app.launch", category="app", params={"name": name, "args": args},
                status="error", risk="medium", actor=actor, error=str(exc),
            )
            raise

        result = {
            "name": name, "command": command, "resolved": resolved,
            "args": args, "pid": pid, "launched": True,
        }
        self.audit.record(
            "app.launch", category="app", params={"name": name, "args": args},
            result=result, risk="medium", actor=actor, approved_by=approved_by or actor,
        )
        log.info("Uruchomiono %s (pid=%s)", name, pid)
        return result

    def terminate(self, pid: int, actor: str = "local") -> dict[str, Any]:
        """Kończy proces uruchomiony przez tego launchera (wyłącznie nasz PID)."""
        process = self._processes.get(int(pid))
        if not process:
            raise PermissionDenied(f"Proces {pid} nie został uruchomiony przez OmniComputer", "destructive")
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(PROCESS_TERMINATE, False, int(pid))
            if handle:
                kernel32.TerminateProcess(handle, 1)
                kernel32.CloseHandle(handle)
        self._processes.pop(int(pid), None)
        self.audit.record(
            "app.terminate", category="destructive", params={"pid": int(pid)},
            result={"terminated": True}, risk="high", actor=actor,
        )
        return {"pid": int(pid), "terminated": True}
