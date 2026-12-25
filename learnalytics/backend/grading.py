"""Business logic: grading, expiry, topic analysis and recommendations."""
from .db import many, one, run

WEAK_BELOW = 50  # percent


def finalize(attempt_id):
    """Grade an attempt exactly once. Returns False if it was already submitted."""
    attempt = one("SELECT * FROM attempts WHERE id=%s FOR UPDATE", attempt_id)
    if not attempt or attempt["submitted_at"]:
        return False
    row = one(
        """SELECT COUNT(*)::int AS total,
                  COALESCE(SUM(CASE WHEN aa.selected_index = q.correct_index THEN 1 ELSE 0 END), 0)::int AS score,
                  MIN(s.passing_percent) AS passing
           FROM assessment_questions aq
           JOIN assessments s ON s.id = aq.assessment_id
           JOIN questions q ON q.id = aq.question_id
           LEFT JOIN attempt_answers aa ON aa.question_id = q.id AND aa.attempt_id = %s
           WHERE aq.assessment_id = %s""",
        attempt_id, attempt["assessment_id"])
    percent = round(row["score"] * 100 / row["total"], 2) if row["total"] else 0
    run("""UPDATE attempts SET submitted_at = LEAST(now(), deadline), score=%s, total=%s,
           percent=%s, passed=%s WHERE id=%s""",
        row["score"], row["total"], percent, percent >= row["passing"], attempt_id)
    return True


def finalize_expired():
    """Submit attempts whose time ran out, even if the student closed the browser."""
    for row in many("SELECT id FROM attempts WHERE submitted_at IS NULL AND deadline < now() - interval '5 seconds' ORDER BY id"):
        finalize(row["id"])


def topic_stats(course_ids=None, student_id=None, released_only=False):
    """Per student, course and topic score, calculated from stored answers."""
    where, params = ["a.submitted_at IS NOT NULL"], []
    if student_id:
        where.append("a.student_id = %s")
        params.append(student_id)
    if released_only:
        where.append("(s.released OR s.auto_release)")
    rows = many(
        f"""SELECT a.student_id, u.name AS student, c.id AS course_id, c.title AS course,
                   lower(q.topic) AS topic_key, MIN(q.topic) AS topic,
                   SUM(CASE WHEN aa.selected_index = q.correct_index THEN 1 ELSE 0 END)::int AS correct,
                   COUNT(*)::int AS total
            FROM attempts a
            JOIN users u ON u.id = a.student_id
            JOIN assessments s ON s.id = a.assessment_id
            JOIN courses c ON c.id = s.course_id
            JOIN enrollments e ON e.course_id = c.id AND e.student_id = a.student_id
            JOIN assessment_questions aq ON aq.assessment_id = s.id
            JOIN questions q ON q.id = aq.question_id
            LEFT JOIN attempt_answers aa ON aa.attempt_id = a.id AND aa.question_id = q.id
            WHERE {" AND ".join(where)}
            GROUP BY a.student_id, u.name, c.id, c.title, lower(q.topic)
            ORDER BY c.title, lower(q.topic), u.name""",
        *params)
    if course_ids is not None:
        rows = [r for r in rows if r["course_id"] in course_ids]
    for r in rows:
        r["percent"] = round(r["correct"] * 100 / r["total"], 1)
    return rows


def recommendations(stats):
    """One recommendation for every topic scored below 50%."""
    result = []
    for s in (x for x in stats if x["percent"] < WEAK_BELOW):
        materials = many(
            "SELECT id, title FROM materials WHERE course_id=%s AND lower(topic)=%s ORDER BY id",
            s["course_id"], s["topic_key"])
        if materials:
            advice = (f"You scored {s['percent']}% in {s['topic']}. Re-read the material listed here, "
                      "write short notes, then practise questions on this topic.")
        else:
            advice = (f"You scored {s['percent']}% in {s['topic']}. Revise your class notes on this topic "
                      "and ask your instructor for practice material.")
        result.append({"course_id": s["course_id"], "course": s["course"], "topic": s["topic"],
                       "percent": s["percent"], "advice": advice, "materials": materials})
    return sorted(result, key=lambda r: r["percent"])
