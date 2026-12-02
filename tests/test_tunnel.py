"""Testy generatora profilu i diagnostyki tunelu (bez konta OpenAI)."""

from __future__ import annotations

import pytest

from tunnel import TunnelProfile, run_checks
from tunnel.config import TUNNEL_ID_RE

VALID_ID = "tunnel_0123456789abcdef0123456789abcdef"


def test_valid_profile_has_no_secrets():
    profile = TunnelProfile(tunnel_id=VALID_ID)
    profile.validate()
    yaml = profile.to_yaml()
    assert f"tunnel_id: {VALID_ID}" in yaml
    assert "api_key: env:CONTROL_PLANE_API_KEY" in yaml
    assert "http://127.0.0.1:8766/mcp" in yaml
    assert "X-API-Key: env:OMNI_BRIDGE_TOKEN" in yaml
    assert "sk-" not in yaml


def test_rejects_public_bind_and_literal_secret():
    with pytest.raises(ValueError, match="localhost"):
        TunnelProfile(tunnel_id=VALID_ID, mcp_url="http://0.0.0.0:8766/mcp").validate()
    with pytest.raises(ValueError, match="env:"):
        TunnelProfile(tunnel_id=VALID_ID, api_key_ref="sk-literal").validate()
    with pytest.raises(ValueError, match="tunnel_id"):
        TunnelProfile(tunnel_id="wrong").validate()


def test_tunnel_id_pattern():
    assert TUNNEL_ID_RE.match(VALID_ID)
    assert TUNNEL_ID_RE.match("tunnel_abcd_0123456789abcdef0123456789abcdef")
    assert not TUNNEL_ID_RE.match("tunnel_short")


def test_run_checks_mark_chatgpt_as_untested():
    result = run_checks(TunnelProfile(tunnel_id=VALID_ID))
    assert result["local_ready"] in (True, False)
    assert result["chatgpt_connection"]["tested"] is False
    assert result["chatgpt_connection"]["status"] == "untested"
    assert result["profile_yaml"]
    assert any("doctor" in c for c in result["next_commands"])
