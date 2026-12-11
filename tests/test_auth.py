"""Accounts, sessions and the role each action needs."""

from datetime import timedelta

from fastapi.testclient import TestClient
import pytest

from app import auth
from app.main import create_app, local_path

BASE_URL = "http://localhost"
ORIGIN = {"Origin": BASE_URL}
PASSWORD = "correct horse battery"
REVIEW = {"reviewer": "Someone Else", "decision": "confirmed", "rationale": "Reconcile the schedule."}
ACCOUNTS = {"asha": ["reviewer"], "bala": ["uploader"], "chitra": ["exporter"], "dev": ["admin"]}


@pytest.fixture
def site(tmp_path):
    db_path = tmp_path / "review.db"
    users = tmp_path / "review-users.sqlite3"
    for name, roles in ACCOUNTS.items():
        auth.create_user(users, name, PASSWORD, roles)
    app = create_app(db_path=db_path, require_login=True)

    def browser(name=None):
        client = TestClient(app, base_url=BASE_URL, follow_redirects=False)
        if name:
            signed_in = client.post("/login", data={"username": name, "password": PASSWORD}, headers=ORIGIN)
            assert signed_in.status_code == 303
        return client

    with TestClient(app, base_url=BASE_URL):  # run startup once
        yield app, users, browser


def test_passwords_roles_and_sessions(tmp_path):
    db = tmp_path / "users.sqlite3"
    auth.create_user(db, "Asha", PASSWORD, ["reviewer", "uploader"])
    with pytest.raises(ValueError, match="already exists"):
        auth.create_user(db, "asha", PASSWORD, ["reviewer"])
    for name, password, roles in (("a", PASSWORD, ["reviewer"]), ("ravi", "short", ["reviewer"]),
                                  ("ravi", PASSWORD, ["owner"]), ("ravi", PASSWORD, [])):
        with pytest.raises(ValueError):
            auth.create_user(db, name, password, roles)
    assert auth.list_users(db) == [("Asha", "reviewer,uploader", False)]
    assert PASSWORD.encode() not in db.read_bytes()

    user = auth.authenticate(db, "ASHA", PASSWORD)
    assert user.can("reviewer") and user.can("uploader") and not user.can("exporter")
    assert auth.authenticate(db, "asha", PASSWORD + "!") is None
    assert auth.authenticate(db, "nobody", PASSWORD) is None

    token = auth.start_session(db, user)
    assert auth.session_user(db, token) == user
    assert auth.session_user(db, token + "x") is None and auth.session_user(db, None) is None
    assert token.encode() not in db.read_bytes()
    auth.set_roles(db, "asha", ["admin"])  # any change to an account signs it out
    assert auth.session_user(db, token) is None
    assert auth.authenticate(db, "asha", PASSWORD).can("exporter")
    auth.set_disabled(db, "asha", True)
    assert auth.authenticate(db, "asha", PASSWORD) is None
    with pytest.raises(ValueError, match="No account"):
        auth.set_password(db, "nobody", PASSWORD)


def test_sessions_expire(tmp_path, monkeypatch):
    db = tmp_path / "users.sqlite3"
    auth.create_user(db, "asha", PASSWORD, ["reviewer"])
    token = auth.start_session(db, auth.authenticate(db, "asha", PASSWORD))
    later = auth._now() + timedelta(hours=auth.SESSION_HOURS, minutes=1)
    monkeypatch.setattr(auth, "_now", lambda: later)
    assert auth.session_user(db, token) is None


def test_each_change_names_its_role_and_unlisted_changes_need_admin():
    run = "/" + "a" * 32
    assert auth.required_role("POST", f"/package-audit{run}/review") == "reviewer"
    assert auth.required_role("POST", f"/api/audits{run}/review") == "reviewer"
    assert auth.required_role("POST", "/audits/abc/review") == "reviewer"
    assert auth.required_role("POST", "/package-audit/upload") == "uploader"
    assert auth.required_role("POST", f"/package-audit/drafts{run}/audit") == "uploader"
    assert auth.required_role("POST", "/api/extract/schedule") == "uploader"
    assert auth.required_role("GET", f"/api/audits{run}/export.pdf") == "exporter"
    assert auth.required_role("GET", f"/api/audits{run}") is None
    assert auth.required_role("POST", "/logout") is None
    assert auth.required_role("POST", "/some/new/route") == "admin"
    assert auth.required_role("DELETE", f"/api/audits{run}") == "admin"


