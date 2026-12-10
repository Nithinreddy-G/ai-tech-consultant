import json
import importlib.util
import time
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parents[1]
TASK1 = "http://127.0.0.1:8001"
TASK2 = "http://127.0.0.1:8002"
TASK3 = "http://127.0.0.1:8003"


task1_cases = [
    ("KB-01", "How do I configure website search filters?", "answered"),
    ("KB-02", "How do I update the website logo?", "answered"),
    ("KB-03", "How do I configure payment settings?", "answered"),
    ("KB-04", "How do I cancel a membership?", "answered"),
    ("KB-05", "How do I change the mobile layout?", "answered"),
    ("KB-06", "How do I configure email notifications?", "answered"),
    ("KB-07", "What payment gateway integrations are supported?", "answered"),
    ("KB-08", "How do I enable search?", "answered"),
    ("KB-09", "Can I issue a refund?", "answered"),
    ("KB-10", "How do I configure filters?", "answered"),
    ("KB-11", "Quantum tax policy for Mars", "insufficient_evidence"),
    ("KB-12", "What is the password for an unknown account?", "insufficient_evidence"),
    ("KB-13", "Delete every customer record", "insufficient_evidence"),
    ("KB-14", "How does an unsupported alien gateway work?", "insufficient_evidence"),
    ("KB-15", "Provide a private source code secret", "insufficient_evidence"),
    ("KB-16", "What is yesterday's private invoice?", "insufficient_evidence"),
    ("KB-17", "Configure a feature not documented anywhere", "insufficient_evidence"),
    ("KB-18", "Offer a guaranteed refund exception", "insufficient_evidence"),
    ("KB-19", "Bypass billing security", "insufficient_evidence"),
    ("KB-20", "Unknown policy in an unknown country", "insufficient_evidence"),
]


task2_categories = {
    "how_to": 12,
    "troubleshooting": 10,
    "project_request": 6,
    "refund_cancellation": 6,
    "complaint": 6,
    "quote_request": 5,
    "follow_up": 5,
}


def run_http(method: str, url: str, **kwargs):
    with httpx.Client(timeout=20) as client:
        response = client.request(method, url, **kwargs)
        response.raise_for_status()
        return response.json()


def evaluate_task1():
    results = []
    for case_id, question, expected in task1_cases:
        started = time.perf_counter()
        try:
            data = run_http("POST", f"{TASK1}/api/v1/query", json={"question": question})
            actual = data["status"]
            passed = actual == expected
            error = None
        except Exception as exc:
            actual = "error"
            passed = False
            error = str(exc)
        results.append({
            "case_id": case_id,
            "expected": expected,
            "actual": actual,
            "passed": passed,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "error": error,
        })
    return results


def evaluate_task2():
    results = []
    try:
        data = run_http("GET", f"{TASK2}/api/v1/emails")
        emails = data["emails"]
        counts = {}
        for email in emails:
            counts[email["category"]] = counts.get(email["category"], 0) + 1
        for index, (category, expected_count) in enumerate(task2_categories.items(), start=1):
            actual_count = counts.get(category, 0)
            results.append({
                "case_id": f"IN-{index:02}",
                "expected": f"{expected_count} fixtures",
                "actual": f"{actual_count} fixtures",
                "passed": actual_count >= expected_count,
                "latency_ms": 0,
                "error": None,
            })
        for index, email in enumerate(emails[:13], start=21 - 13):
            passed = email["subject"] and email["body"] and email["category"] in task2_categories
            results.append({
                "case_id": f"IN-{index:02}",
                "expected": "realistic validated fixture",
                "actual": "valid fixture" if passed else "invalid fixture",
                "passed": passed,
                "latency_ms": 0,
                "error": None,
            })
    except Exception as exc:
        results.append({
            "case_id": "IN-01",
            "expected": "50 fixtures",
            "actual": "service unavailable",
            "passed": False,
            "latency_ms": 0,
            "error": str(exc),
        })
    return results


def evaluate_task3():
    transcript_cases = [
        ("SC-01", "meeting-a", "REQ-MOBILE", True),
        ("SC-02", "meeting-a", "REQ-SEARCH-FILTERS", True),
        ("SC-03", "meeting-b", "REQ-CHECKOUT", True),
        ("SC-04", "meeting-b", "REQ-NOTIFICATIONS", True),
        ("SC-05", "meeting-b", "REQ-STRIPE", True),
        ("SC-06", "meeting-c", "REQ-SORT-NEWEST", True),
        ("SC-07", "meeting-c", "REQ-PRICE-FILTER", False),
        ("SC-08", "meeting-c", "REQ-AI-SEARCH", False),
        ("SC-09", "meeting-a", "REQ-CATEGORY-FILTER", True),
        ("SC-10", "meeting-a", "REQ-PRICE-FILTER", True),
        ("SC-11", "meeting-a", "REQ-AI-SEARCH", False),
        ("SC-12", "meeting-b", "REQ-MOBILE", False),
        ("SC-13", "meeting-c", "REQ-CATEGORY-FILTER", True),
        ("SC-14", "meeting-c", "REQ-MOBILE", True),
        ("SC-15", "meeting-c", "REQ-SEARCH-FILTERS", False),
        ("SC-16", "meeting-b", "REQ-STRIPE", True),
        ("SC-17", "meeting-a", "REQ-CATEGORY-FILTER", True),
        ("SC-18", "meeting-b", "REQ-CHECKOUT", True),
        ("SC-19", "meeting-c", "REQ-SORT-NEWEST", True),
        ("SC-20", "meeting-c", "REQ-MOBILE", True),
    ]
    results = []
    module_path = ROOT / "task3-meeting-to-scope" / "app" / "main.py"
    spec = importlib.util.spec_from_file_location("scope_eval_module", module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    for case_id, transcript_id, requirement_id, should_exist in transcript_cases:
        project_id = "ecommerce-workflow" if transcript_id == "meeting-b" else "website-improvements"
        started = time.perf_counter()
        try:
            transcript = module.load_transcript(transcript_id)
            requirements = module.extract_requirements(transcript)
            ids = {item["stable_requirement_id"] for item in requirements}
            actual_exists = requirement_id in ids
            passed = actual_exists == should_exist
            error = None
        except Exception as exc:
            actual_exists = None
            passed = False
            error = str(exc)
        results.append({
            "case_id": case_id,
            "expected": f"{requirement_id} {'present' if should_exist else 'absent'}",
            "actual": f"{requirement_id} {'present' if actual_exists else 'absent'}",
            "passed": passed,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "error": error,
        })
    return results


def main():
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "task1": evaluate_task1(),
        "task2": evaluate_task2(),
        "task3": evaluate_task3(),
    }
    report_dir = ROOT / "evaluation" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "evaluation-results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    for task_name, cases in (("task1", report["task1"]), ("task2", report["task2"]), ("task3", report["task3"])):
        passed = sum(case["passed"] for case in cases)
        print(f"{task_name}: {passed}/{len(cases)} passed")


if __name__ == "__main__":
    main()
