"""Acceptance workflows: isolated DB, migration round trips, RBAC and negative paths."""

import asyncio
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
tmp = Path(tempfile.mkdtemp(prefix="zd_workflows_"))
os.environ["DATABASE_URL"] = "sqlite:///" + (tmp / "audit.db").as_posix()
os.environ["DEEPSEEK_API_KEY"] = ""

from docx import Document  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pypdf import PdfWriter  # noqa: E402
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject  # noqa: E402

from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import TaskRequest, User  # noqa: E402
from app.seeds.seed import seed  # noqa: E402
from app.services.dispatch import assess  # noqa: E402
from app.services.llm_gateway import LLMError  # noqa: E402

passed = 0


def check(name, condition):
    global passed
    assert condition, name
    passed += 1
    print("PASS", name)


def migrate(*args):
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "alembic", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    check("migration " + " ".join(args), result.returncode == 0)


migrate("upgrade", "head")
migrate("downgrade", "0004")
migrate("upgrade", "head")
# Simulate an existing 0004 database and verify new-table creation (0001 creates latest models on fresh DB).
with engine.begin() as conn:
    TaskRequest.__table__.drop(conn)
with engine.begin() as conn:
    from sqlalchemy import text

    conn.execute(text("UPDATE alembic_version SET version_num='0004'"))
migrate("upgrade", "head")
with SessionLocal() as db:
    seed(db)
c = TestClient(app)


def login(name, password):
    r = c.post("/api/v1/auth/login", json={"username": name, "password": password})
    check("login " + name, r.status_code == 200)
    h = {"Authorization": "Bearer " + r.json()["access_token"]}
    if r.json()["must_change_password"]:
        check(
            "first-login business gate " + name,
            c.get("/api/v1/personas", headers=h).status_code == 403,
        )
        changed = c.post(
                "/api/v1/auth/change-password",
                headers=h,
                json={"old_password": password, "new_password": password + "_changed"},
            )
        check("initial password change " + name, changed.status_code == 200)
        h = {"Authorization": "Bearer " + changed.json()["access_token"]}
        changed = c.post(
            "/api/v1/auth/change-password",
            headers=h,
            json={"old_password": password + "_changed", "new_password": password},
        )
        h = {"Authorization": "Bearer " + changed.json()["access_token"]}
        check(
            "password gate released " + name,
            c.get("/api/v1/personas", headers=h).status_code == 200,
        )
    return h


A = login("admin", "Admin@123456")
L = login("stu101", "Stu@1234")
M = login("stu102", "Stu@1234")
T = login("ta001", "Ta@123456")
OTHER = login("stu201", "Stu@1234")


def post(path, body, h=L):
    return c.post("/api/v1" + path, json=body, headers=h)


def get(path, h=L):
    return c.get("/api/v1" + path, headers=h)


def tasks():
    return get("/plan").json()["current"]["tasks"]


def request_id(resp):
    check("pending response", resp.status_code == 200 and resp.json().get("pending") is True)
    return resp.json()["request_id"]


check("student admin rejected", get("/admin/users", M).status_code == 403)
u = post(
    "/admin/users",
    {
        "username": "audituser",
        "real_name": "审计用户",
        "role": "student",
        "password": "Initial@123",
    },
    A,
)
check("admin creates account", u.status_code == 200 and u.json()["must_change_password"])
uid = u.json()["id"]
check(
    "duplicate account conflict",
    post(
        "/admin/users",
        {
            "username": "audituser",
            "real_name": "重复",
            "role": "student",
            "password": "Initial@123",
        },
        A,
    ).status_code
    == 409,
)
U = login("audituser", "Initial@123")
check(
    "self disable rejected",
    c.patch("/api/v1/admin/users/1", headers=A, json={"status": "disabled"}).status_code == 400,
)
check(
    "reset account",
    post(f"/admin/users/{uid}/reset-password", {"password": "Reset@123"}, A).status_code == 200,
)
check("reset revokes old token", get("/personas", U).status_code == 401)
check(
    "old password rejected",
    post("/auth/login", {"username": "audituser", "password": "Initial@123"}, A).status_code == 401,
)
U = login("audituser", "Reset@123")
check(
    "disable account",
    c.patch(f"/api/v1/admin/users/{uid}", headers=A, json={"status": "disabled"}).status_code
    == 200,
)
check("disabled token rejected", get("/personas", U).status_code == 403)
check(
    "enable account",
    c.patch(f"/api/v1/admin/users/{uid}", headers=A, json={"status": "active"}).status_code == 200,
)
check("re-enable does not revive token", get("/personas", U).status_code == 401)
with SessionLocal() as db:
    leader_id = db.query(User).filter_by(username="stu101").one().id
