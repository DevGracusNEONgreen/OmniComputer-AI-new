"""Testy API — sprawdzają rzeczywiste operacje (ekran, pliki, okna)."""

from __future__ import annotations

import base64
import io

from PIL import Image


def test_screenshot_is_real_image(client):
    response = client.post(
        "/api/computer/screenshot",
        json={"scale": 0.25, "fmt": "JPEG", "quality": 60, "save": False, "audit_log": False},
    )
    assert response.status_code == 200
    data = response.json()
    raw = base64.b64decode(data["image"])
    image = Image.open(io.BytesIO(raw))
    image.load()
    assert image.width > 100 and image.height > 100
    assert data["path"] is None
    assert data["mime"] == "image/jpeg"
    assert data["elapsed_ms"] > 0


def test_screenshot_saves_file_in_workspace(client, services):
    response = client.post("/api/computer/screenshot", json={"scale": 0.2, "name": "api_test"})
    assert response.status_code == 200
    path = response.json()["path"]
    assert path and services.settings.workspace_dir.as_posix() in path.replace("\\", "/")


def test_screen_info_and_windows(client):
    info = client.get("/api/computer/info").json()
    primary = [m for m in info["monitors"] if m.get("is_primary")]
    assert primary and primary[0]["width"] >= 800
    windows = client.get("/api/computer/windows").json()
    assert isinstance(windows, list)
    assert any(w["title"] for w in windows)


def test_vision_text_endpoint_is_honest(client):
    result = client.post("/api/vision/text", json={}).json()
    assert isinstance(result["available"], bool)
    if result["available"]:
        assert isinstance(result["text"], str)
        assert result["engine"] in {"windows-media-ocr", "tesseract"}
    else:
        assert "Brak lokalnego silnika OCR" in result["error"]
        assert isinstance(result["visual_regions"], list)


def test_vision_describe_and_regions(client):
    described = client.post("/api/vision/describe", json={}).json()
    assert described["width"] > 100 and 0 <= described["mean_brightness"] <= 255
    regions = client.post("/api/vision/regions").json()
    assert regions["count"] >= 0 and isinstance(regions["regions"], list)


def test_files_flow(client):
    client.post("/api/agent/start")
    written = client.post("/api/files/write", json={"path": "tests_api/hello.txt", "content": "hello świat"}).json()
    assert written["bytes"] == len("hello świat".encode("utf-8"))
    assert client.post("/api/files/write", json={"path": "tests_api/hello.txt", "content": "x"}).status_code == 409
    assert client.post(
        "/api/files/write", json={"path": "tests_api/hello.txt", "content": "nowa", "overwrite": True}
    ).status_code == 403
    overwrite = client.post(
        "/api/files/write", json={"path": "tests_api/hello.txt", "content": "nowa", "overwrite": True, "confirm": True}
    )
    assert overwrite.status_code == 200
    assert client.get("/api/files/read?path=tests_api/hello.txt").json()["content"] == "nowa"
    assert any(f["name"] == "hello.txt" for f in client.get("/api/files?path=tests_api").json())
    assert client.delete("/api/files?path=tests_api/hello.txt&confirm=true").status_code == 200


def test_memory_and_audit_endpoints(client):
    assert client.get("/api/memory").json() == []
    assert client.get("/api/security/audit/verify").json()["valid"] is True
    entries = client.get("/api/security/audit?limit=5").json()
    assert isinstance(entries, list) and len(entries) <= 5


def test_system_info(client):
    info = client.get("/api/system").json()
    assert info["os"]
    assert info["python"]
    assert isinstance(info["cpu_count"], int)
