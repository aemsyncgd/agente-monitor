import json

import pytest
from fastapi.testclient import TestClient

from src.api.routes import tv_screens
from src.api.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        tv_screens, "screens_file", lambda: tmp_path / "tv_screens.json"
    )
    return TestClient(app)


def test_get_seeds_two_builtin_screens(client, tmp_path):
    response = client.get("/api/tv/screens")
    assert response.status_code == 200
    screens = response.json()["screens"]
    assert len(screens) == 2
    assert [screen["id"] for screen in screens] == ["backbone", "olts"]
    assert all(screen["builtin"] is True for screen in screens)
    assert (tmp_path / "tv_screens.json").exists()


def test_put_round_trip_preserves_widgets(client):
    document = {
        "version": 1,
        "updatedAt": "2026-12-10T00:00:00Z",
        "screens": [
            {
                "id": "mi-pantalla",
                "name": "Mi pantalla",
                "builtin": False,
                "columns": 12,
                "createdAt": "2026-12-10T00:00:00Z",
                "updatedAt": "2026-12-10T00:00:00Z",
                "widgets": [
                    {
                        "id": "w1",
                        "kind": "kpi",
                        "title": "Salud",
                        "layout": {"x": 0, "y": 0, "w": 3, "h": 2},
                        "binding": {"source": "summary", "item": "health"},
                        "params": {},
                    }
                ],
            }
        ],
    }

    response = client.put("/api/tv/screens", json=document)
    assert response.status_code == 200

    restored = client.get("/api/tv/screens")
    assert restored.status_code == 200
    screens = restored.json()["screens"]
    assert len(screens) == 1
    assert screens[0]["builtin"] is False
    widget = screens[0]["widgets"][0]
    assert widget["kind"] == "kpi"
    assert widget["layout"] == {"x": 0, "y": 0, "w": 3, "h": 2}
    assert widget["binding"]["source"] == "summary"
    assert widget["binding"]["item"] == "health"


def test_put_rejects_invalid_widget(client, tmp_path):
    # Seed the file first so we can assert an invalid PUT leaves it untouched.
    assert client.get("/api/tv/screens").status_code == 200
    path = tmp_path / "tv_screens.json"

    document = {
        "version": 1,
        "screens": [
            {
                "id": "bad",
                "name": "Bad",
                "widgets": [
                    {
                        "id": "w1",
                        "kind": "no-existe",
                        "title": "Bad",
                        "layout": {"x": 0, "y": 0, "w": 3, "h": 2},
                        "binding": {"source": "summary", "item": "health"},
                    }
                ],
            }
        ],
    }

    response = client.put("/api/tv/screens", json=document)
    assert response.status_code == 422

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [screen["id"] for screen in saved["screens"]] == ["backbone", "olts"]
    assert all(screen["builtin"] for screen in saved["screens"])


def test_get_recovers_from_corrupt_file(client, tmp_path):
    path = tmp_path / "tv_screens.json"
    path.write_text("{", encoding="utf-8")

    response = client.get("/api/tv/screens")
    assert response.status_code == 200
    assert [screen["id"] for screen in response.json()["screens"]] == [
        "backbone",
        "olts",
    ]

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [screen["id"] for screen in saved["screens"]] == ["backbone", "olts"]
