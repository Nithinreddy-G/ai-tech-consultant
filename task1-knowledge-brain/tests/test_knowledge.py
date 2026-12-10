import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient

module_path = Path(__file__).resolve().parents[1] / "app" / "main.py"
spec = importlib.util.spec_from_file_location("knowledge_main", module_path)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(module)
app = module.app


client = TestClient(app)


def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["service"] == "task1-knowledge-brain"


def test_dashboard_origin_is_allowed():
    response = client.get(
        "/api/v1/health",
        headers={"Origin": "http://127.0.0.1:8080"},
    )
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:8080"


def test_answered_search_query():
    response = client.post("/api/v1/query", json={"question": "How do I configure website search filters?"})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "answered"
    assert data["sources"]
    assert data["answer"]


def test_search_settings_query_prioritizes_matching_article():
    response = client.post(
        "/api/v1/query",
        json={"question": "How do I configure website search settings?"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["sources"][0]["title"] == "How to configure website search"


def test_article_title_terms_improve_relevance_ranking():
    question = "How do I configure website search settings?"
    matching = module.article_score(
        question,
        "How to configure website search",
        "Open Admin > Search Settings and choose the fields customers should search.",
    )
    unrelated = module.article_score(
        question,
        "How To Import Members Via CSV File",
        "Importing member data requires clean text in the proper columns.",
    )
    assert matching > unrelated


def test_logo_question_retrieves_article_not_category_page():
    response = client.post(
        "/api/v1/query",
        json={"question": "How do I change the website logo?"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "answered"
    assert data["sources"]
    assert all("/articles/" in source["url"] for source in data["sources"])


def test_unanswerable_query_escalates():
    response = client.post("/api/v1/query", json={"question": "Quantum accounting policy from an unknown planet"})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "insufficient_evidence"
    assert data["needs_human"] is True
    assert data["escalation_id"]


def test_query_validation():
    response = client.post("/api/v1/query", json={"question": "x"})
    assert response.status_code == 422
