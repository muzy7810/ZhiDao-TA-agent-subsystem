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

print(f"\n结果：{len(PASS)} 通过 / {len(FAIL)} 失败")
if FAIL:
    print("失败项：", FAIL)
    sys.exit(1)
print("冒烟全部通过 ✔")
