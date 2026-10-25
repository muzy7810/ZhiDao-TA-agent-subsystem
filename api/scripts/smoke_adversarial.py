"""攻击者视角的隔离回归；不使用真实账号、密钥或学生数据。"""
import io
import json
import os
import stat
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

folder = Path(tempfile.mkdtemp(prefix="zd_adversarial_"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(DATABASE_URL="sqlite:///" + (folder / "test.db").as_posix(),
                  SOURCE_ARCHIVE_DIR=str(folder / "archives"), DEEPSEEK_API_KEY="", LLM_LOCAL="false",
                  SCHEDULER_ENABLED="false", SECRET_KEY="dev-secret-change-me-in-prod")

import jwt  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from openpyxl import Workbook  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import SourceArchive, User  # noqa: E402
from app.seeds.seed import seed  # noqa: E402
from app.services.progress.evaluation import rule_judgement  # noqa: E402
from app.services.progress.source import FEATURE_VERSION, analyze_zip  # noqa: E402
from app.services.risk_engine import signals  # noqa: E402
from app.services.team_import import REQUIRED_COLUMNS, parse_workbook  # noqa: E402

Base.metadata.create_all(engine)
with SessionLocal() as db:
    seed(db)
    db.query(User).update({"must_change_password": False})
    db.commit()
c = TestClient(app, raise_server_exceptions=False)
count = 0


def check(label, value):
    global count
    assert value, label
    count += 1
    print("PASS", label, flush=True)


def login(name="stu101", password="Stu@1234"):
    response = c.post("/api/v1/auth/login", json={"username": name, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def claims(**extra):
    now = datetime.now(timezone.utc)
    return {"sub": "1", "ver": 0, "iat": now.timestamp(), "exp": (now + timedelta(minutes=5)).timestamp(), **extra}


def signed(payload, key=None):
    return {"Authorization": "Bearer " + jwt.encode(payload, key or settings.SECRET_KEY, algorithm="HS256")}


for key in ("dev-secret-change-me-in-prod", "change-me-to-a-random-string"):
    check("公开示例密钥不能伪造登录", c.get("/api/v1/teams/my", headers=signed(claims(), key)).status_code == 401)
for key in ("sub", "ver", "iat", "exp"):
    payload = claims()
    payload.pop(key)
    check("缺失凭证字段拒绝 " + key, c.get("/api/v1/teams/my", headers=signed(payload)).status_code == 401)
for subject in (None, "", "0", "-1", "1.0", "abc", "9" * 300, "9223372036854775808", {}, [], True, 1):
    check("畸形身份不触发500 " + repr(subject)[:30],
          c.get("/api/v1/teams/my", headers=signed(claims(sub=subject))).status_code == 401)
for version in (None, True, "0", -1, [], {}):
    check("畸形版本拒绝 " + repr(version), c.get("/api/v1/teams/my", headers=signed(claims(ver=version))).status_code == 401)
check("过期凭证拒绝", c.get("/api/v1/teams/my", headers=signed(claims(exp=1))).status_code == 401)

h = login()
other_session = login()
r = c.post("/api/v1/auth/change-password", headers=h, json={"old_password": "Stu@1234", "new_password": "Changed@987"})
check("修改密码发回新凭证", r.status_code == 200 and bool(r.json().get("access_token")))
fresh = {"Authorization": "Bearer " + r.json()["access_token"]}
for headers in (h, other_session):
    check("修改密码撤销所有旧凭证", c.get("/api/v1/teams/my", headers=headers).status_code == 401)
check("新凭证可继续流程", c.get("/api/v1/teams/my", headers=fresh).status_code == 200)
check("错误旧密码不改变凭证", c.post("/api/v1/auth/change-password", headers=fresh,
      json={"old_password": "wrong", "new_password": "BadAttempt@123"}).status_code == 400
      and c.get("/api/v1/teams/my", headers=fresh).status_code == 200)
check("旧密码不能重新登录", c.post("/api/v1/auth/login", json={"username": "stu101", "password": "Stu@1234"}).status_code == 401)
member = login("stu102")
teacher = login("teacher001", "Teacher@123")
admin = login("admin", "Admin@123456")
for method, path, body in [("GET", "/admin/users", None), ("POST", "/risks/scan", {}),
                           ("GET", "/dashboard/teams/2", None), ("POST", "/teams/1/notify", {"title": "x", "content": "x"})]:
    response = c.request(method, "/api/v1" + path, headers=member, json=body)
    check("学生不能调用教学或管理能力 " + path, response.status_code == 403)
for method, path in [("GET", "/progress/2"), ("POST", "/progress/2/refresh")]:
    check("不能读取或刷新别组进度 " + path, c.request(method, "/api/v1" + path, headers=fresh).status_code == 404)
for path in ("/risks", "/notifications", "/taskbooks?team_id=1"):
    check("管理员不读取教学内容 " + path, c.get("/api/v1" + path, headers=admin).status_code == 403)


def zipped(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, content in files:
            z.writestr(name, content)
    return stream.getvalue()


def upload(data):
    return c.post("/api/v1/progress/1/archives", headers=fresh, files={"file": ("source.zip", data)})


for path in ("../escape.py", "/absolute.py", "C:/drive.py", "foo/../../escape.py", "..\\escape.py"):
    check("恶意路径拒绝 " + path, upload(zipped([(path, "x=1")])).status_code == 400)
check("重复路径拒绝", upload(zipped([("same.py", "x=1"), ("same.py", "x=2")])).status_code == 400)
link = zipfile.ZipInfo("link.py")
link.create_system = 3
link.external_attr = (stat.S_IFLNK | 0o777) << 16
check("符号链接拒绝", upload(zipped([(link, "/etc/passwd")])).status_code == 400)
check("压缩炸弹拒绝", upload(zipped([("bomb.py", "a" * (1024 * 1024))])).status_code == 400)
check("损坏ZIP拒绝", upload(b"not a zip").status_code == 400)
check("拒绝失败不会残留文件", not list((folder / "archives").glob("*.zip")))

spoof = zipped([("api/broken.py", "def BROKEN("), ("tests/test_fake.py", "# no test"),
                ("models/model.py", "class Model: pass"), ("Dockerfile", "")])
check("占位材料可保存诊断", upload(spoof).status_code == 201)
r = c.post("/api/v1/progress/1/refresh", headers=fresh)
check("占位材料不得骗取结构分", r.status_code == 200 and r.json()["metrics"]["rule"]["structure_score"] == 0)
check("占位材料不被识别为模型测试实现", not r.json()["metrics"]["markers"]["model"] and not r.json()["metrics"]["markers"]["test"])
check("诊断明确记录坏语法与占位", len(r.json()["metrics"]["diagnostics"]) == 3)
snapshot = r.json()
valid = zipped([("api/main.py", "def handle(x): return x + 1"), ("models/network.py", "import torch\ndef network(): return torch.nn.Linear(2,1)"),
                ("tests/test_network.py", "def test_shape(): assert 1 + 1 == 2"), ("Dockerfile", "FROM python:3.11")])
first = upload(valid).json()
with SessionLocal() as db:
    record = db.get(SourceArchive, first["id"])
    record.uploaded_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=5)
    db.commit()
retry = upload(valid)
check("原样重传复用版本", retry.status_code == 201 and retry.json()["id"] == first["id"] and retry.json()["reused"])
with SessionLocal() as db:
    record = db.get(SourceArchive, first["id"])
    from types import SimpleNamespace
    check("原样重传不能隐藏不活跃风险", any(s[0] == "no_activity" for s in signals(SimpleNamespace(id=1, metrics={}, progress_pct=50), record)))
    check("原样重传不增加记录", db.query(SourceArchive).count() == 2)
check("原样重传不遗留额外ZIP", len(list((folder / "archives").glob("*.zip"))) == 2)
r = c.post("/api/v1/progress/1/refresh", headers=fresh)
check("真实实现结构仍可识别", r.status_code == 200 and all(r.json()["metrics"]["markers"][k] for k in ("api", "model", "test", "deploy")))
history = c.get("/api/v1/progress/1", headers=fresh).json()["history"]
check("更换源码不重写旧快照", next(s for s in history if s["id"] == snapshot["id"]) == snapshot)
malformed_nb = zipped([("invalid.ipynb", json.dumps({"cells": "wrong"})), ("run.py", "answer = 42")])
check("畸形Notebook可反馈而不崩溃", upload(malformed_nb).status_code == 201)
with SessionLocal() as db:
    archive = db.query(SourceArchive).order_by(SourceArchive.id.desc()).first()
    archive_path = folder / 'archives' / archive.storage_key
    archive_id = archive.id
f = analyze_zip(archive_path)
check("坏Notebook不参与源码计分", f["analyzable_source_files"] == 1 and bool(f["diagnostics"]))
check("静态结构分上限不是完成验收", rule_judgement(f)["structure_score"] < 100)
archive_path.write_bytes(b'tampered evidence')
check("留存源码被改动时拒绝假快照", c.post('/api/v1/progress/1/refresh', headers=fresh).status_code == 400)
retry = upload(malformed_nb)
check("原样重传可修复留存文件且不改版本", retry.status_code == 201 and retry.json()['id'] == archive_id)
with SessionLocal() as db:
    archive = db.get(SourceArchive, archive_id)
    archive.features = {**archive.features, 'feature_version': 'old-engine', 'analyzable_source_files': 999}
    db.commit()
check("旧特征可以重新评估", c.post('/api/v1/progress/1/refresh', headers=fresh).status_code == 200)
with SessionLocal() as db:
    archive = db.get(SourceArchive, archive_id)
    check("旧算法分数不沿用且版本可追溯", archive.features['feature_version'] == FEATURE_VERSION and archive.features['analyzable_source_files'] == 1)


def workbook(rows):
    stream = io.BytesIO()
    wb = Workbook()
    for row in rows:
        wb.active.append(row)
    wb.save(stream)
    return stream.getvalue()


row = ["SEC1", "review", "new_student", "student", "是", "ta001"]
normal = workbook([REQUIRED_COLUMNS, row])
groups, errors, _, _ = parse_workbook(normal)
check("普通教学建组解析保持可用", len(groups) == 1 and not errors)
reordered = workbook([list(reversed(REQUIRED_COLUMNS)), list(reversed(row))])
groups, errors, _, _ = parse_workbook(reordered)
check("调换列顺序仍正确归属", len(groups) == 1 and groups[0]["members"][0]["username"] == "new_student")
for label, raw in [("过长单元格", workbook([REQUIRED_COLUMNS, ["x" * 100, *row[1:]]])),
                   ("公式单元格", workbook([REQUIRED_COLUMNS, [*row[:3], "=1+1", *row[4:]]])),
                   ("虚假超宽工作表", workbook([REQUIRED_COLUMNS, row + [""] * 40 + ["x"]])),
                   ("超量成员", workbook([REQUIRED_COLUMNS] + [row] * 1001))]:
    groups, errors, _, _ = parse_workbook(raw)
    check(label + "拒绝而非失控解析", not groups and bool(errors))
response = c.post("/api/v1/teams/import", headers=teacher, files={"file": ("oversized.xlsx", b"a" * (2 * 1024 * 1024 + 1))})
check("教学导入限制体积", response.status_code == 413)
print(f"RESULT: {count} passed")
