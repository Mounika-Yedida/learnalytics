"""Learning materials, question bank, AI generation and assessment setup."""
import base64
import io
import json
import time

from flask import Blueprint, Response, jsonify, request

from . import ai
from .common import ApiError, body, course_for, integer, like, roles, text
from .db import many, one, run

bp = Blueprint("content", __name__, url_prefix="/api")
ai_calls = {}
MAX_FILE = 3 * 1024 * 1024


def owned(user, table, item_id):
    """Fetch a row and make sure the user may access its course."""
    row = one(f"SELECT * FROM {table} WHERE id=%s", item_id)  # table is a constant, never user input
    if not row:
        raise ApiError("Not found.", 404)
    course_for(user, row["course_id"])
    return row


# ---------- learning materials ----------

def read_upload():
    """Return (fields, file_name, file_base64, extracted_text) from JSON or a multipart form."""
    if not request.mimetype.startswith("multipart/"):
        return body(), None, None, ""
    file = request.files.get("file")
    if not file or not file.filename:
        return request.form, None, None, ""
    name = file.filename.replace("\\", "/").split("/")[-1][:150]
    ext = name.lower().rsplit(".", 1)[-1]
    if ext not in ("pdf", "txt", "md"):
        raise ApiError("Upload a PDF, TXT or MD file.")
    raw = file.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise ApiError("The file is larger than 3 MB.")
    if ext == "pdf":
        try:
            from pypdf import PdfReader
            extracted = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages)
        except Exception:
            raise ApiError("That PDF could not be read.")
    else:
        extracted = raw.decode("utf-8", "replace")
    return request.form, name, base64.b64encode(raw).decode(), extracted.replace("\x00", "")[:100000]


def material_fields(data, extracted):
    link = text(data, "link", "Link", required=False, limit=500)
    if link and not link.startswith(("http://", "https://")):
        raise ApiError("The link must start with http:// or https://")
    content = text(data, "content", "Content", required=False, limit=100000) or extracted
    return text(data, "title", "Title", limit=200), text(data, "topic", "Topic", limit=100), content, link


@bp.get("/courses/<int:course_id>/materials")
@roles("admin", "instructor", "student")
def list_materials(user, course_id):
    course_for(user, course_id)
    where, params = ["course_id = %s"], [course_id]
    if request.args.get("q"):
        pattern = like(request.args["q"])
        where.append("(title ILIKE %s OR topic ILIKE %s OR content ILIKE %s)")
        params += [pattern] * 3
    return jsonify(many(f"SELECT id, title, topic, content, link, file_name FROM materials "
                        f"WHERE {' AND '.join(where)} ORDER BY lower(topic), id", *params))


@bp.post("/courses/<int:course_id>/materials")
@roles("instructor")
def add_material(user, course_id):
    course_for(user, course_id)
    data, name, encoded, extracted = read_upload()
    title, topic, content, link = material_fields(data, extracted)
    if not (content or link or name):
        raise ApiError("Add some text, a link or a file.")
    row = one("INSERT INTO materials (course_id, title, topic, content, link, file_name, file_data) "
              "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
              course_id, title, topic, content, link, name, encoded)
    return jsonify(row), 201


@bp.put("/materials/<int:material_id>")
@roles("instructor")
def edit_material(user, material_id):
    owned(user, "materials", material_id)
    title, topic, content, link = material_fields(body(), "")
    run("UPDATE materials SET title=%s, topic=%s, content=%s, link=%s WHERE id=%s",
        title, topic, content, link, material_id)
    return jsonify(ok=True)


@bp.delete("/materials/<int:material_id>")
@roles("instructor")
def delete_material(user, material_id):
    owned(user, "materials", material_id)
    run("DELETE FROM materials WHERE id=%s", material_id)
    return jsonify(ok=True)


