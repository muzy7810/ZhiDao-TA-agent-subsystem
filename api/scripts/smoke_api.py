"""V0.1 离线冒烟：不依赖 PostgreSQL 与 DeepSeek Key，用 SQLite + TestClient 验证：

  迁移 → 种子 → 登录 → RBAC → 强制改密 → 组归属 → 人设卡 → L1 路由 → SSE 对话（无 Key 降级）

运行：cd api && python scripts/smoke_api.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 指向独立 SQLite，不影响正式库
_tmpdir = tempfile.mkdtemp(prefix="zd_smoke_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdir}/smoke.db"
os.environ.pop("DEEPSEEK_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seeds.seed import seed  # noqa: E402
from app.services.router import l1_route  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(f"  {'✓' if cond else '✗'} {name} {extra}")


Base.metadata.create_all(bind=engine)
seed(sessionmaker(bind=engine)())
client = TestClient(app)

print("\n[1] 认证与 RBAC")
r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "Admin@123456"})
check("管理员登录", r.status_code == 200)
check("首登强制改密标记", r.json()["must_change_password"] is True)
r = client.post("/api/v1/auth/login", json={"username": "stu101", "password": "wrong"})
check("错误密码拒绝", r.status_code == 401)
r = client.post("/api/v1/auth/login", json={"username": "stu101", "password": "Stu@1234"})
check("学生登录", r.status_code == 200)
stu_token = r.json()["access_token"]
H = {"Authorization": f"Bearer {stu_token}"}

r = client.get("/api/v1/teams/my", headers=H)
check("学生看到本组", r.status_code == 200 and r.json()["teams"][0]["team_no"] == "G01", r.json()["teams"][0]["name"])
r = client.get("/api/v1/teams/my")
check("无 token 拒绝", r.status_code == 401)
r = client.post("/api/v1/auth/change-password", headers=H, json={"old_password": "Stu@1234", "new_password": "Stu@9999"})
check("修改密码", r.status_code == 200)
r = client.post("/api/v1/auth/change-password", headers=H, json={"old_password": "Stu@1234", "new_password": "Stu@8888"})
check("旧密码校验", r.status_code == 400)
client.post("/api/v1/auth/change-password", headers=H, json={"old_password": "Stu@9999", "new_password": "Stu@1234"})

print("\n[2] 人设卡与路由")
r = client.get("/api/v1/personas", headers=H)
check("9 张人设卡", len(r.json()) == 9, "/".join(p["role_code"] for p in r.json()))
cases = {
    "docker compose 怎么部署": "deploy",
    "vue 组件之间怎么传值": "frontend",
    "数据库索引什么时候失效": "backend",
    "测试用例怎么设计": "test",
    "模型训练过拟合怎么办": "algorithm",
    "我们下周的排期怎么排": "project_manager",
    "这个功能的需求文档怎么写": "pm",
    "界面配色不协调": "ui",
}
for q, expect in cases.items():
    check(f"L1 路由「{q[:12]}…」→ {expect}", l1_route(q) == expect, f"got {l1_route(q)}")

print("\n[3] SSE 对话（无 Key 降级路径）")
r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "docker compose 怎么部署？", "role_code": None},
)
body = r.text
check("SSE 返回 200", r.status_code == 200)
check("包含 meta 路由事件", "event: meta" in body and '"role_code": "deploy"' in body.replace(" ", " ").replace("\n", ""))
check("无 Key 给出友好错误", "DEEPSEEK_API_KEY" in body)
check("用户消息已落库（done 前有 error 降级）", "event: error" in body)

r = client.get("/api/v1/sessions", headers=H)
check("会话出现在列表", r.status_code == 200 and len(r.json()) >= 1)
sid = r.json()[0]["id"]
r = client.get(f"/api/v1/sessions/{sid}/messages", headers=H)
check("会话历史含用户消息", r.status_code == 200 and any(m["sender"] == "user" for m in r.json()))
r = client.patch(f"/api/v1/sessions/{sid}", headers=H, json={"status": "archived"})
check("归档会话", r.status_code == 200 and r.json()["status"] == "archived")
r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": sid, "message": "继续", "role_code": None},
)
check("归档会话拒绝写入", "已归档" in r.text)

r = client.post("/api/v1/auth/login", json={"username": "stu201", "password": "Stu@1234"})
H2 = {"Authorization": f"Bearer {r.json()['access_token']}"}
r = client.get(f"/api/v1/sessions/{sid}/messages", headers=H2)
check("跨组会话隔离", r.status_code == 404)

print("\n[4] Excel 批量建组")
import io as _io  # noqa: E402

from openpyxl import Workbook as _WB  # noqa: E402

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx(rows: list[list]) -> bytes:
    wb = _WB()
    ws = wb.active
    ws.append(["组号", "组名", "学号", "姓名", "是否组长", "助教工号"])
    for row in rows:
        ws.append(row)
    buf = _io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _login(username, password):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


HT = _login("teacher001", "Teacher@123")
Hta = _login("ta001", "Ta@123456")
Hadm = _login("admin", "Admin@123456")

r = client.get("/api/v1/teams/import-template", headers=HT)
check("教师下载模板", r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxml"))
check("学生下载模板被拒", client.get("/api/v1/teams/import-template", headers=H).status_code == 403)

# 学号混合 str/int，验证数字归一化；G12 由 teacher001 带组（用于 ta 可见性断言）
import_rows = [
    ["G11", "冒烟组A", "990101", "学甲", "是", "ta001"],
    ["G11", "", 990102, "学乙", "", ""],
    ["G12", "冒烟组B", "990103", "学丙", "是", "teacher001"],
    ["G13", "组长缺失", "990104", "学丁", "", "ta001"],
    ["G14", "组长重复", "990105", "学戊", "是", "ta001"],
    ["G14", "", "990106", "学己", "是", ""],
    ["G15", "助教不存在", "990107", "学庚", "是", "ta999"],
]
files = {"file": ("teams.xlsx", _xlsx(import_rows), _XLSX_MIME)}
r = client.post("/api/v1/teams/import", headers=HT, files=files)
check("导入返回 200", r.status_code == 200)
data = r.json()
check("2 组创建 / 3 组失败", data["created"] == 2 and data["failed"] == 3 and data["total"] == 5, str(data))
check("失败组均带行号原因", all(e["row"] and e["reason"] for e in data["errors"] if e["team_no"] in ("G13", "G14", "G15")))

r = client.post("/api/v1/auth/login", json={"username": "990101", "password": "Zd@990101"})
check("新学生 Zd@+后6位 可登录", r.status_code == 200)
check("新学生首登强制改密", r.json().get("must_change_password") is True)
r = client.post("/api/v1/auth/login", json={"username": "990102", "password": "Zd@990102"})
check("数字学号归一化（无 .0）", r.status_code == 200)

r = client.get("/api/v1/teams", headers=HT)
teacher_team_nos = [t["team_no"] for t in r.json()]
check("教师列表见 4 组（含新导入）", len(teacher_team_nos) == 4, str(teacher_team_nos))
r = client.get("/api/v1/teams", headers=Hta)
ta_team_nos = [t["team_no"] for t in r.json()]
check("助教列表只含所带组（G12 除外）", len(ta_team_nos) == 3 and "G12" not in ta_team_nos, str(ta_team_nos))

g11 = next(t for t in client.get("/api/v1/teams", headers=HT).json() if t["team_no"] == "G11")
check("组列表含助教姓名字段", g11.get("ta_name") is not None)
check("导入学生密码未被改动仍可登录", client.post(
    "/api/v1/auth/login", json={"username": "990101", "password": "Zd@990101"}
).status_code == 200)

# 重复导入：全部转为更新；给 990101 预置技能标签验证保留
from app.models import TeamMember  # noqa: E402
from app.models import User as _User  # noqa: E402

_db = sessionmaker(bind=engine)()
_u = _db.query(_User).filter(_User.username == "990101").first()
_tm = _db.query(TeamMember).filter(TeamMember.student_id == _u.id).first()
_tm.skill_tags = ["测试"]
_db.commit()
_db.close()

files_again = {"file": ("teams.xlsx", _xlsx(import_rows[:3]), _XLSX_MIME)}
r = client.post("/api/v1/teams/import", headers=HT, files=files_again)
data = r.json()
check("重复导入 0 创建 2 更新", data["created"] == 0 and data["updated"] == 2, str(data))
g11_after = next(t for t in client.get("/api/v1/teams", headers=HT).json() if t["team_no"] == "G11")
check("重复导入成员不重复", len(g11_after["members"]) == 2)

_db = sessionmaker(bind=engine)()
_u = _db.query(_User).filter(_User.username == "990101").first()
_tm = _db.query(TeamMember).filter(TeamMember.student_id == _u.id).first()
check("重复导入保留技能标签", _tm.skill_tags == ["测试"], str(_tm.skill_tags))
_db.close()

check("学生调导入接口 403", client.post(
    "/api/v1/teams/import", headers=H, files=files_again).status_code == 403)
check("管理员可读组列表", client.get("/api/v1/teams", headers=Hadm).status_code == 200)
check("管理员导入 403（不代行业务）", client.post(
    "/api/v1/teams/import", headers=Hadm, files=files_again).status_code == 403)


print(f"\n结果：{len(PASS)} 通过 / {len(FAIL)} 失败")
if FAIL:
    print("失败项：", FAIL)
    sys.exit(1)
print("冒烟全部通过 ✔")
