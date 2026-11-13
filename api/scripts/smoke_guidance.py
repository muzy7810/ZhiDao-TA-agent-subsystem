"""独立临时数据库验证指导闭环；不使用开发数据和真实模型密钥。"""
import asyncio
import io
import os
import sys
import tempfile
import zipfile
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

from app.config import settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import OperationLog, ProgressSnapshot, RiskRecord, SourceArchive, Team, User  # noqa: E402
from app.seeds.seed import seed  # noqa: E402
from app.services import scheduler  # noqa: E402
from app.services.progress.job import analyze_and_snapshot  # noqa: E402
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
sample = ProgressSnapshot(id=99, progress_pct=0, snapshot_at=now, metrics={"assessment_mode": "rule_fallback"})
check("仅结构的低分不能产生低进度高风险", not signals(sample, now=now))
sample = ProgressSnapshot(id=99, progress_pct=40, snapshot_at=now - timedelta(days=3), metrics={"commits_7d": 0})
check("旧Git恰好3天失活", signals(sample, now=now)[0][0] == "no_activity")
sample.snapshot_at += timedelta(seconds=1)
check("不足3天不失活", not signals(sample, now=now))
sample.metrics = {"commits_7d": 20}
check("旧快照测试证据未知不误报", not signals(sample, now=now))
archive = SourceArchive(id=9, uploaded_at=now - timedelta(days=3), features={"source_files": 1, "markers": {"test": False}})
sample.snapshot_at = now
sample.metrics = {"commits_7d": None}
check("每日新快照不掩盖ZIP失活", {s[0] for s in signals(sample, archive, now)} == {"no_activity", "test_missing"})
archive.features["markers"]["test"] = True
check("有测试不报缺失", [s[0] for s in signals(sample, archive, now)] == ["no_activity"])
fresh = SourceArchive(id=10, uploaded_at=now, features={"source_files": 1, "markers": {"test": False}})
check("新 ZIP 只更新活跃度，不替换快照结构证据", not signals(sample, archive, now, activity_archive=fresh))
git_snapshot = ProgressSnapshot(id=2, progress_pct=50, snapshot_at=now, metrics={
    "source": "git", "source_files": 2, "commits_7d": 0, "markers": {"test": False}, "evidence": {},
})
check("Git 快照不借用 ZIP 标记或上传时间", [r[0] for r in signals(git_snapshot, archive, now)] == ["test_missing"])
git_snapshot.metrics["evidence"]["tree_truncated"] = True
check("结构扫描不完整不下缺失测试结论", not signals(git_snapshot, archive, now))

with SessionLocal() as db:
    db.add(ProgressSnapshot(team_id=1, progress_pct=10, snapshot_at=(now - timedelta(days=3)).replace(tzinfo=None),
                            metrics={"commits_7d": 0}))
    db.add(ProgressSnapshot(team_id=foreign_id, progress_pct=10, snapshot_at=now.replace(tzinfo=None), metrics={}))
    db.commit()
check("助教只扫所带组", c.post("/api/v1/risks/scan", headers=headers["ta"]).json()["created"] == 2)
check("重复扫描去重", c.post("/api/v1/risks/scan", headers=headers["ta"]).json() == {"created": 0, "skipped": 2})
check("教师扫描其他组", c.post("/api/v1/risks/scan", headers=headers["teacher"]).json()["created"] == 1)
check("助教列表按组隔离", c.get("/api/v1/risks", headers=headers["ta"]).json()["total"] == 2)
risks = c.get("/api/v1/risks", headers=headers["ta"]).json()["items"]
check("风险列表高优线索先于一般线索", [row["level"] for row in risks] == ["high", "medium"])
ta_teams = {row["id"]: row for row in c.get("/api/v1/dashboard/teams", headers=headers["ta"]).json()}
teacher_teams = {row["id"]: row for row in c.get("/api/v1/dashboard/teams", headers=headers["teacher"]).json()}
check("看板风险计数遵守所带组与教师范围",
      foreign_id not in ta_teams and teacher_teams[foreign_id]["high_risk_count"] == 1 and
      ta_teams[1]["open_risk_count"] == 2 and ta_teams[1]["high_risk_count"] == 1)
check("跨组筛选404", c.get(f"/api/v1/risks?team_id={foreign_id}", headers=headers["ta"]).status_code == 404)
check("无效状态422", c.get("/api/v1/risks?status=bad", headers=headers["ta"]).status_code == 422)
with SessionLocal() as db:
    risk = db.query(RiskRecord).filter_by(team_id=1).first().id
    foreign_risk = db.query(RiskRecord).filter_by(team_id=foreign_id).first().id
