"""Release security regression, isolated storage and generated credentials only."""
import io
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
folder = Path(tempfile.mkdtemp(prefix="zd_release_"))
sys.path.insert(0, str(root))
base = dict(os.environ, APP_ENV="production", SECRET_KEY=secrets.token_urlsafe(48),
            DATABASE_URL="postgresql+psycopg://test:" + secrets.token_urlsafe(24) + "@localhost/test",
            CORS_ORIGINS="https://school.example.com", LLM_LOCAL="true", DEEPSEEK_API_KEY="",
            PYTHONPATH=str(root))
count = 0


def check(label, result):
    global count
    assert result, label
    count += 1
    print("PASS", label, flush=True)


for changes in [
    {"SECRET_KEY": ""}, {"SECRET_KEY": "x" * 48}, {"SECRET_KEY": "change-me-to-a-random-string"},
    {"DATABASE_URL": "sqlite:///tmp.db"},
    {"DATABASE_URL": "postgresql+psycopg://test:change-me-strong-password@localhost/test"},
    {"CORS_ORIGINS": "*"}, {"CORS_ORIGINS": "http://school.example.com"},
    {"LLM_LOCAL": "false", "DEEPSEEK_API_KEY": "sk-xxxxxxxxxxxxxxxx"},
    {"DEMO_LOGIN_ENABLED": "true"},
    {"APP_ENV": "prod"},
    {},
]:
    process = subprocess.run([sys.executable, "-c", "import app.config"], env={**base, **changes},
                             capture_output=True)
    check("production config " + str(list(changes)), (process.returncode == 0) == (not changes))

os.environ.update(APP_ENV="test", DATABASE_URL="sqlite:///" + (folder / "test.db").as_posix(),
                  SECRET_KEY=secrets.token_urlsafe(48), SCHEDULER_ENABLED="false", DEEPSEEK_API_KEY="")
from fastapi import HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import Workbook  # noqa: E402

from app.config import settings  # noqa: E402
from app.core.rate_limit import LoginLimiter, login_limiter  # noqa: E402
from app.core.security import create_access_token, hash_password, verify_password  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AgentPersona, Team, User  # noqa: E402
from app.seeds.seed import seed  # noqa: E402
from app.services.team_import import REQUIRED_COLUMNS  # noqa: E402

Base.metadata.create_all(engine)
settings.APP_ENV = "production"
os.environ.update(BOOTSTRAP_ADMIN_USERNAME="release-admin", BOOTSTRAP_ADMIN_PASSWORD="")
with SessionLocal() as db:
    try:
        seed(db)
        raise AssertionError("missing bootstrap accepted")
    except RuntimeError:
        check("missing bootstrap leaves database empty", db.query(User).count() == 0)
    password = secrets.token_urlsafe(24)
    os.environ["BOOTSTRAP_ADMIN_PASSWORD"] = password
    seed(db)
    check("production seeds only one admin", db.query(User).count() == 1)
    check("no demo teams", db.query(Team).count() == 0)
    check("all personas available", db.query(AgentPersona).count() == 9)
    admin = db.query(User).one()
    check("admin must change password", admin.must_change_password)
    seed(db)
    check("idempotent production seed", db.query(User).count() == 1)
    os.environ["BOOTSTRAP_ADMIN_PASSWORD"] = secrets.token_urlsafe(24)
    seed(db)
    check("restart never resets password", verify_password(password, admin.password_hash))
    admin.password_hash = hash_password("Stu@1234")
    db.commit()
    try:
        seed(db)
        raise AssertionError("public password accepted")
    except RuntimeError:
        check("renamed account with demo password rejected", True)
    admin.password_hash = hash_password(password)
    db.commit()

client = TestClient(app)
for _ in range(10):
    response = client.post("/api/v1/auth/login", json={"username": "missing", "password": "invalid"})
    check("generic login failure", response.status_code == 401)
response = client.post("/api/v1/auth/login", json={"username": "missing", "password": "invalid"},
                       headers={"X-Forwarded-For": "8.8.8.8"})
