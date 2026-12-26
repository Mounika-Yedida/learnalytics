"""Sign-up, Google sign-in, password reset, profile and AI checks. Erases TEST_DATABASE_URL."""
import io
import json
import time

from test_app import H, app, login, sql  # noqa: F401  (also skips if no test database)

from backend import ai, routes_account

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


def register(app, email, password="Password1", **extra):
    routes_account.limits.clear()
    client = app.test_client()
    reply = client.post("/api/register", json={"name": "Asha", "email": email, "password": password, **extra}, headers=H)
    return client, reply


def test_signup_only_creates_students(app):
    client, reply = register(app, "Asha@Example.com", role="admin")
    assert reply.status_code == 201 and reply.json["role"] == "student"
    assert client.get("/api/me").json["user"]["email"] == "asha@example.com"
    assert register(app, "asha@example.com")[1].status_code == 409
    assert register(app, "short@example.com", "123")[1].status_code == 400
    assert client.get("/api/users").status_code == 403


def test_profile_is_own_only_and_persists(app):
    client, _ = register(app, "a@example.com")
    other, _ = register(app, "b@example.com")
    data = {"id": "1", "role": "admin", "email": "x@example.com", "name": "Asha R", "phone": "+91 9000000000",
            "college": "NG College", "branch": "CSE", "graduation_year": "2027", "photo": (io.BytesIO(PNG), "a.png")}
    assert client.put("/api/profile", data=data, headers=H, content_type="multipart/form-data").status_code == 200
    client.post("/api/logout", headers=H)
    client.post("/api/login", json={"email": "a@example.com", "password": "Password1"}, headers=H)
    saved = client.get("/api/profile").json
    assert saved["college"] == "NG College" and saved["graduation_year"] == 2027 and saved["has_photo"]
    assert saved["role"] == "student" and saved["email"] == "a@example.com"
    assert client.get("/api/profile/photo").data == PNG
    assert other.get("/api/profile").json["college"] == ""
    assert other.get("/api/profile/photo").status_code == 404
    assert app.test_client().get("/api/profile").status_code == 401
    bad = {**data, "name": "Changed", "photo": (io.BytesIO(b"<svg/>"), "a.png")}
    assert client.put("/api/profile", data=bad, headers=H, content_type="multipart/form-data").status_code == 400
    assert client.get("/api/profile").json["name"] == "Asha R"


def test_password_reset_is_single_use_and_ends_sessions(app, monkeypatch, capsys):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    routes_account.limits.clear()
    old = login(app, "student@demo.edu")
    anon = app.test_client()
    unknown = anon.post("/api/forgot-password", json={"email": "no@demo.edu"}, headers=H)
    known = anon.post("/api/forgot-password", json={"email": "student@demo.edu"}, headers=H)
    assert unknown.json == known.json
    token = capsys.readouterr().out.split("#/reset/")[1].split()[0]
    body = {"token": token, "password": "NewPassword1"}
    assert anon.post("/api/reset-password", json={**body, "token": token + "x"}, headers=H).status_code == 400
    assert anon.post("/api/reset-password", json=body, headers=H).status_code == 200
    assert anon.post("/api/reset-password", json=body, headers=H).status_code == 400
    assert old.get("/api/me").json["user"] is None
    assert anon.post("/api/login", json={"email": "student@demo.edu", "password": "NewPassword1"}, headers=H).status_code == 200


def google(app, monkeypatch, email):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    monkeypatch.setattr(routes_account, "google_identity", lambda code: {"email": email, "name": "G User"})
    client = app.test_client()
    start = client.get("/api/auth/google")
    assert start.location.startswith("https://accounts.google.com/")
    with client.session_transaction() as s:
        state = s["oauth_state"]
    assert client.get("/api/auth/google/callback?code=c&state=wrong").location.endswith("google-failed")
    client.get("/api/auth/google")
    with client.session_transaction() as s:
        state = s["oauth_state"]
    client.get(f"/api/auth/google/callback?code=c&state={state}")
    return client


def test_google_sign_in(app, monkeypatch):
    assert google(app, monkeypatch, "new@gmail.com").get("/api/me").json["user"]["role"] == "student"
    teacher = google(app, monkeypatch, "instructor@demo.edu")
    assert teacher.get("/api/me").json["user"]["role"] == "instructor"  # existing role is kept
    squatter, _ = register(app, "victim@gmail.com")
    assert google(app, monkeypatch, "victim@gmail.com").get("/api/me").json["user"]
    assert squatter.get("/api/me").json["user"] is None
    assert app.test_client().post("/api/login", json={"email": "victim@gmail.com", "password": "Password1"},
                                  headers=H).status_code == 401


def test_google_token_checks(monkeypatch):
    import base64
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "s")
    monkeypatch.setenv("APP_URL", "https://x.test")
    claims = {"aud": "someone-else", "iss": "https://accounts.google.com", "exp": time.time() + 60,
              "email": "a@b.co", "email_verified": True}
    part = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    monkeypatch.setattr(routes_account.urllib.request, "urlopen",
                        lambda *a, **k: io.BytesIO(json.dumps({"id_token": f"h.{part}.s"}).encode()))
    try:
        routes_account.google_identity("c")
    except ValueError:
        return
    raise AssertionError("wrong audience accepted")


def test_ai_skips_duplicates_and_tops_up(monkeypatch):
    def reply(*items):
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(list(items))}]}}]}

    def q(text):
        return {"question": text, "options": ["a", "b", "c", "d"], "correct_index": 1, "explanation": "e"}

    replies = iter([reply(q("What is a heap?"), q("What is a trie?"), q("What is a trie ?")), reply(q("What is a graph?"))])
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(ai, "call_model", lambda *a: next(replies))
    made = ai.generate("DS", "Trees", "easy", 2, existing=["what is a HEAP"])
    assert [m["question"] for m in made] == ["What is a trie?", "What is a graph?"]
    assert all(m["options"][m["correct_index"]] == "b" for m in made)


def test_search_engine_files(app, monkeypatch):
    monkeypatch.setenv("APP_URL", "https://x.test")
    monkeypatch.setenv("GOOGLE_SITE_VERIFICATION", "abc")
    client = app.test_client()
    assert b"Sitemap: https://x.test/sitemap.xml" in client.get("/robots.txt").data
    assert b"<loc>https://x.test/</loc>" in client.get("/sitemap.xml").data
    page = client.get("/").data
    assert b'content="abc"' in page and b'href="https://x.test/"' in page