check("跨组处置404", c.patch(f"/api/v1/risks/{foreign_risk}", headers=headers["ta"], json={"status": "resolved"}).status_code == 404)
check("风险处置", c.patch(f"/api/v1/risks/{risk}", headers=headers["ta"], json={"status": "resolved"}).status_code == 200)
check("处置幂等", c.patch(f"/api/v1/risks/{risk}", headers=headers["ta"], json={"status": "resolved"}).status_code == 200)
check("禁止覆盖已处置", c.patch(f"/api/v1/risks/{risk}", headers=headers["ta"], json={"status": "ignored"}).status_code == 409)
entry = next(row for row in c.get("/api/v1/dashboard/teams", headers=headers["ta"]).json() if row["id"] == 1)
check("关闭风险不再计入工作台待办", entry["open_risk_count"] == 1 and entry["high_risk_count"] == 0)
with SessionLocal() as db:
    check("处置审计一次", db.query(OperationLog).filter_by(action="risk_handle").count() == 1)
check("相同证据不重开已处置线索", c.post("/api/v1/risks/scan", headers=headers["ta"]).json()["created"] == 0)
with SessionLocal() as db:
    db.add(ProgressSnapshot(team_id=1, progress_pct=8, snapshot_at=now.replace(tzinfo=None), metrics={}))
    db.commit()
check("新的低进度快照可触发线索", c.post("/api/v1/risks/scan", headers=headers["ta"]).json()["created"] == 1)

# 调度真实公共入口、无模型降级及同日幂等。

stream = io.BytesIO()
with zipfile.ZipFile(stream, "w") as z:
    z.writestr("models/train.py", "def train(): return 1\n")
    z.writestr("tests/test_train.py", "def test_train(): assert True\n")
check("上传调度源码", c.post("/api/v1/progress/1/archives", headers=headers["student"],
      files={"file": ("source.zip", stream.getvalue())}).status_code == 201)
first = scheduler.run_daily(now=now)
check("每日评估生成", first["created"] == 1 and first["failed"] == 0)
check("同日不重复", scheduler.run_daily(now=now)["skipped"] == 1)
check("下一天新快照", scheduler.run_daily(now=now + timedelta(days=1))["created"] == 1)
with SessionLocal() as db:
    rows = db.query(ProgressSnapshot).filter_by(team_id=1, trigger="scheduled").filter(ProgressSnapshot.scheduled_day.is_not(None)).all()
    check("无模型定时规则回退", all(s.metrics["assessment_mode"] == "rule_fallback" for s in rows))
    old_metrics = rows[0].metrics
    asyncio.run(analyze_and_snapshot(db, db.get(Team, 1), now=now + timedelta(days=2)))
    check("手动与定时互不覆盖", db.query(ProgressSnapshot).filter_by(team_id=1, trigger="manual").count() == 1)
    check("旧快照不随新评估变化", db.get(ProgressSnapshot, rows[0].id).metrics == old_metrics)
    check("定时审计", db.query(OperationLog).filter_by(action="scheduled_run").count() == 3)
# 第二组有源码时，即使第一组评估失败也必须继续。
check("第二组源码", c.post("/api/v1/progress/2/archives", headers=headers["other"],
      files={"file": ("source.zip", stream.getvalue())}).status_code == 201)
async def fail_one(db, team, **kwargs):
    if team.id == 1:
        raise RuntimeError("synthetic failure")
    return await analyze_and_snapshot(db, team, **kwargs)
result = scheduler.run_daily(now=now + timedelta(days=2), analyze=fail_one)
check("单组失败不影响其他组", result["failed"] == 1 and result["created"] == 1)
check("学生不能查看调度配置", c.get("/api/v1/admin/scheduler", headers=headers["student"]).status_code == 403)
check("管理员可看上次运行", c.get("/api/v1/admin/scheduler", headers=headers["admin"]).json()["last_run"]["result"]["failed"] == 1)
settings.SCHEDULER_ENABLED = True
with TestClient(app) as running:
    state = running.get("/api/v1/admin/scheduler", headers=headers["admin"]).json()
    check("生命周期启动真实调度器", state["running"] and state["hour"] == 2 and bool(state["next_run_at"]))
check("生命周期停止调度器", scheduler.scheduler is None)
settings.SCHEDULER_ENABLED = False

from uuid import uuid4  # noqa: E402

from app.models import Notification, NotificationRead, TeamMember  # noqa: E402

payload={"title":"验收提醒","content":"请核对源码和任务书，测试消息仅在临时库。","request_key":str(uuid4())}
for role in ["student","admin"]:
    check(role+"不能发送教学提醒",c.post("/api/v1/teams/1/notify",headers=headers[role],json=payload).status_code==403)
