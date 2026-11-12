"""V0.1 离线冒烟：不依赖 PostgreSQL 与 DeepSeek Key，用 SQLite + TestClient 验证：

  迁移 → 种子 → 登录 → RBAC → 强制改密 → 组归属 → 人设卡 → L1 路由 → SSE 对话（无 Key 降级）

运行：cd api && python scripts/smoke_api.py
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 指向独立 SQLite，不影响正式库
_tmpdir = tempfile.mkdtemp(prefix="zd_smoke_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdir}/smoke.db"
os.environ.update(APP_ENV="test", DEEPSEEK_API_KEY="", LLM_LOCAL="false", SCHEDULER_ENABLED="false")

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
# Legacy fixtures exercise business permissions separately; the workflow suite verifies
# the full first-login password gate using actual HTTP password changes.
from app.database import SessionLocal  # noqa: E402
from app.models import User as FixtureUser  # noqa: E402

with SessionLocal() as fixture_db:
    fixture_db.query(FixtureUser).update({"must_change_password": False})
    fixture_db.commit()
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
H = {"Authorization": "Bearer " + r.json()["access_token"]}
r = client.post("/api/v1/auth/change-password", headers=H, json={"old_password": "Stu@1234", "new_password": "Stu@8888"})
check("旧密码校验", r.status_code == 400)
r = client.post("/api/v1/auth/change-password", headers=H, json={"old_password": "Stu@9999", "new_password": "Stu@1234"})
H = {"Authorization": "Bearer " + r.json()["access_token"]}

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

print("\n[3] SSE 对话（无模型失败、随后成功）")
import app.services.agent_runtime as runtime  # noqa: E402


async def offline_reply(messages, usage_box=None):
    yield "隔离测试回复"

r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "docker compose 怎么部署？", "role_code": None},
)
body = r.text
check("SSE 返回 200", r.status_code == 200)
check("包含 meta 路由事件", "event: meta" in body and '"role_code": "deploy"' in body.replace(" ", " ").replace("\n", ""))
check("无 Key 错误话术面向用户（无技术细节）", "本轮未保存" in body and "DEEPSEEK_API_KEY" not in body)
check("失败单终态且不创建会话", body.count("event: error") == 1 and "event: done" not in body and
      client.get("/api/v1/sessions", headers=H).json() == [])
real_stream = runtime.stream_chat
runtime.stream_chat = offline_reply
try:
    success = client.post("/api/v1/agent/chat", headers=H, json={"message": "docker compose 怎么部署？"})
    check("成功 SSE 有 done", "event: done" in success.text)
finally:
    runtime.stream_chat = real_stream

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
check("管理员不访问教学组列表", client.get("/api/v1/teams", headers=Hadm).status_code == 403)
check("管理员不执行教学编组导入", client.post(
    "/api/v1/teams/import", headers=Hadm, files=files_again).status_code == 403)


print("\n[5] 任务书与研究规划")
from app.services import plan_generator as _pg  # noqa: E402

H4 = _login("stu102", "Stu@1234")  # G01 组员

r = client.post(
    "/api/v1/taskbooks", headers=H4,
    json={"title": "不该被创建", "content": "组员无权录入"},
)
check("组员录任务书 403", r.status_code == 403)

TB_BODY = {"title": "智能校园问答助手任务书", "content": "# 目标\n构建校园问答系统，覆盖选型/开发/测试/部署全流程。"}
r = client.post("/api/v1/taskbooks", headers=H, json=TB_BODY)
check("组长录任务书 v1", r.status_code == 200 and r.json()["version"] == 1)
r = client.post("/api/v1/taskbooks", headers=H, json=TB_BODY)
tb2_id = r.json()["id"]
check("重录产生 v2", r.status_code == 200 and r.json()["version"] == 2)

r = client.get("/api/v1/taskbooks", headers=H4)
tb_list = r.json()
check("版本列表 2 条且组员可见可回看", tb_list["is_leader"] is False and len(tb_list["items"]) == 2
      and tb_list["items"][0]["version"] == 2 and len(tb_list["items"][1]["content"]) > 0)

# 503：未配置 Key 时 AI 生成给出面向用户的话术（技术细节不外露）
r = client.post("/api/v1/plan/generate", headers=H, json={"task_book_id": tb2_id})
check("无 Key 生成 503 友好话术", r.status_code == 503 and "AI 生成暂未开放" in r.json()["detail"]
      and "DEEPSEEK_API_KEY" not in r.json()["detail"], r.text[:120])

_FAKE_PLAN = {"milestones": [
    {"name": "M1 需求与设计", "suggest_days": 7, "tasks": [
        {"title": "需求梳理", "description": "输出需求清单", "role_tag": "产品", "suggest_days": 2},
        {"title": "数据库设计", "description": "", "role_tag": "后端", "suggest_days": 2},
        {"title": "原型设计", "description": "", "role_tag": "算法", "suggest_days": 3},
    ]},
    {"name": "M2 开发实现", "suggest_days": 14, "tasks": [
        {"title": "后端接口开发", "description": "", "role_tag": "后端", "suggest_days": 7},
        {"title": "前端页面开发", "description": "", "role_tag": "前端", "suggest_days": 7},
    ]},
]}

# patch 底层 chat_once（保留真实 generate_plan 的解析与重试逻辑）
_orig_chat_once = _pg.chat_once
_FAKE_JSON = json.dumps(_FAKE_PLAN, ensure_ascii=False)


async def _fake_chat_ok(messages, temperature=0.0, max_tokens=100):
    return f"```json\n{_FAKE_JSON}\n```", {"prompt_tokens": 10, "completion_tokens": 10}


_pg.chat_once = _fake_chat_ok
r = client.post("/api/v1/plan/generate", headers=H, json={"task_book_id": tb2_id})
check("AI 生成成功 plan v1", r.status_code == 200 and r.json()["version"] == 1, r.text[:150])
check("生成 5 个任务且 role_tag 归一化", len(r.json()["tasks"]) == 5
      and {t["role_tag"] for t in r.json()["tasks"]} == {"pm", "backend", "algorithm", "frontend"},
      str([t["role_tag"] for t in r.json()["tasks"]]))

r = client.post("/api/v1/plan/generate", headers=H, json={"task_book_id": tb2_id})
check("重新生成 plan v2", r.status_code == 200 and r.json()["version"] == 2)
r = client.get("/api/v1/plan", headers=H)
check("版本列表 2 份", len(r.json()["versions"]) == 2)
r = client.get("/api/v1/plan", params={"version": 1}, headers=H)
check("回看 v1 旧版任务保留", r.status_code == 200 and r.json()["current"]["version"] == 1
      and len(r.json()["current"]["tasks"]) == 5)

_chat_calls = {"n": 0}


async def _fake_chat_flaky(messages, temperature=0.0, max_tokens=100):
    _chat_calls["n"] += 1
    if _chat_calls["n"] == 1:
        return "这不是 JSON 输出", None
    return _FAKE_JSON, None


_pg.chat_once = _fake_chat_flaky
r = client.post("/api/v1/plan/generate", headers=H, json={"task_book_id": tb2_id})
check("解析失败自动重试成功", r.status_code == 200 and _chat_calls["n"] == 2,
      f"status={r.status_code} calls={_chat_calls['n']}")


async def _fake_chat_always_bad(messages, temperature=0.0, max_tokens=100):
    return "垃圾输出", None


_pg.chat_once = _fake_chat_always_bad
r = client.post("/api/v1/plan/generate", headers=H, json={"task_book_id": tb2_id})
check("连续失败 502", r.status_code == 502)
_pg.chat_once = _orig_chat_once

r = client.post("/api/v1/plan/generate", headers=H2, json={"task_book_id": tb2_id})
check("跨组用任务书生成 404", r.status_code == 404)
r = client.post("/api/v1/plan/generate", headers=H4, json={"task_book_id": tb2_id})
check("组员生成 403", r.status_code == 403)

r = client.post(
    "/api/v1/plan/tasks", headers=H4,
    json={"milestone": "W4 联调与结题", "title": "补充接口测试", "description": "", "role_tag": "测试"},
)
check("组员新增提交申请", r.status_code == 200 and r.json()["pending"])
request_id = r.json()["request_id"]
r = client.post(f"/api/v1/plan/requests/{request_id}/review", headers=H, json={"decision": "approved"})
check("组长通过新增申请", r.status_code == 200 and r.json()["status"] == "approved")
task_id = client.get("/api/v1/plan", headers=H).json()["current"]["tasks"][-1]["id"]

r = client.patch(f"/api/v1/plan/tasks/{task_id}", headers=H, json={"status": "doing"})
check("状态流转 doing", r.status_code == 200 and r.json()["status"] == "doing")
r = client.patch(f"/api/v1/plan/tasks/{task_id}", headers=H4, json={"status": "done"})
check("状态流转 done", r.status_code == 200 and r.json()["status"] == "done")
r = client.patch(f"/api/v1/plan/tasks/{task_id}", headers=H, json={"status": "canceled"})
check("非法状态 422", r.status_code == 422)

r = client.patch(f"/api/v1/plan/tasks/{task_id}", headers=H2, json={"status": "done"})
check("跨组改任务 404", r.status_code == 404)

r = client.get("/api/v1/plan", headers=H)
n_before = len(r.json()["current"]["tasks"])
r = client.delete(f"/api/v1/plan/tasks/{task_id}", headers=H4)
check("组员删任务", r.status_code == 200)
request_id = r.json()["request_id"]
r = client.get("/api/v1/plan", headers=H)
check("审核前删除不生效", len(r.json()["current"]["tasks"]) == n_before)
client.post(f"/api/v1/plan/requests/{request_id}/review", headers=H, json={"decision": "approved"})
r = client.get("/api/v1/plan", headers=H)
check("删除后任务数 -1", len(r.json()["current"]["tasks"]) == n_before - 1)

# 无组学生 404（999001 从未出现在任何导入数据中）
_nogroup = _db.query(_User).filter(_User.username == "999001").first()
if _nogroup is None:
    _nogroup = _User(username="999001", password_hash="$pbkdf2$x", real_name="无组生", role="student")
    _db.add(_nogroup)
    _db.commit()
from app.core.security import create_access_token as _cat  # noqa: E402

H5 = {"Authorization": f"Bearer {_cat(_nogroup.id, 'student')}"}
r = client.get("/api/v1/plan", headers=H5)
check("无组学生访问规划 404", r.status_code == 404, f"got {r.status_code}: {r.text[:100]}")

print("\n[6] 技能标签")
r = client.patch("/api/v1/teams/my/skills", headers=H, json={"skill_tags": ["后端", "AI 应用"]})
check("组长更新本人技能标签", r.status_code == 200 and r.json()["skill_tags"] == ["后端", "AI 应用"])
r = client.get("/api/v1/teams/my", headers=H)
me_tags = next(m["skill_tags"] for t in r.json()["teams"] for m in t["members"] if m["username"] == "stu101")
check("teams/my 回显新标签", me_tags == ["后端", "AI 应用"])
r = client.patch("/api/v1/teams/my/skills", headers=H, json={"skill_tags": [str(i) for i in range(11)]})
check("超 10 项标签 422", r.status_code == 422)


print("\n[7] FAQ 共性沉淀闭环")
import app.services.llm_gateway as _lg  # noqa: E402

HTA = _login("ta001", "Ta@123456")  # 助教
HTCH = _login("teacher001", "Teacher@123")  # 教师

_orig_chat_once = _lg.chat_once
_llm_calls = {"n": 0}


async def _counting_chat(messages, temperature=0.0, max_tokens=100):
    _llm_calls["n"] += 1
    return "", None


_lg.chat_once = _counting_chat
import app.services.agent_runtime as _rt  # noqa: E402

_orig_stream = _rt.stream_chat
_stream_calls = {"n": 0}


async def _counting_stream(messages, usage_box=None, temperature=None, max_tokens=None):
    _stream_calls["n"] += 1
    yield "隔离测试回复"


_rt.stream_chat = _counting_stream

r = client.post(
    "/api/v1/faq", headers=HTA,
    json={"question": "docker compose 怎么部署项目", "answer": "在项目根目录执行 `docker compose up -d --build`，然后访问映射端口。", "tags": ["部署"]},
)
check("助教手建 FAQ", r.status_code == 200 and r.json()["status"] == "confirmed")

r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "请问项目的 docker compose 应该怎么部署？", "role_code": None},
)
body = r.text
check("FAQ 命中：source=faq 且返回标准答案", '"source": "faq"' in body.replace(" ", " ") or '"source":"faq"' in body.replace(" ", ""))
check("FAQ 答案含标准内容", "docker compose up -d --build" in body)
check("命中不调用 LLM", _llm_calls["n"] == 0 and _stream_calls["n"] == 0, f"chat={_llm_calls['n']} stream={_stream_calls['n']}")

r = client.get("/api/v1/sessions", params={"include_archived": False}, headers=H)
sid7 = r.json()[0]["id"]  # 仅 active 会话：避免与 [3] 归档会话 updated_at 同秒并列导致排序不稳定
r = client.get(f"/api/v1/sessions/{sid7}/messages", headers=H)
faq_msg = next((m for m in r.json() if m["route_source"] == "faq"), None)
check("FAQ 消息落库 role_name=常见问题", faq_msg is not None and faq_msg["role_name"] == "常见问题")

r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "Git 仓库绑定了之后怎么看小组的进度百分比", "role_code": None},
)
check("未命中正常路由", r.status_code == 200)
r = client.post(
    "/api/v1/agent/chat", headers=H2,
    json={"session_id": None, "message": "怎么看小组的进度百分比", "role_code": None},
)
check("组员同类问题沉淀 frequency 累计", r.status_code == 200)
r = client.get("/api/v1/faq/candidates", headers=HTA)
cands = r.json()
_progress_cand = next((c for c in cands if "进度百分比" in c["question"]), None)
check("候选队列含沉淀问题", _progress_cand is not None, str([c["question"][:15] for c in cands]))

r = client.post("/api/v1/agent/chat", headers=H, json={"session_id": None, "message": "谢谢", "role_code": None})
r = client.get("/api/v1/faq/candidates", headers=HTA)
check("噪音短句不沉淀", len(r.json()) == len(cands))

r = client.get("/api/v1/faq/candidates", headers=H)
check("学生查候选队列 403", r.status_code == 403)

cid = _progress_cand["id"] if _progress_cand else None
r = client.post(
    f"/api/v1/faq/{cid}/confirm", headers=HTA,
    json={"question": "如何查看小组进度", "answer": "在「研究规划」页旁的「进度」页绑定 Git 仓库并点刷新，即可查看阶段、进度百分比与近 7 天活跃度。", "tags": ["进度"]},
)
check("助教审核候选入库", r.status_code == 200 and r.json()["status"] == "confirmed")

_lg.chat_once = _orig_chat_once
_rt.stream_chat = _orig_stream

r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "请问如何查看小组进度", "role_code": None},
)
check("入库后同类问题命中", r.status_code == 200 and "faq" in r.text and "活跃度" in r.text)

r = client.patch(f"/api/v1/faq/{cid}", headers=HTA, json={"status": "disabled"})
check("停用 FAQ", r.status_code == 200 and r.json()["status"] == "disabled")
r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "请问如何查看小组进度", "role_code": None},
)
check("停用后不再命中（走正常路由）", '"source": "faq"' not in r.text.replace(" ", " ") and '"source":"faq"' not in r.text.replace(" ", ""))
client.patch(f"/api/v1/faq/{cid}", headers=HTA, json={"status": "confirmed"})

r = client.get("/api/v1/faq", params={"keyword": "部署"}, headers=H)
check("关键词检索", r.status_code == 200 and any("docker compose" in f["question"] for f in r.json()))
r = client.get("/api/v1/faq", params={"tag": "部署"}, headers=H)
check("标签检索", r.status_code == 200 and len(r.json()) >= 1)

r = client.get("/api/v1/faq/stats", headers=HTA)
ta_stats = r.json()
check("助教查 stats 200 含待审与今日入库", r.status_code == 200
      and ta_stats.get("scope") == "ta" and ta_stats.get("candidate_pending", 0) >= 1
      and ta_stats.get("today_confirmed", 0) >= 1, str(ta_stats)[:120])
r = client.get("/api/v1/faq/stats", headers=HTCH)
check("教师查 stats 排行正确", r.status_code == 200 and r.json()["scope"] == "teacher"
      and r.json()["top"][0]["frequency"] >= 1
      and any(t["tag"] == "部署" for t in r.json()["tags"]), r.text[:150])
r = client.get("/api/v1/faq/stats", headers=H)
check("学生查 stats 403", r.status_code == 403)

print("\n[8] 教师/助教看板")
r = client.get("/api/v1/dashboard/teams", headers=H)
check("学生查看板 403", r.status_code == 403)
r = client.get("/api/v1/dashboard/teams", headers=HTCH)
dash = r.json()
check("教师看板含全部组", r.status_code == 200 and len(dash) >= 2, str([d["team_no"] for d in dash]))
check("无快照组 health=none", any(d["health"] == "none" for d in dash))
r = client.get("/api/v1/dashboard/teams", headers=HTA)
check("助教看板返回所带组（结构完整）", r.status_code == 200 and len(r.json()) >= 1
      and all("health" in d and "progress_pct" in d for d in r.json()))

from app.models import ProgressSnapshot  # noqa: E402

_db8 = sessionmaker(bind=engine)()
_snap = ProgressSnapshot(team_id=dash[0]["id"], stage="开发", progress_pct=75, trigger="manual")
_db8.add(_snap)
_db8.commit()
_snap2 = ProgressSnapshot(team_id=dash[1]["id"], stage="规划", progress_pct=10, trigger="manual")
_db8.add(_snap2)
_db8.commit()
_db8.close()
r = client.get("/api/v1/dashboard/teams", headers=HTCH)
healths = {d["team_no"]: d["health"] for d in r.json()}
check("红黄绿判定 75→green 10→red", healths.get("G01") == "green" and healths.get("G02") == "red", str(healths))


print("\n[9] 教师任务书只读查看（权限矩阵）")
g01_id = dash[0]["id"]
g02_id = dash[1]["id"]
r = client.get(f"/api/v1/taskbooks?team_id={g01_id}", headers=HTCH)
tb_teacher = r.json()
check("教师指定组只读查看 200", r.status_code == 200 and tb_teacher["team_no"] == "G01"
      and tb_teacher["is_leader"] is False and len(tb_teacher["items"]) == 2, r.text[:120])
check("教师视图版本倒序且含全文", tb_teacher["items"][0]["version"] == 2
      and len(tb_teacher["items"][0]["content"]) > 0)
r = client.get(f"/api/v1/taskbooks?team_id={g02_id}", headers=HTCH)
check("教师看他组不串数据", r.status_code == 200 and r.json()["team_no"] == "G02"
      and r.json()["items"] == [])
r = client.get("/api/v1/taskbooks", headers=HTCH)
check("教师不带 team_id 400", r.status_code == 400)
r = client.get("/api/v1/taskbooks?team_id=99999", headers=HTCH)
check("教师查不存在组 404", r.status_code == 404)
r = client.get(f"/api/v1/taskbooks?team_id={g01_id}", headers=HTA)
check("助教查看所带组任务书 200", r.status_code == 200)
r = client.get(f"/api/v1/taskbooks?team_id={g02_id}", headers=H)
check("学生带 team_id 仍只返回本组", r.status_code == 200
      and all(tb["version"] >= 1 for tb in r.json()["items"]))
r = client.get("/api/v1/taskbooks", headers=Hadm)
check("管理员不访问教学任务书 403", r.status_code == 403)
r = client.get(f"/api/v1/taskbooks?team_id={g01_id}", headers=Hadm)
check("管理员指定组仍无教学权限", r.status_code == 403)


print("\n[10] 会诊模式（多角色分段 + 调度者汇总）")
_cand_before = len(client.get("/api/v1/faq/candidates", headers=HTA).json())


async def _consult_stream(messages, usage_box=None, temperature=None, max_tokens=None):
    if usage_box is not None:
        usage_box["prompt_tokens"] = 10
        usage_box["completion_tokens"] = 5
    yield "这是该角色的会诊观点。"
    return


_rt.stream_chat = _consult_stream

r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "技术选型和排期应该怎么定？", "role_code": None, "consult_roles": ["deploy", "test"]},
)
body = r.text
check("会诊 SSE 200 且 3 段 segment", r.status_code == 200 and body.count("event: segment") == 3)
check("分段标注角色归属", '"role_code": "deploy"' in body.replace(" ", " ") and '"role_code": "test"' in body.replace(" ", " "))
check("汇总段带 summary 标记", '"summary": true' in body.replace(" ", " ") or '"summary":true' in body.replace(" ", ""))
check("meta.source=consult", '"source": "consult"' in body.replace(" ", " ") or '"source":"consult"' in body.replace(" ", ""))
check("done 汇总各段 tokens", '"tokens_in": 30' in body.replace(" ", " "), body[body.rfind("event: done"):][:120])

done_data = body[body.rfind("event: done"):]
done_line = next(line for line in done_data.splitlines() if line.startswith("data: "))
sid10 = json.loads(done_line[len("data: "):])["session_id"]
r = client.get("/api/v1/sessions", params={"include_archived": False}, headers=H)
consult_s = next(s for s in r.json() if s["id"] == sid10)
check("会诊会话标题带标记", consult_s["title"].startswith("[会诊]"), consult_s["title"])
r = client.get(f"/api/v1/sessions/{sid10}/messages", headers=H)
consult_msgs = [m for m in r.json() if m["route_source"] == "consult"]
check("按角色分行落库可还原分段", len(consult_msgs) == 3
      and [m["agent_role"] for m in consult_msgs] == ["deploy", "test", "dispatcher"],
      str([m["agent_role"] for m in consult_msgs]))
check("会诊问题不沉淀候选", len(client.get("/api/v1/faq/candidates", headers=HTA).json()) == _cand_before)

r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "只有一个角色", "role_code": None, "consult_roles": ["deploy"]},
)
check("单角色会诊 400", r.status_code == 400, r.text[:80])
r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "未知角色", "role_code": None, "consult_roles": ["deploy", "nope"]},
)
check("未知角色会诊 400", r.status_code == 400)
r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "超四个角色", "role_code": None,
          "consult_roles": ["deploy", "test", "frontend", "backend", "algorithm"]},
)
check("超 4 角色会诊被 schema 拒绝 422", r.status_code == 422)
r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "定向与会诊冲突", "role_code": "deploy", "consult_roles": ["deploy", "test"]},
)
check("定向与会诊互斥 400", r.status_code == 400)
# 调度者无需勾选：consult_roles 含 dispatcher 时被剔除，只剩 1 个 → 400
r = client.post(
    "/api/v1/agent/chat", headers=H,
    json={"session_id": None, "message": "调度者不算会诊角色", "role_code": None, "consult_roles": ["dispatcher", "deploy"]},
)
check("dispatcher 剔除后不足 2 个 400", r.status_code == 400)
_rt.stream_chat = _orig_stream


print("\n[11] 人设卡管理（版本历史 + 试问调试）")
import app.api.personas as _pers  # noqa: E402

check("学生查管理列表 403", client.get("/api/v1/personas/manage", headers=H).status_code == 403)
check("学生改人设卡 403", client.put(
    "/api/v1/personas/manage/deploy", headers=H, json={"system_prompt": "x"}).status_code == 403)
check("学生试问 403", client.post(
    "/api/v1/personas/manage/deploy/test", headers=H, json={"question": "hi"}).status_code == 403)

r = client.get("/api/v1/personas/manage", headers=HTA)
rows = r.json()
check("助教管理列表 9 张含 prompt", r.status_code == 200 and len(rows) == 9
      and all(p["system_prompt"] for p in rows))
check("版本历史初始为空", all(p["history"] == [] for p in rows))

r = client.put(
    "/api/v1/personas/manage/deploy", headers=HTA,
    json={"system_prompt": "你是部署工程师（v2 草稿）。", "description": "部署与上线指导"},
)
check("首次保存产生 v2 且补记 v1 快照", r.status_code == 200 and r.json()["version"] == 2
      and [h["version"] for h in r.json()["history"]] == [2, 1]
      and "部署" in r.json()["history"][1]["system_prompt"],
      str([h["version"] for h in r.json().get("history", [])]))
r = client.put("/api/v1/personas/manage/deploy", headers=HTA, json={"system_prompt": "你是部署工程师（v3 草稿）。"})
check("再次保存递增 v3", r.status_code == 200 and r.json()["version"] == 3 and len(r.json()["history"]) == 3)
r = client.put("/api/v1/personas/manage/deploy", headers=HTA, json={"system_prompt": "", "role_name": ""})
check("空 prompt 422", r.status_code == 422)

r = client.get("/api/v1/personas", headers=H)
check("学生公开卡仍不含 prompt", r.status_code == 200 and "system_prompt" not in r.json()[0])

from app.models import ChatMessage as _CM  # noqa: E402

_orig_persona_chat = _pers.chat_once
_captured: dict = {}


async def _fake_test_chat(messages, temperature=0.0, max_tokens=100):
    _captured["system"] = messages[0]["content"]
    _captured["question"] = messages[1]["content"]
    return "【试问回答】灰度发布后再全量。", {"prompt_tokens": 8, "completion_tokens": 4}


_pers.chat_once = _fake_test_chat
_db = sessionmaker(bind=engine)()
_cnt_before = _db.query(_CM).count()
r = client.post(
    "/api/v1/personas/manage/deploy/test", headers=HTA,
    json={"question": "上线流程怎么走？", "system_prompt": "草稿版提示词-XYZ"},
)
check("试问 200 返回回答", r.status_code == 200 and "试问回答" in r.json()["answer"], r.text[:100])
check("试问使用草稿 prompt", _captured["system"] == "草稿版提示词-XYZ")
check("试问不落库", _db.query(_CM).count() == _cnt_before)
r = client.post("/api/v1/personas/manage/deploy/test", headers=HTA, json={"question": "q"})
check("试问缺省用已存 prompt", _captured["system"] == "你是部署工程师（v3 草稿）。")
check("教师不维护人设", client.post(
    "/api/v1/personas/manage/deploy/test", headers=HTCH, json={"question": "q"}).status_code == 403)
_pers.chat_once = _orig_persona_chat

r = client.post("/api/v1/personas/manage/deploy/test", headers=HTA, json={"question": "q"})
check("无 Key 试问 503 友好话术", r.status_code == 503 and "DEEPSEEK_API_KEY" not in r.json()["detail"], r.text[:100])
_db.close()


print("\n[12] 会话关键词检索（标题 + 消息内容，限本组）")
r = client.get("/api/v1/sessions", headers=H)
all_sessions = r.json()
check("无 keyword 返回全量", r.status_code == 200 and len(all_sessions) >= 2, str(len(all_sessions)))
kw_title = all_sessions[0]["title"][:6]
r = client.get("/api/v1/sessions", params={"keyword": kw_title}, headers=H)
check("标题命中且全部包含关键词", r.status_code == 200 and len(r.json()) >= 1
      and all(kw_title in s["title"] for s in r.json()), f"kw={kw_title} n={len(r.json())}")
r = client.get("/api/v1/sessions", params={"keyword": "docker compose"}, headers=H)
check("消息内容命中", r.status_code == 200 and len(r.json()) >= 1)
r = client.get("/api/v1/sessions", params={"keyword": "绝对不存在的关键词xyz"}, headers=H)
check("无命中返回空列表", r.status_code == 200 and r.json() == [])
r = client.get("/api/v1/sessions", params={"keyword": "docker compose"}, headers=H2)
check("跨组关键词不泄漏他组会话", r.status_code == 200
      and all("docker" not in json.dumps(s, ensure_ascii=False) for s in r.json()))


print("\n[13] 管理员用量统计（LLM 按日 / 存储 / 用户）")
check("学生查统计 403", client.get("/api/v1/admin/stats", headers=H).status_code == 403)
check("助教查统计 403", client.get("/api/v1/admin/stats", headers=HTA).status_code == 403)
check("教师查统计 403", client.get("/api/v1/admin/stats", headers=HTCH).status_code == 403)
r = client.get("/api/v1/admin/stats", headers=Hadm)
data = r.json()
check("管理员查统计 200", r.status_code == 200)
check("LLM 累计与按日聚合（含会诊段）", data["llm_total"]["calls"] >= 3 and len(data["llm_daily"]) >= 1
      and all(d["date"].count("-") == 2 for d in data["llm_daily"])
      and all(d["calls"] >= 1 for d in data["llm_daily"]), str(data["llm_total"]))
check("用户数与角色分布", data["users"]["total"] >= 8 and data["users"]["by_role"].get("student", 0) >= 7,
      str(data["users"]))
check("存储概况覆盖 18 张表", len(data["storage"]) == 18
      and {s["table"] for s in data["storage"]} >= {"user", "chat_message", "agent_persona_history"})
storage_map = {s["table"]: s["rows"] for s in data["storage"]}
check("用户表行数与统计口径一致", storage_map["user"] == data["users"]["total"])


print(f"\n结果：{len(PASS)} 通过 / {len(FAIL)} 失败")
if FAIL:
    print("失败项：", FAIL)
    sys.exit(1)
print("冒烟全部通过 ✔")
