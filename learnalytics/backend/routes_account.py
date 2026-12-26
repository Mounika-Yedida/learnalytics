"""Self sign-up, Google sign-in, password reset and the signed-in user's own profile."""
import base64
import json
import os
import re
import secrets
import smtplib
import threading
import time
import urllib.parse
import urllib.request
from datetime import date
from email.message import EmailMessage

from flask import Blueprint, Response, current_app, jsonify, redirect, request, session
from itsdangerous import BadSignature, URLSafeTimedSerializer
from werkzeug.security import generate_password_hash

from .common import ApiError, body, roles, text
from .db import db, one, run
from .routes_admin import failed_logins, new_password, start_session
from .site import public_url

bp = Blueprint("account", __name__, url_prefix="/api")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RESET_SECONDS = 30 * 60
MAX_PHOTO = 1024 * 1024
RESET_REPLY = "If an account exists for that email, a reset link has been sent. It works for 30 minutes."
limits = {}


def limit(key, most, seconds):
    recent = [t for t in limits.get(key, []) if time.time() - t < seconds]
    if len(recent) >= most:
        raise ApiError("Too many requests. Please try again later.", 429)
    limits[key] = recent + [time.time()]


def clean_email(data):
    email = text(data, "email", "Email", limit=200).lower()
    if not EMAIL.match(email):
        raise ApiError("Enter a valid email address.")
    return email


def public_user(user):
    return {k: user[k] for k in ("id", "name", "email", "role")}


def google_keys():
    return os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("GOOGLE_CLIENT_SECRET")


@bp.get("/config")
def config():
    return jsonify(google=all(google_keys()))


# ---------- sign-up ----------

@bp.post("/register")
def register():
    data = body()
    name = text(data, "name", "Name", limit=100)
    email = clean_email(data)
    password_hash = new_password(data)
    limit(("register", request.remote_addr), 10, 3600)
    if one("SELECT 1 AS ok FROM users WHERE lower(email)=%s", email):
        raise ApiError("An account with that email already exists. Sign in or reset your password.", 409)
    # Public sign-up only ever creates students. Staff accounts are still made by the admin.
    user = one("INSERT INTO users (name, email, roll_no, role, password_hash, email_verified) "
               "VALUES (%s,%s,'','student',%s,FALSE) RETURNING *", name, email, password_hash)
    start_session(user)
    return jsonify(public_user(user)), 201


# ---------- Google sign-in (OAuth 2.0 authorization code flow) ----------

def google_redirect_uri():
    return public_url() + "/api/auth/google/callback"


@bp.get("/auth/google")
def google_start():
    client_id, secret = google_keys()
    if not (client_id and secret):
        return redirect("/#/signin/google-off")
    state = secrets.token_urlsafe(24)
    session["oauth_state"] = state
    return redirect("https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": google_redirect_uri(), "response_type": "code",
        "scope": "openid email profile", "state": state, "prompt": "select_account"}))


def google_identity(code):
    """Swap the one-time code for Google's ID token. It comes straight from Google over HTTPS."""
    client_id, secret = google_keys()
    form = urllib.parse.urlencode({
        "code": code, "client_id": client_id, "client_secret": secret,
        "redirect_uri": google_redirect_uri(), "grant_type": "authorization_code"}).encode()
    with urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=form),
                                timeout=20) as res:
        token = json.load(res)["id_token"]
    part = token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    if (claims.get("aud") != client_id
            or claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com")
            or claims.get("exp", 0) < time.time()
            or claims.get("email_verified") not in (True, "true")):
        raise ValueError("Google token rejected")
    return claims


@bp.get("/auth/google/callback")
def google_callback():
    state = session.pop("oauth_state", None)
    if not state or request.args.get("state") != state or not request.args.get("code"):
        return redirect("/#/signin/google-failed")
    try:
        claims = google_identity(request.args["code"])
        email = claims["email"].lower()
    except (OSError, ValueError, KeyError, IndexError) as err:
        current_app.logger.warning("Google sign-in failed: %s", err)
        return redirect("/#/signin/google-failed")
    user = one("SELECT * FROM users WHERE lower(email)=%s", email)
    unusable = generate_password_hash(secrets.token_urlsafe(32))
    if not user:
        user = one("INSERT INTO users (name, email, roll_no, role, password_hash) "
                   "VALUES (%s,%s,'','student',%s) RETURNING *",
                   (claims.get("name") or email.split("@")[0])[:100], email, unusable)
    elif not user["active"]:
        return redirect("/#/signin/inactive")
    elif not user["email_verified"]:
        # Someone signed up with this address without proving they own it. Google has now proved
        # who does, so the old password and any open sessions stop working.
        user = one("UPDATE users SET email_verified=TRUE, password_hash=%s, session_version=session_version+1 "
                   "WHERE id=%s RETURNING *", unusable, user["id"])
    start_session(user)
    return redirect("/")


# ---------- forgot / reset password ----------

def signer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="password-reset")