check("助教不能向其他组发送",c.post(f"/api/v1/teams/{foreign_id}/notify",headers=headers["ta"],json=payload).status_code==404)
check("空收件组不发送",c.post(f"/api/v1/teams/{foreign_id}/notify",headers=headers["teacher"],json=payload).status_code==400)
check("空提醒正文拒绝",c.post("/api/v1/teams/1/notify",headers=headers["teacher"],json={"title":" ","content":" "}).status_code==422)
r=c.post("/api/v1/teams/1/notify",headers=headers["ta"],json=payload)
check("一次发送固定全组收件",r.status_code==201 and r.json()["recipients"]==3)
notification_id=r.json()["id"]
check("同凭据重试不重复",c.post("/api/v1/teams/1/notify",headers=headers["ta"],json=payload).json()["id"]==notification_id)
check("同凭据不同内容冲突",c.post("/api/v1/teams/1/notify",headers=headers["ta"],json={**payload,"content":"changed"}).status_code==409)
check("学生未读数量",c.get("/api/v1/notifications/unread-count",headers=headers["student"]).json()["unread_count"]==1)
check("同组各自收到一条",c.get("/api/v1/notifications",headers=headers["member"]).json()["total"]==1)
check("他组无消息",c.get("/api/v1/notifications",headers=headers["other"]).json()["total"]==0)
check("学生不暴露收件人信息","recipients" not in c.get("/api/v1/notifications",headers=headers["student"]).json()["items"][0])
my_notice = c.get(f"/api/v1/notifications?notification_id={notification_id}", headers=headers["student"]).json()["items"][0]
check("本组提醒显示课题组且不暴露收件信息",
      my_notice["current_team"] and my_notice["team_no"] == "G01" and my_notice["team_name"] and
      "recipients" not in my_notice and "read_count" not in my_notice)
check("提醒记录编号不绕过收件范围",
      c.get(f"/api/v1/notifications?notification_id={notification_id}", headers=headers["other"]).json()["total"] == 0)
check("他组不能标已读",c.patch(f"/api/v1/notifications/{notification_id}/read",headers=headers["other"]).status_code==404)
r=c.patch(f"/api/v1/notifications/{notification_id}/read",headers=headers["student"])
check("本人标已读",r.status_code==200)
check("重复已读不改时间",c.patch(f"/api/v1/notifications/{notification_id}/read",headers=headers["student"]).json()==r.json())
check("本人未读清零",c.get("/api/v1/notifications/unread-count",headers=headers["student"]).json()["unread_count"]==0)
check("不影响同组其他人的未读",c.get("/api/v1/notifications/unread-count",headers=headers["member"]).json()["unread_count"]==1)
check("未读筛选",c.get("/api/v1/notifications?unread_only=true",headers=headers["student"]).json()["total"]==0)
check("教师可看发送记录",c.get("/api/v1/notifications",headers=headers["teacher"]).json()["total"]==1)
delivery = c.get(f"/api/v1/notifications?team_id=1&notification_id={notification_id}",
                 headers=headers["ta"]).json()["items"][0]
check("回执保留固定人数，只提供实时已读汇总",
      delivery["id"] == notification_id and delivery["recipients"] == 3 and delivery["read_count"] == 1 and
      delivery["team_no"] == "G01" and "current_team" not in delivery)
check("管理员不读教学消息",c.get("/api/v1/notifications",headers=headers["admin"]).status_code==403)
with SessionLocal() as db:
    check("消息正文不复制",db.query(Notification).count()==1 and db.query(NotificationRead).count()==3)
    user_id=db.query(User).filter_by(username="stu101").one().id
    db.query(TeamMember).filter_by(student_id=user_id).update({"team_id":2})
    db.commit()
    check("发送审计不含正文", "测试消息" not in str(db.query(OperationLog).filter_by(action="notification_send").one().detail))
check("转组仍保留本人历史收件",c.get("/api/v1/notifications",headers=headers["student"]).json()["total"]==1)
old_notice = c.get("/api/v1/notifications", headers=headers["student"]).json()["items"][0]
check("转组后不返回原组当前资料或导航权限",
      not old_notice["current_team"] and old_notice["team_no"] is None and old_notice["team_name"] is None)
with SessionLocal() as db:
    db.query(Team).filter_by(id=1).update({"ta_id": None})
    db.commit()
check("取消助教指派后原提醒回执亦不可访问",
      c.get(f"/api/v1/notifications?notification_id={notification_id}", headers=headers["ta"]).json()["total"] == 0 and
      c.get(f"/api/v1/notifications?team_id=1&notification_id={notification_id}", headers=headers["ta"]).status_code == 404)

from app.api import admin as admin_api  # noqa: E402

check("健康接口",c.get("/health").status_code==200)
check("模型探测拒绝学生",c.post("/api/v1/admin/model/test",headers=headers["student"]).status_code==403)
check("未配置模型探测明确失败",c.post("/api/v1/admin/model/test",headers=headers["admin"]).status_code==400)
original_probe=admin_api.chat_once
async def probe_ok(*args,**kwargs):
    return '{"ok":true}',{}
admin_api.chat_once=probe_ok
check("模型探测成功契约",c.post("/api/v1/admin/model/test",headers=headers["admin"]).json()["ok"] is True)
admin_api.chat_once=original_probe
print(f"RESULT: {count} passed")
