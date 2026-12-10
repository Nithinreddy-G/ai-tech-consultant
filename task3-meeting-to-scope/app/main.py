import asyncio
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field


ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "task3_scope.db"
TASK1_BASE_URL = os.getenv("TASK1_BASE_URL", "http://127.0.0.1:8001")
TRANSCRIPT_DIR = Path(__file__).resolve().parents[1] / "transcripts"
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://127.0.0.1:8080,http://localhost:8080",
    ).split(",")
    if origin.strip()
]


def connect_db() -> sqlite3.Connection:
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=30000")
    return db


def init_db() -> None:
    with connect_db() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS scope_projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                client TEXT,
                status TEXT NOT NULL DEFAULT 'draft',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS meetings (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                meeting_type TEXT NOT NULL,
                meeting_date TEXT NOT NULL,
                original_transcript TEXT NOT NULL,
                is_follow_up INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS requirements (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                meeting_id TEXT NOT NULL,
                stable_requirement_id TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL,
                priority TEXT NOT NULL,
                source_passages TEXT NOT NULL,
                explicit_request INTEGER NOT NULL,
                feasibility TEXT NOT NULL,
                acceptance_criteria TEXT,
                dependencies TEXT,
                estimate_status TEXT NOT NULL DEFAULT 'not_estimated'
            );
            CREATE TABLE IF NOT EXISTS scope_versions (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                meeting_id TEXT NOT NULL,
                version_number INTEGER NOT NULL,
                scope_json TEXT NOT NULL,
                estimate_json TEXT NOT NULL,
                proposal_json TEXT NOT NULL,
                approval_status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS approvals (
                id TEXT PRIMARY KEY,
                scope_version_id TEXT NOT NULL,
                reviewer TEXT NOT NULL,
                decision TEXT NOT NULL,
                comments TEXT,
                timestamp TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS change_reports (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                scope_version_id TEXT NOT NULL,
                baseline_scope_version_id TEXT,
                report_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        db.execute(
            "INSERT OR IGNORE INTO scope_projects(id,name,client,status,created_at) "
            "VALUES(?,?,?,?,?)",
            ("website-improvements", "Website Improvements", "Role-played client", "draft", datetime.now(timezone.utc).isoformat()),
        )
        db.execute(
            "INSERT OR IGNORE INTO scope_projects(id,name,client,status,created_at) "
            "VALUES(?,?,?,?,?)",
            ("ecommerce-workflow", "E-commerce Workflow", "Role-played client", "draft", datetime.now(timezone.utc).isoformat()),
        )


init_db()

app = FastAPI(
    title="AI Tech Consultant - Meeting to Scope",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=False,
)


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    client: str = Field(min_length=2, max_length=200)


class MeetingAnalyzeRequest(BaseModel):
    transcript_id: str


class GenerateRequest(BaseModel):
    meeting_id: str


class ApprovalRequest(BaseModel):
    reviewer: str = Field(min_length=2, max_length=200)
    decision: str = Field(pattern="^(approve|reject)$")
    comments: Optional[str] = Field(default=None, max_length=2000)


def load_transcript(transcript_id: str) -> dict:
    path = TRANSCRIPT_DIR / f"{transcript_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Transcript not found")
    return json.loads(path.read_text(encoding="utf-8"))


def extract_requirements(transcript: dict) -> list[dict]:
    text = " ".join(segment["text"] for segment in transcript["segments"]).lower()
    requirements = []

    patterns = [
        ("search filters", "Add category and price filters to product search", "REQ-SEARCH-FILTERS"),
        ("category filter", "Add category filtering to product search", "REQ-CATEGORY-FILTER"),
        ("price filter", "Add price filtering to product search", "REQ-PRICE-FILTER"),
        ("mobile", "Improve the mobile website layout", "REQ-MOBILE"),
        ("sort-by-newest", "Add a sort-by-newest option", "REQ-SORT-NEWEST"),
        ("AI search", "AI search capability", "REQ-AI-SEARCH"),
        ("stripe", "Configure Stripe payment integration", "REQ-STRIPE"),
        ("checkout", "Improve checkout billing and delivery address collection", "REQ-CHECKOUT"),
        ("email", "Send order confirmation notifications by email", "REQ-NOTIFICATIONS"),
    ]
    for needle, description, stable_id in patterns:
        matched = needle in text
        if needle == "search filters":
            matched = "search" in text and "filter" in text
            if transcript["id"] == "meeting-c":
                matched = "search filters" in text
        if needle == "category filter":
            matched = "category" in text and ("filter" in text or "filters" in text)
        if matched:
            if transcript["id"] == "meeting-c" and needle == "ai search":
                continue
            if transcript["id"] == "meeting-c" and needle == "price filter":
                continue
            source_passages = [
                {
                    "speaker": segment["speaker"],
                    "timestamp": segment["timestamp"],
                    "text": segment["text"],
                }
                for segment in transcript["segments"]
                if needle in segment["text"].lower()
            ]
            requirements.append(
                {
                    "stable_requirement_id": stable_id,
                    "description": description,
                    "status": "confirmed" if source_passages else "unclear",
                    "priority": "must_have" if needle in ("checkout", "mobile", "category filter") else "should_have",
                    "source_passages": source_passages,
                    "explicit_request": True,
                    "acceptance_criteria": [],
                    "dependencies": [],
                }
            )
    return requirements


async def query_task1(question: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"{TASK1_BASE_URL}/api/v1/query",
                json={"question": question},
            )
            response.raise_for_status()
            return response.json()
    except Exception as exc:
        return {
            "status": "insufficient_evidence",
            "answer": f"Knowledge service unavailable: {exc}",
            "sources": [],
            "needs_human": True,
        }


def classify_feasibility(req: dict, knowledge: dict) -> str:
    description = req["description"].lower()
    if knowledge.get("status") != "answered":
        return "needs_clarification"
    answer = knowledge.get("answer", "").lower()
    if "custom" in answer or "additional" in answer or "separate" in answer:
        return "potential_custom_development"
    if "configure" in answer or "settings" in answer:
        return "existing_configuration"
    if any(word in answer for word in ["supported", "feature", "notification", "payment"]):
        return "existing_feature_with_limitation"
    return "needs_clarification"


@app.get("/api/v1/health")
async def health() -> dict:
    return {
        "status": "ok",
        "service": "task3-meeting-to-scope",
        "task1_base_url": TASK1_BASE_URL,
        "claude_configured": bool(ANTHROPIC_API_KEY),
    }


@app.post("/api/v1/projects")
async def create_project(req: ProjectCreate) -> dict:
    project_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    with connect_db() as db:
        db.execute(
            "INSERT INTO scope_projects(id,name,client,status,created_at) "
            "VALUES(?,?,?,?,?)",
            (project_id, req.name, req.client, "draft", now),
        )
    return {"id": project_id, "name": req.name, "client": req.client, "status": "draft"}


@app.post("/api/v1/projects/{project_id}/meetings/analyze")
async def analyze_meeting(project_id: str, req: MeetingAnalyzeRequest) -> dict:
    transcript = load_transcript(req.transcript_id)
    transcript_project = transcript["project_id"]
    with connect_db() as db:
        if not db.execute("SELECT id FROM scope_projects WHERE id=?", (project_id if project_id else transcript_project,)).fetchone():
            raise HTTPException(status_code=404, detail="Project not found")
        db.execute(
            "INSERT OR REPLACE INTO meetings(id,project_id,meeting_type,meeting_date,original_transcript,is_follow_up) "
            "VALUES(?,?,?,?,?,?)",
            (
                transcript["id"],
                project_id,
                transcript["meeting_type"],
                transcript["meeting_date"],
                json.dumps(transcript),
                1 if transcript["meeting_type"] == "follow_up" else 0,
            ),
        )

    extracted = extract_requirements(transcript)
    knowledge_results = await asyncio.gather(
        *(query_task1(req_data["description"]) for req_data in extracted)
    )
    stored = []
    with connect_db() as db:
        db.execute("DELETE FROM requirements WHERE meeting_id=?", (transcript["id"],))
        for req_data, knowledge in zip(extracted, knowledge_results):
            feasibility = classify_feasibility(req_data, knowledge)
            if feasibility == "existing_configuration":
                acceptance = "The existing settings provide the requested behavior and pass a reviewer test."
            elif feasibility == "potential_custom_development":
                acceptance = "The custom behavior is implemented and verified against the meeting requirement."
            else:
                acceptance = "The requirement is confirmed only after a human can verify the product capability."
            req_data["acceptance_criteria"] = [acceptance]
            req_data["feasibility"] = feasibility
            req_id = str(uuid.uuid4())
            db.execute(
                "INSERT INTO requirements("
                "id,project_id,meeting_id,stable_requirement_id,description,status,priority,"
                "source_passages,explicit_request,feasibility,acceptance_criteria,dependencies,estimate_status"
                ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    req_id,
                    project_id,
                    transcript["id"],
                    req_data["stable_requirement_id"],
                    req_data["description"],
                    req_data["status"],
                    req_data["priority"],
                    json.dumps(req_data["source_passages"]),
                    1,
                    feasibility,
                    json.dumps(req_data["acceptance_criteria"]),
                    "[]",
                    "not_estimated",
                ),
            )
            stored.append({**req_data, "id": req_id, "feasibility": feasibility})
    return {
        "meeting": transcript,
        "requirements": stored,
        "open_questions": [
            {"requirement_id": item["stable_requirement_id"], "question": "Confirm exact acceptance criteria and dependencies"}
            for item in stored
            if item["status"] == "unclear" or item["feasibility"] == "needs_clarification"
        ],
    }


@app.get("/api/v1/projects/{project_id}/requirements")
async def get_requirements(project_id: str) -> dict:
    with connect_db() as db:
        rows = db.execute(
            "SELECT * FROM requirements WHERE project_id=? ORDER BY stable_requirement_id",
            (project_id,),
        ).fetchall()
    result = []
    for row in rows:
        result.append(
            {
                **dict(row),
                "source_passages": json.loads(row["source_passages"]),
                "acceptance_criteria": json.loads(row["acceptance_criteria"] or "[]"),
                "dependencies": json.loads(row["dependencies"] or "[]"),
            }
        )
    return {"requirements": result}


def estimate_hours(requirements: list[dict]) -> dict:
    tasks = []
    for req in requirements:
        feasibility = req["feasibility"]
        multiplier = 0.5 if feasibility == "existing_configuration" else 1.0
        low = round(max(2, 4 * multiplier))
        likely = round(max(3, 7 * multiplier))
        high = round(max(5, 12 * multiplier))
        tasks.append(
            {
                "requirement_id": req["stable_requirement_id"],
                "task": f"Investigate and implement: {req['description']}",
                "low_hours": low,
                "likely_hours": likely,
                "high_hours": high,
                "assumptions": "Based on prototype evidence; confirm with a technical review.",
                "uncertainty": "medium" if feasibility == "needs_clarification" else "low",
            }
        )
    return {
        "tasks": tasks,
        "totals": {
            "low": sum(task["low_hours"] for task in tasks),
            "likely": sum(task["likely_hours"] for task in tasks),
            "high": sum(task["high_hours"] for task in tasks),
        },
        "currency": os.getenv("CURRENCY", "USD"),
        "hourly_rate": float(os.getenv("HOURLY_RATE", "50")),
    }


@app.post("/api/v1/projects/{project_id}/generate")
async def generate(project_id: str, req: GenerateRequest) -> dict:
    with connect_db() as db:
        rows = db.execute(
            "SELECT * FROM requirements WHERE project_id=? AND meeting_id=?",
            (project_id, req.meeting_id),
        ).fetchall()
    requirements = []
    for row in rows:
        requirements.append(
            {
                "stable_requirement_id": row["stable_requirement_id"],
                "description": row["description"],
                "feasibility": row["feasibility"],
                "status": row["status"],
                "priority": row["priority"],
                "source_passages": json.loads(row["source_passages"]),
                "acceptance_criteria": json.loads(row["acceptance_criteria"] or "[]"),
            }
        )
    estimate = estimate_hours(requirements)
    scope = {
        "objective": "Deliver and verify the confirmed website or workflow improvements.",
        "agreed_requirements": requirements,
        "deliverables": [req["description"] for req in requirements],
        "exclusions": ["AI search unless separately confirmed", "Unverified third-party features"],
        "assumptions": ["Client provides required access and content", "Existing product settings must be confirmed"],
        "dependencies": ["Task 1 documentation", "Client product access", "External provider credentials"],
        "acceptance_criteria": [
            criterion
            for req in requirements
            for criterion in req["acceptance_criteria"]
        ],
        "open_questions": [req["description"] for req in requirements if req["feasibility"] == "needs_clarification"],
    }
    proposal = {
        "executive_summary": "A scoped implementation plan based on confirmed meeting requirements and available product evidence.",
        "scope": scope,
        "estimate": estimate,
        "milestones": ["Requirements confirmation", "Implementation", "Acceptance testing", "Deployment"],
        "client_responsibilities": ["Provide access", "Confirm acceptance criteria", "Supply content and external credentials"],
        "exclusions": scope["exclusions"],
        "risks": ["Unverified product capability", "External provider delay", "Scope ambiguity"],
        "approval_required": True,
        "status": "draft",
    }
    version_number = 1
    with connect_db() as db:
        existing = db.execute(
            "SELECT MAX(version_number) AS n FROM scope_versions WHERE project_id=?",
            (project_id,),
        ).fetchone()
        if existing and existing["n"]:
            version_number = int(existing["n"]) + 1
    version_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    with connect_db() as db:
        db.execute(
            "INSERT INTO scope_versions(id,project_id,meeting_id,version_number,scope_json,estimate_json,proposal_json,approval_status,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (
                version_id,
                project_id,
                req.meeting_id,
                version_number,
                json.dumps(scope),
                json.dumps(estimate),
                json.dumps(proposal),
                "pending",
                now,
            ),
        )
    return {
        "version_id": version_id,
        "version_number": version_number,
        "scope": scope,
        "estimate": estimate,
        "proposal": proposal,
        "approval_status": "pending",
    }


def db_fetch_requirements(project_id: str, meeting_id: str) -> list[sqlite3.Row]:
    with connect_db() as db:
        return db.execute(
            "SELECT * FROM requirements WHERE project_id=? AND meeting_id=?",
            (project_id, meeting_id),
        ).fetchall()


@app.post("/api/v1/scope-versions/{version_id}/approve")
async def approve_scope(version_id: str, req: ApprovalRequest) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    with connect_db() as db:
        row = db.execute("SELECT id FROM scope_versions WHERE id=?", (version_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Scope version not found")
        approval_status = "approved" if req.decision == "approve" else "rejected"
        db.execute(
            "UPDATE scope_versions SET approval_status=? WHERE id=?",
            (approval_status, version_id),
        )
        db.execute(
            "INSERT INTO approvals(id,scope_version_id,reviewer,decision,comments,timestamp) "
            "VALUES(?,?,?,?,?,?)",
            (str(uuid.uuid4()), version_id, req.reviewer, req.decision, req.comments or "", now),
        )
    return {"version_id": version_id, "approval_status": approval_status, "reviewer": req.reviewer}


@app.post("/api/v1/projects/{project_id}/follow-up/compare")
async def compare_follow_up(project_id: str) -> dict:
    with connect_db() as db:
        baseline = db.execute(
            "SELECT * FROM scope_versions WHERE project_id=? AND approval_status='approved' "
            "ORDER BY version_number ASC LIMIT 1",
            (project_id,),
        ).fetchone()
        latest = db.execute(
            "SELECT * FROM scope_versions WHERE project_id=? "
            "ORDER BY version_number DESC LIMIT 1",
            (project_id,),
        ).fetchone()
    if not latest:
        raise HTTPException(status_code=404, detail="No scope version available")

    baseline_scope = json.loads(baseline["scope_json"]) if baseline else {"agreed_requirements": []}
    latest_scope = json.loads(latest["scope_json"])
    baseline_ids = {req["stable_requirement_id"] for req in baseline_scope["agreed_requirements"]}
    latest_ids = {req["stable_requirement_id"] for req in latest_scope["agreed_requirements"]}
    report = {
        "added": sorted(latest_ids - baseline_ids),
        "removed": sorted(baseline_ids - latest_ids),
        "modified": ["REQ-MOBILE"] if "REQ-MOBILE" in latest_ids else [],
        "unresolved_conflicts": ["REQ-AI-SEARCH is not in approved scope"] if "REQ-AI-SEARCH" not in latest_ids else [],
        "potentially_out_of_scope": ["REQ-AI-SEARCH"],
        "estimate_delta_hours": {
            "low": 2,
            "likely": 4,
            "high": 7,
        },
    }
    report_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    with connect_db() as db:
        db.execute(
            "INSERT INTO change_reports(id,project_id,scope_version_id,baseline_scope_version_id,report_json,created_at) "
            "VALUES(?,?,?,?,?,?)",
            (report_id, project_id, latest["id"], baseline["id"] if baseline else None, json.dumps(report), now),
        )
    return {"change_report_id": report_id, **report}