def test_every_route_that_changes_something_is_listed(site):
    app, _, _ = site
    for route in app.routes:
        for method in getattr(route, "methods", None) or ():
            if method not in ("GET", "HEAD", "OPTIONS") and route.path != "/login":
                path = route.path.replace("{run_id}", "a" * 32).replace("{draft_id}", "a" * 32)
                path = path.replace("{audit_id}", "abc").replace("{kind}", "schedule")
                assert auth.required_role(method, path) != "admin", f"{method} {route.path} is not in POLICY"


def test_pages_and_api_need_a_session(site):
    _, _, browser = site
    visitor = browser()
    assert visitor.get("/").headers["location"] == "/login"
    assert visitor.get("/package-audit").headers["location"] == "/login?next=/package-audit"
    assert visitor.get("/docs").status_code == 303
    assert visitor.get("/api/audits/" + "a" * 32).status_code == 401
    assert visitor.get("/sources/schedule/original.pdf").status_code == 303
    assert visitor.post("/package-audit/demo", headers=ORIGIN).headers["location"] == "/login"
    assert visitor.post("/api/audits", json={}, headers=ORIGIN).status_code == 401
    assert visitor.get("/static/audit.css").status_code == 200
    page = visitor.get("/login?next=/package-audit")
    assert page.status_code == 200 and 'name="next" value="/package-audit"' in page.text
    assert "No accounts exist yet" not in page.text


def test_sign_in_and_out(site):
    _, _, browser = site
    client = browser()
    wrong = client.post("/login", data={"username": "asha", "password": "wrong password"}, headers=ORIGIN)
    assert wrong.status_code == 401 and "do not match" in wrong.text
    unknown = client.post("/login", data={"username": "nobody", "password": PASSWORD}, headers=ORIGIN)
    assert unknown.status_code == 401 and unknown.text == wrong.text
    foreign = client.post("/login", data={"username": "asha", "password": PASSWORD},
                          headers={"Origin": "http://elsewhere.example"})
    assert foreign.status_code == 403

    signed_in = client.post("/login", headers=ORIGIN,
                            data={"username": "asha", "password": PASSWORD, "next": "/package-audit"})
    assert signed_in.headers["location"] == "/package-audit"
    cookie = signed_in.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "max-age=43200" in cookie
    home = client.get("/")
    assert home.status_code == 200 and "asha · reviewer" in home.text and "Sign out" in home.text
    assert home.headers["cache-control"] == "no-store"

    token = client.cookies[auth.COOKIE]
    assert client.post("/logout", headers=ORIGIN).headers["location"] == "/login"
    assert client.get("/").status_code == 303
    client.cookies.set(auth.COOKIE, token)  # a copied cookie is dead after sign-out
    assert client.get("/").status_code == 303


@pytest.mark.parametrize("target, expected", [
    ("/package-audit", "/package-audit"), ("//elsewhere.example", "/"), ("https://elsewhere.example", "/"),
    ("/\\elsewhere.example", "/"), ("", "/"),
])
def test_sign_in_only_returns_to_this_site(target, expected):
    assert local_path(target) == expected


