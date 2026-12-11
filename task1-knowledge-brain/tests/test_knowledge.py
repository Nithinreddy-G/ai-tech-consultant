import asyncio
import importlib.util
import json
import uuid
from pathlib import Path

import pytest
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


def test_health_reports_selected_provider_model(monkeypatch):
    monkeypatch.setattr(module, "AI_PROVIDER", "ollama")
    monkeypatch.setattr(module, "OLLAMA_CHAT_MODEL", "llama3.2:3b")

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["provider"] == "ollama"
    assert response.json()["model"] == "llama3.2:3b"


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
    assert "[S1]" in data["answer"]
    assert data["generation_mode"] in {"anthropic", "ollama", "extractive"}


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


def test_query_abstains_when_only_one_generic_evidence_term_matches(
    isolated_knowledge_db,
):
    response = client.post("/api/v1/query", json={"question": "Alien gateway"})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "insufficient_evidence"
    assert data["needs_human"] is True
    assert data["generation_mode"] == "none"
    assert data["sources"] == []


def test_query_validation():
    response = client.post("/api/v1/query", json={"question": "x"})
    assert response.status_code == 422


def test_canonicalize_url_removes_tracking_and_rejects_other_hosts():
    first = module.canonicalize_url(
        "http://support.brilliantdirectories.com/support/articles/logo/?utm_source=test#top"
    )
    duplicate = module.canonicalize_url(
        "https://support.brilliantdirectories.com/support/articles/logo/"
    )
    assert first == duplicate
    assert module.canonicalize_url("https://example.com/articles/logo") is None


def test_chunking_respects_section_boundaries_size_and_overlap():
    chunks = module.chunk_sections(
        [("Logo setup", "First sentence. " * 12), ("Mobile settings", "Second section details.")],
        max_chars=60,
        overlap_chars=10,
    )
    assert len(chunks) >= 3
    assert all(len(chunk["text"]) <= 60 for chunk in chunks)
    assert chunks[0]["section"] == "Logo setup"
    assert chunks[-1]["section"] == "Mobile settings"
    assert chunks[0]["text"][-10:] in chunks[1]["text"]


def test_chunking_rejects_nonpositive_size():
    with pytest.raises(ValueError, match="positive"):
        module.chunk_sections([("Section", "Some text.")], max_chars=0)


def test_article_extraction_preserves_headings_and_article_linked_alt_text():
    html = """
    <html><head><title>Theme help</title></head>
      <body><nav>Do not index navigation</nav>
        <main><h1>Theme setup</h1><p>Open the theme settings.</p>
        <img src="/assets/theme.png" alt="Logo upload control">
        <h2>Mobile preview</h2><p>Review the responsive preview.</p></main>
      </body>
    </html>
    """
    title, body, sections, images = module.extract_article_content(
        html,
        "https://support.brilliantdirectories.com/support/solutions/articles/theme",
    )
    assert title == "Theme setup"
    assert "Do not index navigation" not in body
    assert [section for section, _ in sections] == ["Theme setup", "Mobile preview"]
    assert images[0]["image_url"] == "https://support.brilliantdirectories.com/assets/theme.png"
    assert images[0]["description"] == "Logo upload control"


@pytest.fixture
def isolated_knowledge_db(tmp_path, monkeypatch):
    database_path = tmp_path / "knowledge-test.db"
    monkeypatch.setattr(module, "DB_PATH", database_path)
    module.init_db()
    with module.connect_db() as db:
        db.execute("DELETE FROM images")
        db.execute("DELETE FROM chunks")
        db.execute("DELETE FROM articles")
        article_id = "article-test"
        article_url = "https://support.brilliantdirectories.com/support/solutions/articles/test"
        db.execute(
            "INSERT INTO articles(id,title,url,body,content_hash,active,updated_at) VALUES(?,?,?,?,?,?,?)",
            (article_id, "Profile badge", article_url, "Use the logo settings to upload the brand mark file.", "hash", 1, "now"),
        )
        db.execute(
            "INSERT INTO chunks(id,article_id,text,section,position) VALUES(?,?,?,?,?)",
            ("chunk-test", article_id, "Use the logo settings to upload the brand mark file.", "Profile", 0),
        )
    return database_path


def test_hybrid_retrieval_can_match_semantically_when_keyword_overlap_is_absent(
    isolated_knowledge_db, monkeypatch
):
    monkeypatch.setattr(module, "OLLAMA_EMBEDDING_MODEL", "test-embedding-model")

    async def fake_embeddings(texts):
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(module, "embed_texts", fake_embeddings)
    results = asyncio.run(module.retrieve("brandmark controls"))
    assert results
    assert results[0]["article_id"] == "article-test"
    assert results[0]["score"] >= 0.3


