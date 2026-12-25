"""End-to-end API tests. WARNING: they erase the database named by TEST_DATABASE_URL.

    TEST_DATABASE_URL=postgresql://.../learnalytics_test pytest
"""
import io
import json
import os
from concurrent.futures import ThreadPoolExecutor

import pytest

if not os.environ.get("TEST_DATABASE_URL"):
    pytest.skip("Set TEST_DATABASE_URL to a throwaway database.", allow_module_level=True)
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

from backend import ai, init_db  # noqa: E402
from backend.app import create_app  # noqa: E402
from backend.db import connect  # noqa: E402

H = {"X-Requested-With": "fetch"}


def sql(statement):
    connection = connect()
    result = connection.execute(statement)
    rows = result.fetchall() if statement.lstrip().upper().startswith("SELECT") else None
    connection.commit()
    connection.close()
    return rows


@pytest.fixture()
def app():
    sql("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
    init_db.main()
    return create_app()


def login(app, email):
    client = app.test_client()
    assert client.post("/api/login", json={"email": email, "password": "Demo@1234"}, headers=H).status_code == 200
    return client


def assessment(client, title, course=1):
    return next(a for a in client.get(f"/api/courses/{course}/assessments").json if a["title"].startswith(title))


def test_authentication_and_roles(app):
    anonymous = app.test_client()
    assert anonymous.get("/api/users").status_code == 401
    assert anonymous.post("/api/login", json={"email": "admin@demo.edu", "password": "nope"}, headers=H).status_code == 401
    assert anonymous.post("/api/login", json={}).status_code == 403  # missing CSRF header
    assert login(app, "student@demo.edu").get("/api/users").status_code == 403
    assert login(app, "admin@demo.edu").get("/api/users?q=DEMO001").json[0]["email"] == "student@demo.edu"


def test_course_access(app):
    student = login(app, "student@demo.edu")
    assert [c["code"] for c in student.get("/api/courses").json] == ["CS201", "CS301"]
    for path in ("/api/courses/3", "/api/courses/3/materials", "/api/courses/3/assessments"):
        assert student.get(path).status_code == 404
    assert login(app, "meera@demo.edu").get("/api/courses/1/questions").status_code == 404
    assert student.get("/api/courses/1/questions").status_code == 403


def test_admin_management(app):
    admin = login(app, "admin@demo.edu")
    user = {"name": "New", "email": "new@demo.edu", "role": "student", "password": "Password1"}
    new_id = admin.post("/api/users", json=user, headers=H).json["id"]
    assert admin.post("/api/users", json=user, headers=H).status_code == 409
    course = {"code": "X1", "title": "X", "instructor_id": 2}
    cid = admin.post("/api/courses", json=course, headers=H).json["id"]
    assert admin.put(f"/api/courses/{cid}/students/{new_id}", json={"enrolled": True}, headers=H).status_code == 200
    assert admin.delete(f"/api/courses/{cid}", headers=H).status_code == 200
    assert admin.get("/api/dashboard").json["courses"] == 3


def test_exam_timer_duplicates_and_hidden_answers(app):
    student = login(app, "student@demo.edu")
    aid = assessment(student, "Practice")["id"]
    first = student.post(f"/api/assessments/{aid}/start", headers=H).json["id"]
    assert student.post(f"/api/assessments/{aid}/start", headers=H).json["id"] == first
    paper = student.get(f"/api/attempts/{first}").json
    assert 290 <= paper["seconds_left"] <= 300
    assert all("correct_index" not in q and "explanation" not in q for q in paper["questions"])
    q = paper["questions"][0]
    assert student.put(f"/api/attempts/{first}/answers", json={"question_id": q["id"], "selected_index": 0}, headers=H).status_code == 200
    assert student.get(f"/api/attempts/{first}").json["questions"][0]["selected_index"] == 0
    assert login(app, "diya@demo.edu").get(f"/api/attempts/{first}").status_code == 404

    clients = [login(app, "student@demo.edu") for _ in range(5)]
    with ThreadPoolExecutor(5) as pool:
        codes = sorted(pool.map(lambda c: c.post(f"/api/attempts/{first}/submit", json={"answers": {}}, headers=H).status_code, clients))
    assert codes == [200, 409, 409, 409, 409]
    result = student.get(f"/api/attempts/{first}").json
    assert result["score"] == 1 and result["total"] == 6 and result["passed"] is False


def test_expired_attempt_is_graded_from_saved_answers(app):
    student = login(app, "student@demo.edu")
    aid = assessment(student, "Practice")["id"]
    attempt = student.post(f"/api/assessments/{aid}/start", headers=H).json["id"]
    q = student.get(f"/api/attempts/{attempt}").json["questions"][0]
    student.put(f"/api/attempts/{attempt}/answers", json={"question_id": q["id"], "selected_index": 0}, headers=H)
    sql(f"UPDATE attempts SET deadline = now() - interval '1 minute' WHERE id={attempt}")
    late = student.put(f"/api/attempts/{attempt}/answers", json={"question_id": q["id"], "selected_index": 1}, headers=H)
    assert late.status_code == 409
    result = student.get(f"/api/attempts/{attempt}").json
    assert result["submitted"] and result["score"] == 1


def test_release_hides_then_shows_results(app):
    student, teacher = login(app, "student@demo.edu"), login(app, "instructor@demo.edu")
    aid = assessment(student, "Unit Test", 2)["id"]
    attempt = student.post(f"/api/assessments/{aid}/start", headers=H).json["id"]
    before = len(student.get("/api/dashboard").json["results"])
    assert student.post(f"/api/attempts/{attempt}/submit", json={"answers": {}}, headers=H).status_code == 200
    hidden = student.get(f"/api/attempts/{attempt}").json
    assert not hidden["visible"] and "questions" not in hidden and "score" not in hidden
    assert assessment(student, "Unit Test", 2)["percent"] is None
    assert len(student.get("/api/dashboard").json["results"]) == before
    assert teacher.post(f"/api/assessments/{aid}/release", headers=H).status_code == 200
    assert student.get(f"/api/attempts/{attempt}").json["questions"][0]["correct_index"] is not None


def test_ai_questions_need_approval(app, monkeypatch):
    items = [{"question": "Q?", "options": ["a", "b", "c", "d"], "correct_index": 2, "explanation": "e"},
             {"question": "Bad", "options": ["a"], "correct_index": 0, "explanation": ""}]
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(ai, "call_model", lambda *a: {"candidates": [{"content": {"parts": [{"text": json.dumps(items)}]}}]})
    teacher = login(app, "instructor@demo.edu")
    made = teacher.post("/api/courses/1/generate", json={"topic": "Heaps", "difficulty": "easy", "count": 2}, headers=H)
    assert made.json == {"created": 1}
    q = teacher.get("/api/courses/1/questions?topic=Heaps").json[0]
    assert q["status"] == "draft" and q["source"] == "ai"
    new = {"title": "T", "duration_minutes": 5, "passing_percent": 40, "question_ids": [q["id"]]}
    assert teacher.post("/api/courses/1/assessments", json=new, headers=H).status_code == 400
    teacher.post(f"/api/questions/{q['id']}/approve", headers=H)
    aid = teacher.post("/api/courses/1/assessments", json=new, headers=H).json["id"]
    teacher.put(f"/api/questions/{q['id']}", json=q, headers=H)  # editing removes approval
    assert teacher.post(f"/api/assessments/{aid}/publish", headers=H).status_code == 400
    teacher.post(f"/api/questions/{q['id']}/approve", headers=H)
    assert teacher.post(f"/api/assessments/{aid}/publish", headers=H).status_code == 200
    assert teacher.put(f"/api/questions/{q['id']}", json=q, headers=H).status_code == 409


def test_dashboards_recommendations_reports_and_files(app):
    student, teacher = login(app, "student@demo.edu"), login(app, "instructor@demo.edu")
    topics = {r["topic"] for r in student.get("/api/dashboard").json["recommendations"]}
    assert topics == {"Trees", "Normalization"}
    board = teacher.get("/api/dashboard").json
    assert board["courses"][0]["submissions"] == 5 and board["at_risk"]
    assert len(teacher.get("/api/reports?q=DEMO001").json) == 2
    assert all(not r["passed"] for r in teacher.get("/api/reports?outcome=fail").json)
    assert teacher.get("/api/reports.csv").text.startswith("student,roll_no")
    up = teacher.post("/api/courses/1/materials", headers=H, content_type="multipart/form-data",
                      data={"title": "Notes", "topic": "Heaps", "file": (io.BytesIO(b"heap text"), "n.txt")})
    assert up.status_code == 201
    assert student.get(f"/api/materials/{up.json['id']}/file").data == b"heap text"
    assert teacher.get("/api/courses/1/materials?q=heap").json[0]["content"] == "heap text"
