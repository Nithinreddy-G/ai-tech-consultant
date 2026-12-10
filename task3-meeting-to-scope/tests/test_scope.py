import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient

module_path = Path(__file__).resolve().parents[1] / "app" / "main.py"
spec = importlib.util.spec_from_file_location("scope_main", module_path)
module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(module)
extract_requirements = module.extract_requirements
load_transcript = module.load_transcript
client = TestClient(module.app)


def test_dashboard_origin_is_allowed():
    response = client.get(
        "/api/v1/health",
        headers={"Origin": "http://127.0.0.1:8080"},
    )
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:8080"


def test_initial_meeting_extracts_search_requirements():
    transcript = load_transcript("meeting-a")
    requirements = extract_requirements(transcript)
    ids = {item["stable_requirement_id"] for item in requirements}
    assert "REQ-SEARCH-FILTERS" in ids
    assert "REQ-MOBILE" in ids


def test_follow_up_meeting_excludes_removed_and_unconfirmed_items():
    transcript = load_transcript("meeting-c")
    requirements = extract_requirements(transcript)
    ids = {item["stable_requirement_id"] for item in requirements}
    assert "REQ-PRICE-FILTER" not in ids
    assert "REQ-AI-SEARCH" not in ids
    assert "REQ-SORT-NEWEST" in ids


def test_ecommerce_meeting_extracts_dependencies():
    transcript = load_transcript("meeting-b")
    requirements = extract_requirements(transcript)
    ids = {item["stable_requirement_id"] for item in requirements}
    assert "REQ-CHECKOUT" in ids
    assert "REQ-NOTIFICATIONS" in ids
    assert "REQ-STRIPE" in ids