def send_email(to, subject, message):
    """Send through Brevo's web API if configured, otherwise through SMTP."""
    sender = os.environ.get("MAIL_FROM") or os.environ.get("SMTP_USER")
    if os.environ.get("BREVO_API_KEY"):
        req = urllib.request.Request(
            "https://api.brevo.com/v3/smtp/email",
            data=json.dumps({"sender": {"email": sender, "name": "LearnAlytics"}, "to": [{"email": to}],
                             "subject": subject, "textContent": message}).encode(),
            headers={"api-key": os.environ["BREVO_API_KEY"], "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=20).close()
        return
    mail = EmailMessage()
    mail["From"], mail["To"], mail["Subject"] = sender, to, subject
    mail.set_content(message)
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT") or 587), timeout=20) as server:
        server.starttls()
        server.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        server.send_message(mail)


def mail_configured():
    return bool(os.environ.get("BREVO_API_KEY") or os.environ.get("SMTP_HOST"))


def deliver(app, to, message):
    try:
        send_email(to, "Reset your LearnAlytics password", message)
    except Exception as err:  # runs in the background, so log instead of failing the request
        app.logger.error("Could not send the reset email: %s", err)


@bp.post("/forgot-password")
def forgot_password():
    email = clean_email(body())
    limit(("forgot-ip", request.remote_addr), 10, 3600)
    limit(("forgot", email), 3, 3600)
    production = os.environ.get("APP_ENV") == "production"
    if production and not mail_configured():
        raise ApiError("Password reset email is not set up yet. Please ask your administrator.", 503)
    user = one("SELECT id, email, password_hash FROM users WHERE lower(email)=%s AND active", email)
    if user:
        # Part of the current password hash is signed in, so each link works only once.
        token = signer().dumps({"id": user["id"], "h": user["password_hash"][-16:]})
        link = f"{public_url()}/#/reset/{token}"
        message = (f"Use this link to choose a new password. It works for 30 minutes.\n\n{link}\n\n"
                   "If you did not ask for this, ignore this email.")
        if mail_configured():
            threading.Thread(target=deliver, args=(current_app._get_current_object(), user["email"], message),
                             daemon=True).start()
        else:  # local development only
            print(f"\nPassword reset link for {user['email']}:\n{link}\n", flush=True)
    return jsonify(message=RESET_REPLY)


@bp.post("/reset-password")
def reset_password():
    data = body()
    expired = ApiError("This reset link is invalid or has expired. Request a new one.")
    try:
        claim = signer().loads(str(data.get("token") or ""), max_age=RESET_SECONDS)
    except BadSignature:
        raise expired
    password_hash = new_password(data)
    user = one("SELECT id, email, password_hash FROM users WHERE id=%s AND active FOR UPDATE", claim["id"])
    if not user or user["password_hash"][-16:] != claim["h"]:
        raise expired
    run("UPDATE users SET password_hash=%s, email_verified=TRUE, session_version=session_version+1 WHERE id=%s",
        password_hash, user["id"])
    failed_logins.pop(user["email"], None)
    session.clear()
    return jsonify(ok=True)


# ---------- own profile (the user always comes from the session, never from the request) ----------

def profile_of(user_id):
    return one("SELECT name, email, phone, college, branch, graduation_year, role, "
               "photo IS NOT NULL AS has_photo FROM users WHERE id=%s", user_id)


@bp.get("/profile")
@roles("admin", "instructor", "student")
def get_profile(user):
    return jsonify(profile_of(user["id"]))


def image_type(raw):
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    raise ApiError("The picture must be a JPG, PNG or WEBP image.")


@bp.put("/profile")
@roles("admin", "instructor", "student")
def save_profile(user):
    """Multipart form: the text fields plus an optional picture. All saved together or not at all."""
    data = request.form
    name = text(data, "name", "Name", limit=100)
    phone = text(data, "phone", "Phone number", required=False, limit=20)
    if phone and not re.fullmatch(r"\+?[0-9 ()-]{7,20}", phone):
        raise ApiError("Enter a valid phone number.")
    college = text(data, "college", "College", required=False, limit=150)
    branch = text(data, "branch", "Branch", required=False, limit=100)
    year = text(data, "graduation_year", "Graduation year", required=False, limit=4) or None
    if year is not None:
        if not re.fullmatch(r"[0-9]{4}", year) or not 1950 <= int(year) <= date.today().year + 10:
            raise ApiError("Enter a valid graduation year.")
        year = int(year)
    file = request.files.get("photo")
    if file and file.filename:
        raw = file.read(MAX_PHOTO + 1)
        if len(raw) > MAX_PHOTO:
            raise ApiError("The picture is larger than 1 MB.")
        kind = image_type(raw)
        run("UPDATE users SET photo=%s, photo_type=%s WHERE id=%s",
            base64.b64encode(raw).decode(), kind, user["id"])
    run("UPDATE users SET name=%s, phone=%s, college=%s, branch=%s, graduation_year=%s WHERE id=%s",
        name, phone, college, branch, year, user["id"])
    db().commit()
    return jsonify(profile_of(user["id"]))


@bp.get("/profile/photo")
@roles("admin", "instructor", "student")
def get_photo(user):
    row = one("SELECT photo, photo_type FROM users WHERE id=%s", user["id"])
    if not row["photo"]:
        raise ApiError("No picture.", 404)
    return Response(base64.b64decode(row["photo"]), mimetype=row["photo_type"])
