"""Isolated login-entry contract and five-role demo journey."""
import os
import secrets
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
folder = Path(tempfile.mkdtemp(prefix="zd_login_entry_"))
os.environ.update(
    APP_ENV="test",
    DATABASE_URL="sqlite:///" + (folder / "test.db").as_posix(),
    SOURCE_ARCHIVE_DIR=str(folder / "archives"),
    SCHEDULER_ENABLED="false",
    SECRET_KEY=secrets.token_urlsafe(48),
    DEMO_LOGIN_ENABLED="true",
    ACCOUNT_REQUEST_URL="https://courses.example.edu/zhidao/apply",
    LLM_LOCAL="false",
    DEEPSEEK_API_KEY="",
)
sys.path.insert(0, str(root))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.seeds.seed import seed  # noqa: E402

count = 0


def check(label, result, detail=""):
    global count
    assert result, f"{label}: {detail}"
    count += 1
    print("PASS", label, flush=True)


Base.metadata.create_all(engine)
with SessionLocal() as db:
    seed(db)
    db.query(User).update({User.must_change_password: False})
    db.commit()

client = TestClient(app)
entry = client.get("/api/v1/auth/entry-options")
check("entry options available", entry.status_code == 200)
entry_body = entry.json()
check("admin-managed registration explained", entry_body["account_access"]["mode"] == "admin_managed")
check("configured account request path returned",
      entry_body["account_access"]["request_url"] == "https://courses.example.edu/zhidao/apply")
check("isolated demo enabled", entry_body["demo_login_enabled"] is True)
roles = {row["key"]: row for row in entry_body["demo_roles"]}
check("five demo roles returned", set(roles) == {
    "admin", "teacher", "ta", "student_leader", "student_member"})
check("no password reaches browser contract", "password" not in entry.text.lower())

landing_checks = {
    "admin": ("admin", "/api/v1/admin/users"),
    "teacher": ("teacher", "/api/v1/dashboard/teams"),
    "ta": ("ta", "/api/v1/dashboard/teams"),
    "student_leader": ("student", "/api/v1/teams/my"),
    "student_member": ("student", "/api/v1/teams/my"),
}
for role_key, (expected_role, endpoint) in landing_checks.items():
    response = client.post("/api/v1/auth/demo-login", json={"role_key": role_key})
    check(role_key + " demo login", response.status_code == 200)
    body = response.json()
    check(role_key + " resolves expected role", body["user"]["role"] == expected_role)
    headers = {"Authorization": "Bearer " + body["access_token"]}
    workspace = client.get(endpoint, headers=headers)
    check(role_key + " reaches role workspace", workspace.status_code == 200,
          f"{workspace.status_code} {workspace.text}")
    check(role_key + " does not force password change", body["must_change_password"] is False)

check("unknown role rejected",
      client.post("/api/v1/auth/demo-login", json={"role_key": "root"}).status_code == 422)
remote = TestClient(app, client=("203.0.113.10", 50000))
check("demo login refuses non-loopback source",
      remote.post("/api/v1/auth/demo-login", json={"role_key": "teacher"}).status_code == 403)

settings.DEMO_LOGIN_ENABLED = False
disabled = client.get("/api/v1/auth/entry-options").json()
check("disabled mode hides demo roles", disabled["demo_login_enabled"] is False and not disabled["demo_roles"])
check("disabled mode closes demo login",
      client.post("/api/v1/auth/demo-login", json={"role_key": "teacher"}).status_code == 404)

print(f"login entry: {count} checks passed")