@bp.get("/materials/<int:material_id>/file")
@roles("admin", "instructor", "student")
def download_material(user, material_id):
    m = owned(user, "materials", material_id)
    if not m["file_data"]:
        raise ApiError("No file attached.", 404)
    safe = "".join(c if c.isascii() and (c.isalnum() or c in "._- ") else "_" for c in m["file_name"])
    return Response(base64.b64decode(m["file_data"]), mimetype="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{safe}"'})


# ---------- question bank ----------

def question_fields(data):
    options = data.get("options")
    if not isinstance(options, list) or len(options) != 4:
        raise ApiError("Provide exactly 4 options.")
    options = [str(o).strip() for o in options]
    if not all(options) or len(set(options)) != 4:
        raise ApiError("The 4 options must be filled in and different.")
    if data.get("difficulty") not in ("easy", "medium", "hard"):
        raise ApiError("Choose a difficulty.")
    return (text(data, "topic", "Topic", limit=100), data["difficulty"], text(data, "body", "Question"),
            json.dumps(options), integer(data, "correct_index", "Correct option", 0, 3),
            text(data, "explanation", "Explanation", required=False))


def ensure_unlocked(question_id):
    if one("""SELECT 1 AS ok FROM assessment_questions aq JOIN assessments s ON s.id=aq.assessment_id
              WHERE aq.question_id=%s AND s.published LIMIT 1""", question_id):
        raise ApiError("This question is in a published assessment and can no longer be changed.", 409)


@bp.get("/courses/<int:course_id>/questions")
@roles("instructor")
def list_questions(user, course_id):
    course_for(user, course_id)
    where, params = ["course_id = %s"], [course_id]
    for column in ("difficulty", "status"):
        if request.args.get(column):
            where.append(f"{column} = %s")
            params.append(request.args[column])
    for column, arg in (("body", "q"), ("topic", "topic")):
        if request.args.get(arg):
            where.append(f"{column} ILIKE %s")
            params.append(like(request.args[arg]))
    return jsonify(many(f"SELECT * FROM questions WHERE {' AND '.join(where)} ORDER BY id DESC", *params))


@bp.post("/courses/<int:course_id>/questions")
@roles("instructor")
def add_question(user, course_id):
    course_for(user, course_id)
    row = one("INSERT INTO questions (course_id, topic, difficulty, body, options, correct_index, explanation) "
              "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id", course_id, *question_fields(body()))
    return jsonify(row), 201


@bp.put("/questions/<int:question_id>")
@roles("instructor")
def edit_question(user, question_id):
    owned(user, "questions", question_id)
    ensure_unlocked(question_id)
    # Any edit sends the question back to draft, so it must be approved again.
    run("UPDATE questions SET topic=%s, difficulty=%s, body=%s, options=%s, correct_index=%s, "
        "explanation=%s, status='draft' WHERE id=%s", *question_fields(body()), question_id)
    return jsonify(ok=True)


@bp.post("/questions/<int:question_id>/approve")
@roles("instructor")
def approve_question(user, question_id):
    owned(user, "questions", question_id)
    run("UPDATE questions SET status='approved' WHERE id=%s", question_id)
    return jsonify(ok=True)


@bp.delete("/questions/<int:question_id>")
@roles("instructor")
def delete_question(user, question_id):
    owned(user, "questions", question_id)
    ensure_unlocked(question_id)
    run("DELETE FROM questions WHERE id=%s", question_id)
    return jsonify(ok=True)


@bp.post("/courses/<int:course_id>/generate")
@roles("instructor")
def generate_questions(user, course_id):
    course = course_for(user, course_id)
    data = body()
    count = integer(data, "count", "Number of questions", 1, 10)
    difficulty = data.get("difficulty")
    if difficulty not in ("easy", "medium", "hard"):
        raise ApiError("Choose a difficulty.")
    material = None
    if data.get("material_id"):
        material = owned(user, "materials", integer(data, "material_id", "Material", 1, 2**31 - 1))
        if material["course_id"] != course_id:
            raise ApiError("That material belongs to another course.")
        if not material["content"].strip():
            raise ApiError("That material has no readable text to generate from.")
    topic = text(data, "topic", "Topic", required=not material, limit=100) or material["topic"]
    recent = [t for t in ai_calls.get(user["id"], []) if time.time() - t < 3600]
    if len(recent) >= 30:
        raise ApiError("AI limit reached (30 requests per hour).", 429)
    ai_calls[user["id"]] = recent + [time.time()]
    existing = [r["body"] for r in many(
        "SELECT body FROM questions WHERE course_id=%s ORDER BY (lower(topic)=lower(%s)) DESC, id DESC",
        course_id, topic)]
    questions = ai.generate(course["title"], topic, difficulty, count,
                            material["content"] if material else "", existing)
    for q in questions:
        run("INSERT INTO questions (course_id, topic, difficulty, body, options, correct_index, explanation, source) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,'ai')",
            course_id, topic, difficulty, q["question"], json.dumps(q["options"]),
            q["correct_index"], q["explanation"])
    return jsonify(created=len(questions)), 201


# ---------- assessments ----------

def assessment_fields(data, course_id):
    ids = data.get("question_ids")
    if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
        raise ApiError("Choose questions.")
    ids = list(dict.fromkeys(ids))
    approved = {r["id"] for r in many(
        "SELECT id FROM questions WHERE course_id=%s AND status='approved'", course_id)}
    if any(i not in approved for i in ids):
        raise ApiError("Only approved questions from this course can be added.")
    return (text(data, "title", "Title", limit=200),
            integer(data, "duration_minutes", "Duration (minutes)", 1, 300),
            integer(data, "passing_percent", "Passing marks (%)", 1, 100),
            bool(data.get("auto_release"))), ids


def save_questions(assessment_id, ids):
    run("DELETE FROM assessment_questions WHERE assessment_id=%s", assessment_id)
    for position, question_id in enumerate(ids):
        run("INSERT INTO assessment_questions (assessment_id, question_id, position) VALUES (%s,%s,%s)",
            assessment_id, question_id, position)


def draft_only(user, assessment_id):
    assessment = owned(user, "assessments", assessment_id)
    if assessment["published"]:
        raise ApiError("A published assessment cannot be changed.", 409)
    return assessment


@bp.post("/courses/<int:course_id>/assessments")
@roles("instructor")
def create_assessment(user, course_id):
    course_for(user, course_id)
    fields, ids = assessment_fields(body(), course_id)
    row = one("INSERT INTO assessments (course_id, title, duration_minutes, passing_percent, auto_release) "
              "VALUES (%s,%s,%s,%s,%s) RETURNING id", course_id, *fields)
    save_questions(row["id"], ids)
    return jsonify(row), 201


@bp.put("/assessments/<int:assessment_id>")
@roles("instructor")
def edit_assessment(user, assessment_id):
    assessment = draft_only(user, assessment_id)
    fields, ids = assessment_fields(body(), assessment["course_id"])
    run("UPDATE assessments SET title=%s, duration_minutes=%s, passing_percent=%s, auto_release=%s WHERE id=%s",
        *fields, assessment_id)
    save_questions(assessment_id, ids)
    return jsonify(ok=True)


@bp.delete("/assessments/<int:assessment_id>")
@roles("instructor")
def delete_assessment(user, assessment_id):
    draft_only(user, assessment_id)
    run("DELETE FROM assessments WHERE id=%s", assessment_id)
    return jsonify(ok=True)


@bp.post("/assessments/<int:assessment_id>/publish")
@roles("instructor")
def publish(user, assessment_id):
    draft_only(user, assessment_id)
    row = one("""SELECT COUNT(*)::int AS total, COUNT(*) FILTER (WHERE q.status<>'approved')::int AS pending
                 FROM assessment_questions aq JOIN questions q ON q.id=aq.question_id
                 WHERE aq.assessment_id=%s""", assessment_id)
    if not row["total"]:
        raise ApiError("Add at least one question before publishing.")
    if row["pending"]:
        raise ApiError("Approve every question before publishing.")
    run("UPDATE assessments SET published=TRUE WHERE id=%s", assessment_id)
    return jsonify(ok=True)


@bp.post("/assessments/<int:assessment_id>/release")
@roles("instructor")
def release(user, assessment_id):
    if not owned(user, "assessments", assessment_id)["published"]:
        raise ApiError("Publish the assessment first.")
    # Releasing closes the assessment. Anyone still working is stopped at their saved answers.
    run("UPDATE assessments SET released=TRUE WHERE id=%s", assessment_id)
    run("UPDATE attempts SET deadline=now() WHERE assessment_id=%s AND submitted_at IS NULL", assessment_id)
    return jsonify(ok=True)
