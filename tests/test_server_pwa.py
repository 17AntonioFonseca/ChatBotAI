"""Instalação como app: o manifesto, os ícones e o service worker têm de estar certos e ser bem servidos."""

import json
import re
import shutil
import struct
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from docuchat.config import Settings
from server.app import create_app

WEB = Path(__file__).resolve().parent.parent / "web"


@pytest.fixture
def client(tmp_path):
    dist = tmp_path / "dist"
    shutil.copytree(WEB / "public", dist)
    shutil.copy(WEB / "index.html", dist)
    (dist / "assets").mkdir()
    return TestClient(create_app(Settings(api_key="k", home=tmp_path / "lib"), static_dir=dist, push_interval=None))


def png_size(data: bytes) -> str:
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    return "{}x{}".format(*struct.unpack(">II", data[16:24]))


def test_manifest_is_installable(client):
    r = client.get("/manifest.webmanifest")
    assert r.headers["content-type"].startswith("application/manifest+json")
    m = r.json()
    assert m["id"] == m["start_url"] == m["scope"] == "/" and m["display"] == "standalone"
    assert {(i["sizes"], i["purpose"]) for i in m["icons"]} >= {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")}
    for icon in m["icons"]:
        assert png_size(client.get(icon["src"]).content) == icon["sizes"]


def test_iphone_icon_is_a_png(client):
    href = re.search(r'rel="apple-touch-icon" href="([^"]+)"', client.get("/").text)[1]
    assert png_size(client.get(href).content) == "180x180"


def test_files_the_service_worker_stores_exist(client):
    r = client.get("/sw.js")
    assert r.headers["cache-control"] == "no-cache"
    for path in json.loads(re.search(r"const BASE = (\[.*?\]);", r.text)[1]):
        assert client.get(path).status_code == 200, path


def test_missing_file_is_404_but_app_routes_open_the_page(client):
    assert client.get("/nao-existe.png").status_code == 404
    assert "<html" in client.get("/agenda").text