check(
    "linked role change rejected",
    c.patch(f"/api/v1/admin/users/{leader_id}", headers=A, json={"role": "teacher"}).status_code
    == 400,
)
logs = get("/admin/logs", A).json()
check("audit logs omit passwords", "Reset@123" not in str(logs) and "Initial@123" not in str(logs))
task = {"milestone": "M1", "title": "测试任务", "description": "保留说明", "role_tag": "backend"}
rid = request_id(post("/plan/tasks", task, M))
check("pending doesn't create plan", get("/plan").json()["current"] is None)
check("duplicate proposal idempotent", post("/plan/tasks", task, M).json()["request_id"] == rid)
check(
    "member review rejected",
    post(f"/plan/requests/{rid}/review", {"decision": "approved"}, M).status_code == 403,
)
check(
    "cross group review rejected",
    post(f"/plan/requests/{rid}/review", {"decision": "approved"}, OTHER).status_code == 404,
)
check(
    "teacher cannot review",
    post(f"/plan/requests/{rid}/review", {"decision": "approved"}, T).status_code == 403,
)
check(
    "leader approves",
    post(f"/plan/requests/{rid}/review", {"decision": "approved"}).status_code == 200,
)
tid = tasks()[0]["id"]
post(f"/plan/requests/{rid}/review", {"decision": "approved"})
check("duplicate approve no duplicate task", len(tasks()) == 1)
post("/plan/tasks", {**task, "title": "第二个任务"})
second = tasks()[-1]["id"]
payload = {"task_ids": [tid, second], "action": "edit", "patch": {"status": "doing"}}
check("bulk edit", post("/plan/tasks/bulk", payload, M).status_code == 200)
check(
    "bulk preserves unspecified fields",
    all(t["status"] == "doing" and t["description"] == "保留说明" for t in tasks()),
)
before = tasks()
check(
    "bulk missing target atomic",
    post("/plan/tasks/bulk", {**payload, "task_ids": [tid, 99999]}).status_code == 404
    and tasks() == before,
)
check(
    "bulk empty fields rejected",
    post("/plan/tasks/bulk", {**payload, "patch": {}}).status_code == 400,
)
check(
    "bulk cannot blank milestone",
    post("/plan/tasks/bulk", {**payload, "patch": {"milestone": "  "}}).status_code == 422,
)
post("/plan/tasks/bulk", {**payload, "patch": {"due_date": "2026-12-01"}})
post("/plan/tasks/bulk", {**payload, "patch": {"due_date": None, "role_tag": None}})
check(
    "bulk explicitly clears nullable fields",
    all(t["due_date"] is None and t["role_tag"] is None for t in tasks()),
)
foreign = post("/plan/tasks", task, OTHER).json()["id"]
before = tasks()
check(
    "bulk cross-team rejects whole operation",
    post("/plan/tasks/bulk", {**payload, "task_ids": [tid, foreign]}).status_code == 404
    and tasks() == before,
)
stale_bulk = request_id(
    post("/plan/tasks/bulk", {"task_ids": [tid, second], "action": "delete"}, M)
)
c.patch(f"/api/v1/plan/tasks/{second}", headers=L, json={"status": "done"})
check(
    "bulk stale approval leaves all tasks",
    post(f"/plan/requests/{stale_bulk}/review", {"decision": "approved"}).status_code == 409
    and len(tasks()) == 2,
)
post(f"/plan/requests/{stale_bulk}/review", {"decision": "rejected", "reason": "请重新申请"})
rid = request_id(post("/plan/tasks/bulk", {"task_ids": [tid, second], "action": "delete"}, M))
check("pending delete retains tasks", len(tasks()) == 2)
check(
    "reject proposal",
    post(f"/plan/requests/{rid}/review", {"decision": "rejected", "reason": "仍需保留"}).json()[
        "status"
    ]
    == "rejected",
)
check("rejection preserves tasks", len(tasks()) == 2)
rid = request_id(c.delete(f"/api/v1/plan/tasks/{tid}", headers=M))
c.patch(f"/api/v1/plan/tasks/{tid}", headers=L, json={"title": "已经修改"})
check(
    "stale approval rejected",
    post(f"/plan/requests/{rid}/review", {"decision": "approved"}).status_code == 409,
)
check(
    "stale stays pending",
    next(r for r in get("/plan/requests").json() if r["id"] == rid)["status"] == "pending",
)
post(f"/plan/requests/{rid}/review", {"decision": "rejected", "reason": "请重提"})
rid = request_id(c.delete(f"/api/v1/plan/tasks/{tid}", headers=M))
check(
    "approve delete",
    post(f"/plan/requests/{rid}/review", {"decision": "approved"}).status_code == 200
    and len(tasks()) == 1,
)
check(
    "member sees own requests only",
    all(
        r["applicant_id"] == get("/plan/requests", M).json()[0]["applicant_id"]
        for r in get("/plan/requests", M).json()
    ),
)


def upload(filename, data, h=L):
    return c.post("/api/v1/taskbooks/import", headers=h, files={"file": (filename, data)})


