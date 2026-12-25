"""Taking assessments, dashboards and reports."""
import csv
import io

from flask import Blueprint, Response, jsonify, request

from .common import ApiError, body, course_for, integer, like, roles
from .db import many, one, run
from .grading import finalize, finalize_expired, recommendations, topic_stats

bp = Blueprint("learning", __name__, url_prefix="/api")


@bp.get("/courses/<int:course_id>/assessments")
@roles("instructor", "student")
def list_assessments(user, course_id):
    course_for(user, course_id)
    finalize_expired()
    if user["role"] == "instructor":
        rows = many("""SELECT s.*, (SELECT COUNT(*) FROM attempts a WHERE a.assessment_id=s.id)::int AS attempts
                       FROM assessments s WHERE s.course_id=%s ORDER BY s.id""", course_id)
        for row in rows:
            row["question_ids"] = [r["question_id"] for r in many(
                "SELECT question_id FROM assessment_questions WHERE assessment_id=%s ORDER BY position", row["id"])]
        return jsonify(rows)
    rows = many(
        """SELECT s.id, s.title, s.duration_minutes, s.passing_percent, s.released,
                  (s.released OR s.auto_release) AS visible,
                  (SELECT COUNT(*) FROM assessment_questions q WHERE q.assessment_id=s.id)::int AS questions,
                  a.id AS attempt_id, a.submitted_at, a.percent, a.passed
           FROM assessments s LEFT JOIN attempts a ON a.assessment_id=s.id AND a.student_id=%s
           WHERE s.course_id=%s AND s.published ORDER BY s.id""", user["id"], course_id)
    for row in rows:
        if not row["visible"]:
            row["percent"] = row["passed"] = None
    return jsonify(rows)


@bp.post("/assessments/<int:assessment_id>/start")
@roles("student")
def start(user, assessment_id):
    s = one("SELECT * FROM assessments WHERE id=%s AND published", assessment_id)
    if not s:
        raise ApiError("Assessment not found.", 404)
    course_for(user, s["course_id"])
    existing = one("SELECT id FROM attempts WHERE assessment_id=%s AND student_id=%s",
                   assessment_id, user["id"])
    if existing:
        return jsonify(existing)  # resume: the original deadline is kept
    if s["released"]:
        raise ApiError("This assessment is closed.", 409)
    run("""INSERT INTO attempts (assessment_id, student_id, deadline)
           VALUES (%s,%s, now() + make_interval(mins => %s))
           ON CONFLICT (assessment_id, student_id) DO NOTHING""",
        assessment_id, user["id"], s["duration_minutes"])
    return jsonify(one("SELECT id FROM attempts WHERE assessment_id=%s AND student_id=%s",
                       assessment_id, user["id"]))


def my_attempt(user, attempt_id, lock=False):
    attempt = one("SELECT * FROM attempts WHERE id=%s AND student_id=%s" + (" FOR UPDATE" if lock else ""),
                  attempt_id, user["id"])
    if not attempt:
        raise ApiError("Attempt not found.", 404)
    assessment = one("SELECT * FROM assessments WHERE id=%s", attempt["assessment_id"])
    course_for(user, assessment["course_id"])
    return attempt, assessment


@bp.get("/attempts/<int:attempt_id>")
@roles("student")
def get_attempt(user, attempt_id):
    finalize_expired()
    attempt, s = my_attempt(user, attempt_id)
    out = {"id": attempt_id, "title": s["title"], "course_id": s["course_id"],
           "passing_percent": s["passing_percent"], "submitted": bool(attempt["submitted_at"])}
    visible = s["released"] or s["auto_release"]
    out["visible"] = visible
    if out["submitted"] and not visible:
        return jsonify(out)  # nothing about correctness leaves the server yet
    rows = many("""SELECT q.id, q.topic, q.body, q.options, q.correct_index, q.explanation, aa.selected_index
                   FROM assessment_questions aq JOIN questions q ON q.id=aq.question_id
                   LEFT JOIN attempt_answers aa ON aa.question_id=q.id AND aa.attempt_id=%s
                   WHERE aq.assessment_id=%s ORDER BY aq.position""", attempt_id, s["id"])
    if not out["submitted"]:
        for r in rows:
            del r["correct_index"], r["explanation"]
        out["seconds_left"] = one(
            "SELECT GREATEST(0, EXTRACT(EPOCH FROM deadline - now()))::int AS s FROM attempts WHERE id=%s",
            attempt_id)["s"]
    else:
        out.update({k: attempt[k] for k in ("score", "total", "percent", "passed")})
    out["questions"] = rows
    return jsonify(out)