def test_roles_limit_what_an_account_can_do(site):
    _, _, browser = site
    reviewer, uploader, exporter, admin = (browser(name) for name in ACCOUNTS)

    refused = reviewer.post("/package-audit/demo", headers=ORIGIN)
    assert refused.status_code == 403 and "needs the uploader role" in refused.text
    assert "Starting an audit needs the uploader role." in reviewer.get("/package-audit").text
    started = uploader.post("/package-audit/demo", headers=ORIGIN)
    assert started.status_code == 303
    run_id = started.headers["location"][-32:]

    # Everyone signed in can read the audit. Only an exporter can download the report files.
    for client in (reviewer, uploader, exporter, admin):
        assert client.get(f"/api/audits/{run_id}").status_code == 200
    assert uploader.get(f"/api/audits/{run_id}/export.pdf").status_code == 403
    assert "PDF report" not in uploader.get(f"/package-audit/{run_id}").text
    assert exporter.get(f"/api/audits/{run_id}/export.xlsx").status_code == 200
    assert "PDF report" in exporter.get(f"/package-audit/{run_id}").text

    for client in (uploader, exporter):
        assert client.post(f"/package-audit/{run_id}/review", data=REVIEW, headers=ORIGIN).status_code == 403
        assert client.post(f"/api/audits/{run_id}/review", json=REVIEW, headers=ORIGIN).status_code == 403
        assert "needs the reviewer role" in client.get(f"/package-audit/{run_id}").text
    assert reviewer.post(f"/package-audit/{run_id}/review", data=REVIEW, headers=ORIGIN).status_code == 303
    # The decision is recorded under the signed-in account, not the name in the form.
    assert admin.get(f"/api/audits/{run_id}").json()["review"]["reviewer"] == "asha"

    second = admin.post("/package-audit/demo", headers=ORIGIN).headers["location"][-32:]
    assert admin.post(f"/api/audits/{second}/review", json=REVIEW, headers=ORIGIN).status_code == 200
    assert admin.get(f"/api/audits/{second}").json()["review"]["reviewer"] == "dev"
    assert admin.get(f"/api/audits/{second}/export.pdf").status_code == 200


def test_width_audit_decisions_carry_the_account_name(site):
    app, _, browser = site
    path = f"/audits/{app.state.audit.id}/review"
    assert browser("bala").post(path, data=REVIEW, headers=ORIGIN).status_code == 403
    reviewer = browser("asha")
    assert reviewer.post(path, data=REVIEW, headers=ORIGIN).status_code == 303
    page = reviewer.get("/").text
    assert "Recorded under your account, asha." in page and 'id="reviewer"' not in page
    assert "Someone Else" not in page


def test_disabling_an_account_ends_its_session(site):
    _, users, browser = site
    client = browser("asha")
    assert client.get("/").status_code == 200
    auth.set_disabled(users, "asha", True)
    assert client.get("/").status_code == 303
    assert client.post("/login", data={"username": "asha", "password": PASSWORD}, headers=ORIGIN).status_code == 401


def test_repeated_failures_pause_sign_in_for_that_name(site):
    _, _, browser = site
    client = browser()
    for _ in range(auth.MAX_FAILURES):
        assert client.post("/login", data={"username": "Asha", "password": "wrong password"},
                           headers=ORIGIN).status_code == 401
    blocked = client.post("/login", data={"username": "asha", "password": PASSWORD}, headers=ORIGIN)
    assert blocked.status_code == 429 and "Too many failed attempts" in blocked.text
    assert client.post("/login", data={"username": "bala", "password": PASSWORD}, headers=ORIGIN).status_code == 303


def test_first_run_explains_how_to_create_an_account(tmp_path):
    with TestClient(create_app(db_path=tmp_path / "review.db", require_login=True), base_url=BASE_URL) as client:
        page = client.get("/login")
        assert "No accounts exist yet" in page.text and "python -m app.auth create" in page.text


def test_without_login_the_app_stays_open(tmp_path):
    with TestClient(create_app(db_path=tmp_path / "review.db"), base_url=BASE_URL,
                    follow_redirects=False) as client:
        page = client.get("/")
        assert page.status_code == 200 and "Sign out" not in page.text and 'id="reviewer"' in page.text
        assert client.get("/login").headers["location"] == "/"


def test_command_line_manages_accounts(tmp_path, monkeypatch, capsys):
    db = tmp_path / "users.sqlite3"
    monkeypatch.setattr(auth, "getpass", lambda prompt: PASSWORD)
    assert auth.main(["--db", str(db), "create", "asha", "--roles", "reviewer,exporter"]) == 0
    assert auth.main(["--db", str(db), "create", "asha", "--roles", "reviewer"]) == 1
    assert auth.main(["--db", str(db), "roles", "asha", "owner"]) == 1
    assert auth.main(["--db", str(db), "disable", "asha"]) == 0
    capsys.readouterr()
    assert auth.main(["--db", str(db), "list"]) == 0
    assert capsys.readouterr().out == "asha\texporter,reviewer\tdisabled\n"