check(
    "MD preview",
    upload("任务书.md", "# 需求\n正文".encode()).json()["content"].startswith("# 需求"),
)
check("preview creates no version", get("/taskbooks").json()["items"] == [])
text_pdf = PdfWriter()
page = text_pdf.add_blank_page(width=200, height=100)
font = DictionaryObject(
    {
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    }
)
page[NameObject("/Resources")] = DictionaryObject(
    {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
)
stream = DecodedStreamObject()
stream.set_data(b"BT /F1 12 Tf 10 50 Td (Acceptance requirements) Tj ET")
page[NameObject("/Contents")] = stream
buf = io.BytesIO()
text_pdf.write(buf)
check(
    "text PDF imported",
    "Acceptance requirements" in upload("text.pdf", buf.getvalue()).json()["content"],
)
doc = Document()
doc.add_paragraph("任务书正文")
doc.add_table(rows=1, cols=1).cell(0, 0).text = "验收标准"
buf = io.BytesIO()
doc.save(buf)
check(
    "DOCX paragraphs and tables",
    "验收标准" in upload("book.docx", buf.getvalue()).json()["content"],
)
pdf = PdfWriter()
pdf.add_blank_page(width=100, height=100)
buf = io.BytesIO()
pdf.write(buf)
check("scanned/empty PDF explicit error", upload("scan.pdf", buf.getvalue()).status_code == 400)
pdf.encrypt("private")
buf = io.BytesIO()
pdf.write(buf)
check("encrypted PDF rejected", upload("secure.pdf", buf.getvalue()).status_code == 400)
check("old doc rejected", upload("old.doc", b"data").status_code == 400)
check("damaged PDF rejected", upload("bad.pdf", b"bad").status_code == 400)
check(
    "overlength rejected no truncation",
    upload("long.md", ("字" * 20001).encode()).status_code == 400,
)
check("oversize rejected", upload("huge.md", b"a" * (10 * 1024 * 1024 + 1)).status_code == 400)
check("member upload rejected", upload("x.md", b"text", M).status_code == 403)
check(
    "blank taskbook rejected", post("/taskbooks", {"title": " ", "content": " "}).status_code == 422
)
tb = post("/taskbooks", {"title": "导入确认", "content": "# 正文"}).json()
check("confirmed text persisted", get("/taskbooks").json()["items"][0]["id"] == tb["id"])
enabled = {"backend", "frontend", "test", "ui", "deploy", "pm", "project_manager", "algorithm"}
d = asyncio.run(assess("数据库事务隔离", ["ui"], enabled, "ui"))
check("forced mismatch recognised", d["mismatch"] and "backend" in d["roles"])
d = asyncio.run(assess("数据库事务和前端Vue组件怎么设计", [], enabled))
check("cross domain auto multiple", {"backend", "frontend"} <= set(d["roles"]))


async def invalid(*args, **kwargs):
    return '{"roles":["unknown"]}', {}


with patch("app.services.dispatch.chat_once", invalid):
    d = asyncio.run(assess("继续说", [], enabled, "test"))
    check("invalid classifier falls back to last enabled role", d["roles"] == ["test"])


async def failed(*args, **kwargs):
    raise LLMError("offline")


with patch("app.services.dispatch.chat_once", failed):
    d = asyncio.run(assess("继续", [], {"backend"}, "ui"))
    check("disabled history role excluded", d["roles"] == ["backend"])
check(
    "dispatch endpoint mismatch",
    post("/agent/dispatch", {"message": "数据库事务", "role_code": "ui"}).json()["mismatch"],
)
check(
    "dispatch validates disabled role",
    post("/agent/dispatch", {"message": "数据库", "role_code": "unknown"}).status_code == 400,
)


async def answer(messages, usage_box=None):
    if usage_box is not None:
        usage_box.update(prompt_tokens=10, completion_tokens=5)
    yield "可执行的建议"


with patch("app.services.agent_runtime.stream_chat", answer):
    r = post("/agent/chat", {"message": "数据库事务和前端Vue组件怎么设计"})
events = [
    (part.splitlines()[0][7:], json.loads(part.split("data: ", 1)[1]))
    for part in r.text.strip().split("\n\n")
]
segments = [data for kind, data in events if kind == "segment"]
check(
    "auto chat invokes multiple roles and summary", len(segments) >= 3 and segments[-1]["summary"]
)
sid = next(data["session_id"] for kind, data in events if kind == "meta")
history = get(f"/sessions/{sid}/messages").json()
check(
    "auto multi history preserves all segments",
    len(history) == len(segments) + 1 and history[-1]["agent_role"] == "dispatcher",
)
with patch("app.services.agent_runtime.stream_chat", answer):
    r = post("/agent/chat", {"message": "数据库事务隔离"})
check(
    "auto single route labelled accurately",
    '"source": "auto"' in r.text and "event: done" in r.text,
)
check(
    "manual mismatch keeps explicit choice",
    '"role_code": "ui"'
    in post("/agent/chat", {"message": "数据库事务隔离", "role_code": "ui"}).text,
)
print(f"RESULT: {passed} passed")
