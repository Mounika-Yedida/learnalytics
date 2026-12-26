"""Sign-in, user management, course management and enrolment."""
import time

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from .common import ApiError, body, course_for, current_user, integer, like, roles, text
from .db import many, one, run

bp = Blueprint("admin", __name__, url_prefix="/api")
failed_logins = {}


def start_session(user):
    session.clear()
    session.permanent = True
    session["uid"] = user["id"]
    session["ver"] = user["session_version"]


@bp.post("/login")
def login():
    data = body()
    email = text(data, "email", "Email").lower()
    password = str(data.get("password") or "")
    recent = [t for t in failed_logins.get(email, []) if time.time() - t < 300]
    if len(recent) >= 10:
        raise ApiError("Too many failed attempts. Wait 5 minutes and try again.", 429)
    user = one("SELECT * FROM users WHERE email=%s AND active", email)
    if not user or not check_password_hash(user["password_hash"], password):
        failed_logins[email] = recent + [time.time()]
        raise ApiError("Wrong email or password.", 401)
    failed_logins.pop(email, None)
    start_session(user)
    return jsonify({k: user[k] for k in ("id", "name", "email", "role")})


@bp.post("/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@bp.get("/me")
def me():
    return jsonify(user=current_user())


def user_fields(data):
    name = text(data, "name", "Name", limit=100)
    email = text(data, "email", "Email", limit=200).lower()
    if "@" not in email:
        raise ApiError("Enter a valid email address.")
    role = data.get("role")
    if role not in ("admin", "instructor", "student"):
        raise ApiError("Choose a role.")
    return name, email, text(data, "roll_no", "Roll number", required=False, limit=50), role


def new_password(data):
    password = str(data.get("password") or "")
    if len(password) < 8:
        raise ApiError("Password must be at least 8 characters.")
    return generate_password_hash(password)


@bp.get("/users")
@roles("admin")
def list_users(user):
    where, params = ["TRUE"], []
    if request.args.get("role"):
        where.append("role = %s")
        params.append(request.args["role"])
    if request.args.get("q"):
        pattern = like(request.args["q"])
        where.append("(name ILIKE %s OR email ILIKE %s OR roll_no ILIKE %s)")
        params += [pattern] * 3
    return jsonify(many(f"SELECT id, name, email, roll_no, role, active FROM users "
                        f"WHERE {' AND '.join(where)} ORDER BY role, name", *params))


@bp.post("/users")
@roles("admin")
def create_user(user):
    data = body()
    name, email, roll, role = user_fields(data)
    row = one("INSERT INTO users (name, email, roll_no, role, password_hash) "
              "VALUES (%s,%s,%s,%s,%s) RETURNING id", name, email, roll, role, new_password(data))
    return jsonify(row), 201


@bp.put("/users/<int:user_id>")
@roles("admin")
def update_user(user, user_id):
    data = body()
    name, email, roll, role = user_fields(data)
    active = bool(data.get("active", True))
    old = one("SELECT role FROM users WHERE id=%s", user_id)
    if not old:
        raise ApiError("User not found.", 404)
    if old["role"] != role:
        raise ApiError("A role cannot be changed. Create a new account instead.")
    if user_id == user["id"] and not active:
        raise ApiError("You cannot deactivate your own account.")
    run("UPDATE users SET name=%s, email=%s, roll_no=%s, active=%s WHERE id=%s",
        name, email, roll, active, user_id)
    if data.get("password"):
        run("UPDATE users SET password_hash=%s WHERE id=%s", new_password(data), user_id)
    return jsonify(ok=True)


@bp.get("/courses")
@roles("admin", "instructor", "student")
def list_courses(user):
    where, params = ["TRUE"], []
    if user["role"] == "instructor":
        where.append("c.instructor_id = %s")
        params.append(user["id"])
    elif user["role"] == "student":
        where.append("EXISTS (SELECT 1 FROM enrollments e WHERE e.course_id=c.id AND e.student_id=%s)")
        params.append(user["id"])
    if request.args.get("q"):
        pattern = like(request.args["q"])
        where.append("(c.title ILIKE %s OR c.code ILIKE %s)")
        params += [pattern] * 2
    return jsonify(many(
        f"""SELECT c.*, u.name AS instructor,
                   (SELECT COUNT(*) FROM enrollments e WHERE e.course_id=c.id)::int AS students
            FROM courses c LEFT JOIN users u ON u.id=c.instructor_id
            WHERE {' AND '.join(where)} ORDER BY c.code""", *params))


@bp.get("/courses/<int:course_id>")
@roles("admin", "instructor", "student")
def get_course(user, course_id):
    return jsonify(course_for(user, course_id))


def course_fields(data):
    instructor = integer(data, "instructor_id", "Instructor", 1, 2**31 - 1)
    if not one("SELECT 1 AS ok FROM users WHERE id=%s AND role='instructor' AND active", instructor):
        raise ApiError("Choose an active instructor.")
    return (text(data, "code", "Course code", limit=20), text(data, "title", "Title", limit=150),
            text(data, "description", "Description", required=False), instructor)


@bp.post("/courses")
@roles("admin")
def create_course(user):
    row = one("INSERT INTO courses (code, title, description, instructor_id) VALUES (%s,%s,%s,%s) "
              "RETURNING id", *course_fields(body()))
    return jsonify(row), 201


@bp.put("/courses/<int:course_id>")
@roles("admin")
def update_course(user, course_id):
    course_for(user, course_id)
    run("UPDATE courses SET code=%s, title=%s, description=%s, instructor_id=%s WHERE id=%s",
        *course_fields(body()), course_id)
    return jsonify(ok=True)


@bp.delete("/courses/<int:course_id>")
@roles("admin")
def delete_course(user, course_id):
    course_for(user, course_id)
    run("DELETE FROM courses WHERE id=%s", course_id)
    return jsonify(ok=True)


@bp.get("/courses/<int:course_id>/students")
@roles("admin")
def course_students(user, course_id):
    course_for(user, course_id)
    return jsonify(many(
        """SELECT u.id, u.name, u.email, u.roll_no,
                  EXISTS (SELECT 1 FROM enrollments e WHERE e.course_id=%s AND e.student_id=u.id) AS enrolled
           FROM users u WHERE u.role='student' AND u.active ORDER BY u.name""", course_id))


@bp.put("/courses/<int:course_id>/students/<int:student_id>")
@roles("admin")
def set_enrolment(user, course_id, student_id):
    course_for(user, course_id)
    if not one("SELECT 1 AS ok FROM users WHERE id=%s AND role='student'", student_id):
        raise ApiError("Student not found.", 404)
    if body().get("enrolled"):
        run("INSERT INTO enrollments (course_id, student_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
            course_id, student_id)
    else:
        run("DELETE FROM enrollments WHERE course_id=%s AND student_id=%s", course_id, student_id)
    return jsonify(ok=True)