check("login throttle not bypassed by forwarded header", response.status_code == 429)
check("retry guidance", int(response.headers["retry-after"]) > 0)
response = client.post("/api/v1/auth/login", json={"username": "release-admin", "password": password})
check("other account still works", response.status_code == 200)
headers = {"Authorization": "Bearer " + response.json()["access_token"]}
check("initial password blocks privileged APIs", client.get("/api/v1/admin/users", headers=headers).status_code == 403)
response = client.post("/api/v1/auth/change-password", headers=headers,
                       json={"old_password": password, "new_password": "Admin@123456"})
check("production password cannot be changed back to public default", response.status_code == 422)
response = client.post("/api/v1/auth/change-password", headers=headers,
                       json={"old_password": password, "new_password": secrets.token_urlsafe(24)})
check("strong password change succeeds", response.status_code == 200)
check("old token revoked after change", client.get("/api/v1/admin/users", headers=headers).status_code == 401)
headers = {"Authorization": "Bearer " + response.json()["access_token"]}
check("new token unlocks admin APIs", client.get("/api/v1/admin/users", headers=headers).status_code == 200)
check("admin cannot provision weak password", client.post("/api/v1/admin/users", headers=headers, json={
    "username": "new-user", "real_name": "Test", "role": "student", "password": "Stu@1234"}).status_code == 422)
check("public demo account absent", client.post("/api/v1/auth/login", json={
    "username": "admin", "password": "Admin@123456"}).status_code == 401)
clock = [0.0]
limiter = LoginLimiter(clock=lambda: clock[0])
for _ in range(10):
    limiter.check("ip", "user")
clock[0] = 61.0
limiter.check("ip", "user")
check("limiter expires automatically", limiter.buckets["user:user"][1] == 1)
limiter.buckets = {str(i): (1000, 1) for i in range(10000)}
try:
    limiter.check("new", "new")
    raise AssertionError("unbounded state accepted")
except HTTPException as exc:
    check("bounded limiter fails closed", exc.status_code == 429 and len(limiter.buckets) == 10000)
login_limiter.buckets.clear()
with SessionLocal() as db:
    teacher = User(username="release-teacher", real_name="Teacher", role="teacher",
                   password_hash=hash_password(secrets.token_urlsafe(24)), must_change_password=False)
    db.add(teacher)
    db.commit()
    teacher_headers = {"Authorization": "Bearer " + create_access_token(teacher.id, teacher.role, teacher.auth_version)}
book = Workbook()
book.active.append(REQUIRED_COLUMNS)
book.active.append(["PROD1", "Production", "new-student", "Student", "是", "release-teacher"])
buffer = io.BytesIO()
book.save(buffer)
response = client.post("/api/v1/teams/import", headers=teacher_headers,
                       files={"file": ("teams.xlsx", buffer.getvalue())})
check("production team import refuses predictable-password auto-creation",
      response.status_code == 200 and response.json()["failed"] == 1)
with SessionLocal() as db:
    check("failed import leaves no student or team", db.query(Team).count() == 0
          and db.query(User).filter_by(username="new-student").first() is None)
response = client.post("/api/v1/admin/users", headers=headers, json={
    "username": "new-student", "real_name": "Student", "role": "student", "password": secrets.token_urlsafe(24)})
check("admin provisions secure student", response.status_code == 200)
response = client.post("/api/v1/teams/import", headers=teacher_headers,
                       files={"file": ("teams.xlsx", buffer.getvalue())})
check("teacher imports pre-provisioned students", response.status_code == 200 and response.json()["created"] == 1)
with SessionLocal() as db:
    student = db.query(User).filter_by(username="new-student").one()
    student.password_hash = hash_password("Zd@" + student.username[-6:])
    db.commit()
    try:
        seed(db)
        raise AssertionError("legacy predictable import password accepted")
    except RuntimeError:
        check("legacy predictable import credentials block production startup", True)
print(f"release security: {count} checks passed")