def save_answer(attempt, question_id, selected):
    if not one("SELECT 1 AS ok FROM assessment_questions WHERE assessment_id=%s AND question_id=%s",
               attempt["assessment_id"], question_id):
        raise ApiError("That question is not part of this assessment.")
    run("""INSERT INTO attempt_answers (attempt_id, question_id, selected_index) VALUES (%s,%s,%s)
           ON CONFLICT (attempt_id, question_id) DO UPDATE SET selected_index = EXCLUDED.selected_index""",
        attempt["id"], question_id, selected)


def expired(attempt_id):
    # A 5 second allowance covers network delay when the timer auto-submits.
    return one("SELECT now() > deadline + interval '5 seconds' AS late FROM attempts WHERE id=%s",
               attempt_id)["late"]


@bp.put("/attempts/<int:attempt_id>/answers")
@roles("student")
def autosave(user, attempt_id):
    attempt, _ = my_attempt(user, attempt_id, lock=True)
    data = body()
    if attempt["submitted_at"] or expired(attempt_id):
        raise ApiError("Time is over or the assessment was already submitted.", 409)
    save_answer(attempt, integer(data, "question_id", "Question", 1, 2**31 - 1),
                integer(data, "selected_index", "Option", 0, 3))
    return jsonify(ok=True)


@bp.post("/attempts/<int:attempt_id>/submit")
@roles("student")
def submit(user, attempt_id):
    attempt, _ = my_attempt(user, attempt_id, lock=True)  # row lock: parallel submits queue up here
    if attempt["submitted_at"]:
        raise ApiError("This assessment has already been submitted.", 409)
    answers = body().get("answers") or {}
    if not isinstance(answers, dict):
        raise ApiError("Invalid answers.")
    if not expired(attempt_id):  # late answers are ignored; autosaved ones still count
        for question_id, selected in answers.items():
            save_answer(attempt, integer({"v": question_id}, "v", "Question", 1, 2**31 - 1),
                        integer({"v": selected}, "v", "Option", 0, 3))
    finalize(attempt_id)
    return jsonify(ok=True)


# ---------- dashboards and reports ----------

def report_rows(user):
    where, params = ["a.submitted_at IS NOT NULL", "c.instructor_id = %s"], [user["id"]]
    for arg, column in (("course_id", "c.id"), ("assessment_id", "s.id")):
        if request.args.get(arg):
            where.append(f"{column} = %s")
            params.append(integer(request.args, arg, arg, 1, 2**31 - 1))
    if request.args.get("q"):
        pattern = like(request.args["q"])
        where.append("(u.name ILIKE %s OR u.roll_no ILIKE %s OR u.email ILIKE %s)")
        params += [pattern] * 3
    if request.args.get("outcome") in ("pass", "fail"):
        where.append("a.passed" if request.args["outcome"] == "pass" else "NOT a.passed")
    return many(
        f"""SELECT u.name AS student, u.roll_no, c.code AS course, s.title AS assessment,
                   a.score, a.total, a.percent, a.passed, a.submitted_at
            FROM attempts a JOIN users u ON u.id=a.student_id
            JOIN assessments s ON s.id=a.assessment_id JOIN courses c ON c.id=s.course_id
            WHERE {' AND '.join(where)} ORDER BY a.submitted_at DESC""", *params)


