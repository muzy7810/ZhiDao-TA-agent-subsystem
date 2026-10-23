"""端职责与跨组权限：真实API、独立数据库，不依赖模型服务。"""
import io
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tempfile.mkdtemp(prefix="zd_roles_")) / "test.db")
os.environ["DEEPSEEK_API_KEY"] = ""
os.environ["LLM_LOCAL"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import Workbook  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import CommonQuestion, Team, User  # noqa: E402
from app.seeds.seed import seed  # noqa: E402

Base.metadata.create_all(engine)
with SessionLocal() as db:
    seed(db)
    db.query(User).update({"must_change_password": False})
    other_ta = User(username="ta002", real_name="另一助教", role="ta", password_hash=hash_password("Other@123"))
    db.add(other_ta)
    db.flush()
    db.add(Team(team_no="G99", name="其他助教组", ta_id=other_ta.id))
    db.flush()
    foreign = db.query(Team).filter_by(team_no="G99").one()
    private = CommonQuestion(team_id=foreign.id, question="他组候选", answer="", status="candidate")
    db.add(private)
    db.commit()
    foreign_id, private_id = foreign.id, private.id
c = TestClient(app)
count = 0


def check(name, value):
    global count
    assert value, name
    count += 1
    print("PASS", name)


def login(name, password):
    r = c.post("/api/v1/auth/login", json={"username": name, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


headers = {"student": login("stu101", "Stu@1234"), "ta": login("ta001", "Ta@123456"),
           "teacher": login("teacher001", "Teacher@123"), "admin": login("admin", "Admin@123456")}
matrix = {
    "/dashboard/teams": {"teacher", "ta"},
    "/dashboard/teams/1": {"teacher", "ta"},
    "/taskbooks?team_id=1": {"student", "teacher", "ta"},
    "/teams": {"teacher", "ta"},
    "/teams/import-template": {"teacher"},
    "/faq/stats": {"teacher", "ta"},
    "/faq/candidates": {"ta"},
    "/personas/manage": {"ta"},
    "/admin/users": {"admin"},
    "/admin/users/import-template": {"admin"},
    "/admin/logs": {"admin"},
    "/admin/stats": {"admin"},
    "/admin/model": {"admin"},
}
for path, allowed in matrix.items():
    for role, h in headers.items():
        code = c.get("/api/v1" + path, headers=h).status_code
        check(f"{role} GET {path}", code == (200 if role in allowed else 403))

for path in [f"/dashboard/teams/{foreign_id}", f"/taskbooks?team_id={foreign_id}"]:
    check("助教跨组只读404 " + path, c.get("/api/v1" + path, headers=headers["ta"]).status_code == 404)
check("助教队列隔离", private_id not in [q["id"] for q in c.get("/api/v1/faq/candidates", headers=headers["ta"]).json()])
check("助教不能确认他组候选", c.post(f"/api/v1/faq/{private_id}/confirm", headers=headers["ta"],
    json={"question": "越权", "answer": "越权", "tags": []}).status_code == 404)
for role in ["teacher", "admin", "student"]:
    check(role + "禁止修改FAQ", c.post("/api/v1/faq", headers=headers[role],
        json={"question": "测试", "answer": "标准答案", "tags": []}).status_code == 403)
    check(role + "禁止编辑人设", c.put("/api/v1/personas/manage/backend", headers=headers[role],
        json={"system_prompt": "无权改写"}).status_code == 403)
for role in ["teacher", "ta", "admin"]:
    check(role + "不能读取学生会话", c.get("/api/v1/sessions", headers=headers[role]).status_code == 403)
    check(role + "不能提交学生源码", c.post("/api/v1/progress/1/archives", headers=headers[role],
        files={"file": ("a.zip", b"bad")}).status_code == 403)


def workbook(rows):
    book = Workbook()
    book.active.append(["账号", "姓名", "角色", "初始密码"])
    for row in rows:
        book.active.append(row)
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def upload(rows, role="admin"):
    return c.post("/api/v1/admin/users/import", headers=headers[role],
        files={"file": ("accounts.xlsx", workbook(rows))})


good = ["newstaff", "新助教", "ta", "Initial@123"]
for role in ["student", "teacher", "ta"]:
    check(role + "不能批量创建账号", upload([good], role).status_code == 403)
with SessionLocal() as db:
    before_teams = db.query(Team).count()
check("无效行整批拒绝", upload([good, ["invalid", "坏行", "owner", "short"]]).status_code == 400)
with SessionLocal() as db:
    check("错误整批不落库", db.query(User).filter_by(username="newstaff").first() is None)
check("管理员独立账号导入", upload([good]).json() == {"created": 1})
with SessionLocal() as db:
    check("导入不变更组", db.query(Team).count() == before_teams)
    check("导入账号首登改密", db.query(User).filter_by(username="newstaff").one().must_change_password)
check("重复账号拒绝", upload([good]).status_code == 400)
check("重复行拒绝", upload([["dup", "甲", "student", "Initial@123"]] * 2).status_code == 400)
check("表格公式拒绝", upload([["formula", "=1+1", "student", "Initial@123"]]).status_code == 400)
audit = c.get("/api/v1/admin/logs?action=account_import", headers=headers["admin"]).json()
check("审计筛选并不暴露密码", audit["total"] == 1 and "Initial@123" not in str(audit))
check("教学详情不含会话或源码存储位置", all(k not in str(c.get("/api/v1/dashboard/teams/1", headers=headers["teacher"]).json()) for k in ["password_hash", "storage_key", "chat_message"]))
print(f"RESULT: {count} passed")
