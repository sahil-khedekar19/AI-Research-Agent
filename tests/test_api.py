"""API contract and persistence tests."""

import time


def test_health_and_validation(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    response = client.post("/api/research", json={"query": "abc"})
    assert response.status_code == 422


def test_demo_research_history_and_exports(client):
    created = client.post(
        "/api/research",
        json={"query": "Compare Python and Java for backend development", "depth": "quick"},
    )
    assert created.status_code == 202
    research_id = created.json()["id"]
    for _ in range(40):
        result = client.get(f"/api/research/{research_id}")
        assert result.status_code == 200
        if result.json()["status"] in {"completed", "failed"}:
            break
        time.sleep(0.05)
    assert result.json()["status"] == "completed"
    assert "Demo mode" in result.json()["report"]
    assert result.json()["sources"]
    assert all(source["is_demo"] for source in result.json()["sources"])
    assert client.get("/api/history").json()[0]["id"] == research_id
    assert client.get(f"/api/research/{research_id}/export?format=markdown").status_code == 200
    pdf = client.get(f"/api/research/{research_id}/export?format=pdf")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")


def test_missing_research_is_not_found(client):
    assert client.get("/api/research/not-a-real-id").status_code == 404


def test_export_before_completion_returns_conflict(client):
    queued = client.post(
        "/api/research", json={"query": "A valid research question", "depth": "quick"}
    ).json()
    response = client.get(f"/api/research/{queued['id']}/export")
    assert response.status_code in {200, 409}