@bp.get("/reports")
@roles("instructor")
def report(user):
    finalize_expired()
    return jsonify(report_rows(user))


@bp.get("/reports.csv")
@roles("instructor")
def report_csv(user):
    finalize_expired()
    out = io.StringIO()
    writer = csv.writer(out)
    columns = ["student", "roll_no", "course", "assessment", "score", "total", "percent", "passed", "submitted_at"]
    writer.writerow(columns)
    for row in report_rows(user):
        values = [row[c] for c in columns]
        # Stop spreadsheet programs from running cell text as a formula.
        writer.writerow(["'" + v if isinstance(v, str) and v[:1] in "=+-@" else v for v in values])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="report.csv"'})


@bp.get("/dashboard")
@roles("admin", "instructor", "student")
def dashboard(user):
    finalize_expired()
    if user["role"] == "admin":
        return jsonify(one(
            """SELECT (SELECT COUNT(*) FROM users WHERE role='student')::int AS students,
                      (SELECT COUNT(*) FROM users WHERE role='instructor')::int AS instructors,
                      (SELECT COUNT(*) FROM courses)::int AS courses,
                      (SELECT COUNT(*) FROM enrollments)::int AS enrolments,
                      (SELECT COUNT(*) FROM attempts WHERE submitted_at IS NOT NULL)::int AS submissions"""))
    if user["role"] == "instructor":
        courses = many(
            """SELECT c.id, c.code, c.title,
                      (SELECT COUNT(*) FROM enrollments e WHERE e.course_id=c.id)::int AS students,
                      COUNT(a.id)::int AS submissions,
                      ROUND(AVG(a.percent)::numeric, 1) AS average,
                      ROUND((AVG(CASE WHEN a.passed THEN 100 ELSE 0 END) FILTER (WHERE a.id IS NOT NULL))::numeric, 1) AS pass_rate
               FROM courses c LEFT JOIN assessments s ON s.course_id=c.id
               LEFT JOIN attempts a ON a.assessment_id=s.id AND a.submitted_at IS NOT NULL
               WHERE c.instructor_id=%s GROUP BY c.id ORDER BY c.code""", user["id"])
        stats = topic_stats(course_ids={c["id"] for c in courses})
        topics = {}
        for s in stats:
            t = topics.setdefault((s["course_id"], s["topic_key"]),
                                  {"course": s["course"], "topic": s["topic"], "correct": 0, "total": 0})
            t["correct"] += s["correct"]
            t["total"] += s["total"]
        for t in topics.values():
            t["percent"] = round(t["correct"] * 100 / t["total"], 1)
        return jsonify(courses=courses, topics=list(topics.values()),
                       at_risk=sorted((s for s in stats if s["percent"] < 50), key=lambda s: s["percent"]))
    stats = topic_stats(student_id=user["id"], released_only=True)
    results = many(
        """SELECT a.id, s.title, c.title AS course, a.percent, a.passed, a.submitted_at
           FROM attempts a JOIN assessments s ON s.id=a.assessment_id JOIN courses c ON c.id=s.course_id
           JOIN enrollments e ON e.course_id=c.id AND e.student_id=a.student_id
           WHERE a.student_id=%s AND a.submitted_at IS NOT NULL AND (s.released OR s.auto_release)
           ORDER BY a.submitted_at DESC""", user["id"])
    pending = many(
        """SELECT s.id, s.title, s.course_id, c.title AS course, s.duration_minutes
           FROM assessments s JOIN courses c ON c.id=s.course_id
           JOIN enrollments e ON e.course_id=c.id AND e.student_id=%s
           LEFT JOIN attempts a ON a.assessment_id=s.id AND a.student_id=e.student_id
           WHERE s.published AND NOT s.released AND (a.id IS NULL OR a.submitted_at IS NULL)
           ORDER BY s.id""", user["id"])
    average = round(sum(r["percent"] for r in results) / len(results), 1) if results else None
    return jsonify(results=results, pending=pending, average=average, topics=stats,
                   recommendations=recommendations(stats))
