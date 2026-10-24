"""独立临时数据库验证指导闭环；不使用开发数据和真实模型密钥。"""
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
folder = Path(tempfile.mkdtemp(prefix="zd_guidance_"))
os.environ["DATABASE_URL"] = "sqlite:///" + (folder / "test.db").as_posix()
os.environ["DEEPSEEK_API_KEY"] = ""
os.environ["LLM_LOCAL"] = "false"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["SOURCE_ARCHIVE_DIR"] = str(folder / "archives")

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import OperationLog, ProgressSnapshot, RiskRecord, SourceArchive, Team, User  # noqa: E402
from app.seeds.seed import seed  # noqa: E402
from app.services.risk_engine import signals  # noqa: E402

Base.metadata.create_all(engine)
with SessionLocal() as db:
    seed(db)
    db.query(User).update({"must_change_password": False})
    db.add(Team(team_no="OTHER", name="非所带组"))
    db.commit()
    foreign_id = db.query(Team).filter_by(team_no="OTHER").one().id
c = TestClient(app)
count = 0


def check(name, value):
    global count
    assert value, name
    count += 1
    print("PASS", name)


def login(username, password):
    r = c.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


headers = {"teacher": login("teacher001", "Teacher@123"), "ta": login("ta001", "Ta@123456"),
           "student": login("stu101", "Stu@1234"), "member": login("stu102", "Stu@1234"),
           "other": login("stu201", "Stu@1234"), "admin": login("admin", "Admin@123456")}

check("无快照不报风险", c.post("/api/v1/risks/scan", headers=headers["teacher"]).json() == {"created": 0, "skipped": 0})
for role in ["student", "admin"]:
    check(role + "不能读教学风险", c.get("/api/v1/risks", headers=headers[role]).status_code == 403)
    check(role + "不能扫描风险", c.post("/api/v1/risks/scan", headers=headers[role]).status_code == 403)
now = datetime.now(timezone.utc)
for pct in [19.99, 20]:
    sample = ProgressSnapshot(id=99, progress_pct=pct, snapshot_at=now, metrics={})
    check("进度边界" + str(pct), bool(signals(sample, now=now)) == (pct < 20))
sample = ProgressSnapshot(id=99, progress_pct=40, snapshot_at=now - timedelta(days=3), metrics={"commits_7d": 0})
check("旧Git恰好3天失活", signals(sample, now=now)[0][0] == "no_activity")
sample.snapshot_at += timedelta(seconds=1)
check("不足3天不失活", not signals(sample, now=now))
for commits in [9, 10]:
    sample.metrics = {"commits_7d": commits, "markers": {"test": False}}
    check("Git测试阈值" + str(commits), bool(signals(sample, now=now)) == (commits == 10))
sample.metrics = {"commits_7d": 20}
check("旧快照测试证据未知不误报", not signals(sample, now=now))
archive = SourceArchive(id=9, uploaded_at=now - timedelta(days=3), features={"source_files": 1, "markers": {"test": False}})
sample.snapshot_at = now
sample.metrics = {"commits_7d": None}
check("每日新快照不掩盖ZIP失活", {s[0] for s in signals(sample, archive, now)} == {"no_activity", "test_missing"})
archive.features["markers"]["test"] = True
check("有测试不报缺失", [s[0] for s in signals(sample, archive, now)] == ["no_activity"])
with SessionLocal() as db:
    db.add(ProgressSnapshot(team_id=1, progress_pct=10, snapshot_at=(now - timedelta(days=3)).replace(tzinfo=None),
                            metrics={"commits_7d": 0}))
    db.add(ProgressSnapshot(team_id=foreign_id, progress_pct=10, snapshot_at=now.replace(tzinfo=None), metrics={}))
    db.commit()
check("助教只扫所带组", c.post("/api/v1/risks/scan", headers=headers["ta"]).json()["created"] == 2)
check("重复扫描去重", c.post("/api/v1/risks/scan", headers=headers["ta"]).json() == {"created": 0, "skipped": 2})
check("教师扫描其他组", c.post("/api/v1/risks/scan", headers=headers["teacher"]).json()["created"] == 1)
check("助教列表按组隔离", c.get("/api/v1/risks", headers=headers["ta"]).json()["total"] == 2)
check("跨组筛选404", c.get(f"/api/v1/risks?team_id={foreign_id}", headers=headers["ta"]).status_code == 404)
check("无效状态422", c.get("/api/v1/risks?status=bad", headers=headers["ta"]).status_code == 422)
with SessionLocal() as db:
    risk = db.query(RiskRecord).filter_by(team_id=1).first().id
    foreign_risk = db.query(RiskRecord).filter_by(team_id=foreign_id).first().id
check("跨组处置404", c.patch(f"/api/v1/risks/{foreign_risk}", headers=headers["ta"], json={"status": "resolved"}).status_code == 404)
check("风险处置", c.patch(f"/api/v1/risks/{risk}", headers=headers["ta"], json={"status": "resolved"}).status_code == 200)
check("处置幂等", c.patch(f"/api/v1/risks/{risk}", headers=headers["ta"], json={"status": "resolved"}).status_code == 200)
check("禁止覆盖已处置", c.patch(f"/api/v1/risks/{risk}", headers=headers["ta"], json={"status": "ignored"}).status_code == 409)
with SessionLocal() as db:
    check("处置审计一次", db.query(OperationLog).filter_by(action="risk_handle").count() == 1)
check("持续风险可重新提醒", c.post("/api/v1/risks/scan", headers=headers["ta"]).json()["created"] == 1)
print(f"RESULT: {count} passed")
