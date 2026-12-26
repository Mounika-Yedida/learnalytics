"""Shared request helpers: errors, validation, authentication and course access."""
from functools import wraps

from flask import request, session

from .db import one


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def current_user():
    uid = session.get("uid")
    if not uid:
        return None
    # A password reset raises session_version, which signs out older sessions.
    return one("SELECT id, name, email, roll_no, role FROM users WHERE id=%s AND active AND session_version=%s",
               uid, session.get("ver", 0))


def roles(*allowed):
    """Only let signed-in users with one of these roles call the route."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                raise ApiError("Please sign in.", 401)
            if user["role"] not in allowed:
                raise ApiError("You do not have permission to do that.", 403)
            return fn(user, *args, **kwargs)
        return wrapper
    return decorator


def course_for(user, course_id):
    """Return the course only if this user may see it (checked on every request)."""
    course = one("SELECT * FROM courses WHERE id=%s", course_id)
    if course:
        if user["role"] == "admin":
            return course
        if user["role"] == "instructor" and course["instructor_id"] == user["id"]:
            return course
        if user["role"] == "student" and one(
                "SELECT 1 AS ok FROM enrollments WHERE course_id=%s AND student_id=%s",
                course_id, user["id"]):
            return course
    raise ApiError("Course not found.", 404)


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Invalid request body.")
    return data


def text(data, key, label, required=True, limit=2000):
    value = str(data.get(key) or "").strip()
    if required and not value:
        raise ApiError(f"{label} is required.")
    if len(value) > limit:
        raise ApiError(f"{label} is too long (maximum {limit} characters).")
    return value


def integer(data, key, label, low, high):
    try:
        value = int(data.get(key))
    except (TypeError, ValueError):
        raise ApiError(f"{label} must be a whole number.")
    if not low <= value <= high:
        raise ApiError(f"{label} must be between {low} and {high}.")
    return value


def like(term):
    """Turn a search box value into a safe ILIKE pattern."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