def test_changed_article_replaces_chunks_and_duplicate_is_unchanged(
    isolated_knowledge_db, monkeypatch
):
    async def no_embeddings(_texts):
        return None

    monkeypatch.setattr(module, "embed_texts", no_embeddings)
    url = "https://support.brilliantdirectories.com/support/solutions/articles/new"
    original = [("Profile", "Original logo upload procedure.")]
    revised = [("Branding", "Revised logo and mobile preview procedure.")]
    original_images = [{
        "image_url": "https://support.brilliantdirectories.com/assets/old.png",
        "description": "Old upload control",
        "nearby_context": "Original branding screen",
        "uncertainty": "",
    }]
    revised_images = [{
        "image_url": "https://support.brilliantdirectories.com/assets/new.png",
        "description": "Updated logo upload control",
        "nearby_context": "Updated branding screen",
        "uncertainty": "",
    }]

    assert asyncio.run(module.persist_article(url, "Branding", original, original_images)) == "added"
    assert asyncio.run(module.persist_article(url, "Branding", revised, revised_images)) == "updated"
    assert asyncio.run(module.persist_article(url, "Branding", revised, revised_images)) == "unchanged"
    article_id = str(uuid.uuid5(uuid.NAMESPACE_URL, url))
    with module.connect_db() as db:
        rows = db.execute(
            "SELECT c.text,c.section FROM chunks c JOIN articles a ON a.id=c.article_id WHERE a.url=?",
            (url,),
        ).fetchall()
        stored_images = db.execute(
            "SELECT image_url,description FROM images WHERE article_id=?",
            (article_id,),
        ).fetchall()
    assert len(rows) == 1
    assert rows[0]["section"] == "Branding"
    assert rows[0]["text"] == revised[0][1]
    assert [(row["image_url"], row["description"]) for row in stored_images] == [
        ("https://support.brilliantdirectories.com/assets/new.png", "Updated logo upload control")
    ]


def test_invalid_model_citations_fall_back_to_verbatim_cited_evidence(monkeypatch):
    row = {
        "article_id": "article-1",
        "title": "Logo settings",
        "url": "https://example.com/logo",
        "chunk_id": "chunk-1",
        "section": "Branding",
        "text": "Open Design > Theme Settings to update the logo.",
        "images": [],
        "score": 0.8,
    }
    monkeypatch.setattr(module, "AI_PROVIDER", "anthropic")
    monkeypatch.setattr(module, "ANTHROPIC_API_KEY", "test-key")

    async def invalid_answer(_question, _rows):
        return json.dumps({"answer": "Invented unsupported claim.", "citations": ["S99"]})

    monkeypatch.setattr(module, "generate_with_claude", invalid_answer)
    answer, cited_rows, image_refs, mode = asyncio.run(module.generate_answer("logo settings", [row]))
    assert answer == f"{row['text']} [S1]"
    assert cited_rows == [row]
    assert image_refs == []
    assert mode == "extractive"


def test_valid_model_citations_limit_sources_and_keep_image_references(monkeypatch):
    rows = [
        {
            "article_id": "article-1", "title": "First", "url": "https://example.com/1",
            "chunk_id": "chunk-1", "section": "One", "text": "Uncited evidence.",
            "images": [], "score": 0.6,
        },
        {
            "article_id": "article-2", "title": "Second", "url": "https://example.com/2",
            "chunk_id": "chunk-2", "section": "Two", "text": "Cited evidence.",
            "images": [{
                "image_url": "https://example.com/image.png",
                "description": "Visible logo upload control",
                "nearby_context": "Branding panel",
                "uncertainty": "",
            }],
            "score": 0.9,
        },
    ]
    monkeypatch.setattr(module, "AI_PROVIDER", "ollama")
    monkeypatch.setattr(module, "OLLAMA_CHAT_MODEL", "test-local-model")

    async def valid_answer(_question, _evidence):
        return json.dumps({"answer": "The image shows the control.", "citations": ["S2"]})

    monkeypatch.setattr(module, "generate_with_ollama", valid_answer)
    answer, cited_rows, image_refs, mode = asyncio.run(module.generate_answer("what is visible?", rows))
    assert answer == "The image shows the control. [S1]"
    assert [row["article_id"] for row in cited_rows] == ["article-2"]
    assert image_refs[0]["description"] == "Visible logo upload control"
    assert mode == "ollama"


def test_vision_result_requires_structured_description():
    assert module.parse_vision_description(
        '{"description":"Save button visible","uncertainty":"Label is slightly blurred"}'
    ) == ("Save button visible", "Label is slightly blurred")
    assert module.parse_vision_description("The button is probably Save") is None


def test_ingestion_error_is_persisted_and_exposed_by_run_detail(isolated_knowledge_db):
    run_id = "run-test"
    with module.connect_db() as db:
        db.execute(
            "INSERT INTO ingestion_runs(id,status,started_at) VALUES(?,?,?)",
            (run_id, "completed_with_errors", "now"),
        )
    module.record_ingestion_error(run_id, "https://example.com/article", "article", ValueError("page unavailable"))
    result = client.get(f"/api/v1/ingestion/runs/{run_id}")
    assert result.status_code == 200
    payload = result.json()
    assert payload["run"]["id"] == run_id
    assert payload["errors"][0]["error_type"] == "ValueError"
    assert payload["errors"][0]["message"] == "page unavailable"


def test_ingestion_run_rejects_an_existing_active_run(isolated_knowledge_db):
    with module.connect_db() as db:
        db.execute(
            "INSERT INTO ingestion_runs(id,status,started_at) VALUES(?,?,?)",
            ("already-running", "running", "now"),
        )

    response = client.post("/api/v1/ingestion/run")

    assert response.status_code == 409
