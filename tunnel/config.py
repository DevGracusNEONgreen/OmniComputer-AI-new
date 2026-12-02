"""Generator profilu tunnel-client — bez żadnych sekretów w repozytorium.

Oficjalny klient: https://github.com/openai/tunnel-client
Dokumentacja: https://developers.openai.com/api/docs/guides/secure-mcp-tunnels
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

TUNNEL_ID_RE = re.compile(r"^tunnel_(?:[a-z0-9]{4}_)?[a-z0-9]{32}$")


@dataclass
class TunnelProfile:
    tunnel_id: str
    mcp_url: str = "http://127.0.0.1:8766/mcp"
    api_key_ref: str = "env:CONTROL_PLANE_API_KEY"
    bridge_token_ref: str = "env:OMNI_BRIDGE_TOKEN"
    health_addr: str = "127.0.0.1:8080"

    def validate(self) -> None:
        if not TUNNEL_ID_RE.match(self.tunnel_id):
            raise ValueError(
                "Nieprawidłowy tunnel_id — oczekiwano 'tunnel_<32 znaki>' "
                "(opcjonalnie z przestrzenią nazw)."
            )
        parsed = urlparse(self.mcp_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
            raise ValueError("MCP_SERVER_URL musi wskazywać na http://127.0.0.1 lub http://localhost")
        if not self.api_key_ref.startswith(("env:", "file:")):
            raise ValueError("Klucz API tunnel-client musi być referencją env: lub file: — nigdy literalem")
        if self.bridge_token_ref and not self.bridge_token_ref.startswith(("env:", "file:")):
            raise ValueError("Token Bridge musi być referencją env: lub file:")

    def to_yaml(self) -> str:
        """Zwraca profil YAML z referencjami do sekretów (nie z wartościami)."""
        self.validate()
        lines = [
            "# Wygenerowany przez OmniComputer Bridge — nie commituj plików z sekretami.",
            "config_version: 1",
            "control_plane:",
            f"  tunnel_id: {self.tunnel_id}",
            f"  api_key: {self.api_key_ref}",
            "mcp:",
            "  server_urls:",
            "    - channel: main",
            f"      url: {self.mcp_url}",
            "  oauth_discovery: disabled  # lokalny MCP używa tokenu X-API-Key",
            "  extra_headers:",
        ]
        if self.bridge_token_ref:
            lines.append(f"    X-API-Key: {self.bridge_token_ref}")
        else:
            lines.append("    # X-API-Key: env:OMNI_BRIDGE_TOKEN")
        lines.extend(
            [
                "health:",
                f"  listen_addr: {self.health_addr}",
                "log:",
                "  level: info",
                "",
            ]
        )
        return "\n".join(lines)

    def commands(self) -> list[str]:
        self.validate()
        return [
            "tunnel-client help quickstart",
            "tunnel-client doctor --profile-file ./tunnel-profile.yaml --explain",
            "tunnel-client run --profile-file ./tunnel-profile.yaml",
            "tunnel-client health --url http://127.0.0.1:8080 --json",
            "tunnel-client runtimes status <alias>   # tylko przy zarządzanym runtimes connect",
        ]
