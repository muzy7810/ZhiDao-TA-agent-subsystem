"""离线进度验收：迁移、项目书、ZIP、权限、工期、模型融合、降级及历史证据。"""
import asyncio
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
scratch = Path(tempfile.mkdtemp(prefix="zd_progress_v2_"))
os.environ["DATABASE_URL"] = "sqlite:///" + str(scratch / "test.db")
os.environ["SOURCE_ARCHIVE_DIR"] = str(scratch / "archives")
os.environ["DEEPSEEK_API_KEY"] = ""
os.environ["LLM_LOCAL"] = "false"

from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import inspect  # noqa: E402

import app.api.progress as progress_module  # noqa: E402
import app.services.llm_gateway as gateway  # noqa: E402
import app.services.progress.analyzer as analyzer  # noqa: E402
from alembic import command  # noqa: E402
from app.config import settings  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seeds.seed import seed  # noqa: E402
from app.services.progress.evaluation import schedule_status  # noqa: E402
from app.services.taskbook_files import extract_taskbook  # noqa: E402

checks = 0


def check(label, value):
    global checks
    assert value, label
    checks += 1
    print("PASS", label)


config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
command.upgrade(config, "head")
check("迁移0003创建源码版本表", "source_archive" in inspect(engine).get_table_names())
command.downgrade(config, "0004")
check("迁移可降级", "source_archive" not in inspect(engine).get_table_names())
command.upgrade(config, "head")
with SessionLocal() as db:
    seed(db)
client = TestClient(app)


def login(name, password="Stu@1234"):
    response = client.post("/api/v1/auth/login", json={"username": name, "password": password})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


h, member, other = login("stu101"), login("stu102"), login("stu201")
check("未登录401", client.get("/api/v1/progress/1").status_code == 401)
check("跨组404", client.get("/api/v1/progress/1", headers=other).status_code == 404)
check("跨组上传404", client.post("/api/v1/progress/1/archives", headers=other, files={"file": ("a.zip", b"bad")}).status_code == 404)
check("无源码刷新400", client.post("/api/v1/progress/1/refresh", headers=h).status_code == 400)
check("组员不可改工期", client.put("/api/v1/progress/1/schedule", headers=member, json={"start_date": "2026-10-01", "total_days": 30}).status_code == 403)
check("拒绝小数工期", client.put("/api/v1/progress/1/schedule", headers=h, json={"start_date": "2026-10-01", "total_days": 1.5}).status_code == 400)
data = {"title": "本地模型助教", "start_date": "2026-10-01", "total_days": "30"}
book_text = "# 项目目标\n实现问答API，并完成自动化测试和部署验收。"
response = client.post("/api/v1/taskbooks/upload", headers=h, data=data, files={"file": ("项目书.md", book_text.encode())})
check("项目书上传成功", response.status_code == 200)
book = response.json()
check("提取正文与来源", book["content"] == book_text and len(book["source_metadata"]["sha256"]) == 64)
check("保存项目工期", client.get("/api/v1/progress/1", headers=h).json()["schedule"]["total_days"] == 30)
check("组员可回看项目书", client.get("/api/v1/taskbooks", headers=member).json()["items"][0]["id"] == book["id"])
check("组员不可上传项目书", client.post("/api/v1/taskbooks/upload", headers=member, data=data, files={"file": ("a.txt", b"test")}).status_code == 403)
check("拒绝损坏DOCX", client.post("/api/v1/taskbooks/upload", headers=h, data=data, files={"file": ("a.docx", b"broken")}).status_code == 400)
check("拒绝空正文", client.post("/api/v1/taskbooks/upload", headers=h, data=data, files={"file": ("a.txt", b" ")}).status_code == 400)
check("拒绝超长正文", client.post("/api/v1/taskbooks/upload", headers=h, data=data, files={"file": ("a.txt", b"x"*20001)}).status_code == 400)

docx = io.BytesIO()
with zipfile.ZipFile(docx, "w") as z:
    z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>项目目标</w:t></w:r></w:p></w:body></w:document>')
check("DOCX提取", extract_taskbook("a.docx", docx.getvalue())[0] == "项目目标")

for title in ["完成API", "测试验收"]:
    response = client.post("/api/v1/plan/tasks", headers=h, json={"milestone": "开发", "title": title, "description": "运行测试并提供结果", "due_date": "2026-10-10"})
    assert response.status_code == 200
    if title == "完成API":
        client.patch("/api/v1/plan/tasks/" + str(response.json()["id"]), headers=h, json={"status": "done"})


def archive(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return stream.getvalue()


source = archive({"project/api/main.py": "print('one')\nprint('two')\n", "project/docs/README.md": "# API设计"})
response = client.post("/api/v1/progress/1/archives", headers=h, files={"file": ("source.zip", source)})
check("源码上传成功", response.status_code == 201)
check("源码统计准确", response.json()["source_files"] == 1 and response.json()["total_source_lines"] == 2)
for name in ["../escape.py", "/root.py", "C:/evil.py"]:
    response = client.post("/api/v1/progress/1/archives", headers=h, files={"file": ("bad.zip", archive({name: "x"}))})
    check("拒绝危险路径" + name, response.status_code == 400)

response = client.post("/api/v1/progress/1/refresh", headers=member)
check("组员刷新成功", response.status_code == 200)
first = response.json()
check("无模型纯规则45%", first["progress_pct"] == 45 and first["metrics"]["assessment_mode"] == "rule_fallback")
check("详细路径依据", any("api/main.py" in c["paths"] for c in first["metrics"]["rule"]["checks"]))
check("工期与建议写入快照", first["metrics"]["schedule"]["configured"] and bool(first["metrics"]["next_steps"]))
check("固定项目书版本", first["metrics"]["evidence"]["taskbook"]["id"] == book["id"])
check("上传数不冒充commit", first["metrics"]["uploads_7d"] == 1 and first["metrics"]["commits_7d"] is None)
check("阶段不冒充部署验收", first["stage"] == "开发")

original = progress_module.chat_once


async def fake(messages, **kwargs):
    evidence = json.loads(messages[-1]["content"])
    assert "taskbook" in evidence and "schedule" in evidence
    return json.dumps({"stage": "开发", "progress": 65, "reason": "api/main.py存在，测试尚无运行证据", "next_steps": ["补齐API测试，运行并记录通过与失败数"]}), None


progress_module.chat_once = fake
second = client.post("/api/v1/progress/1/refresh", headers=h).json()
check("规则与模型50/50融合", second["progress_pct"] == 55)
check("模型建议与来源", second["metrics"]["next_steps"][-1]["source"] == "模型")


async def object_steps(messages, **kwargs):
    return json.dumps({"stage": "开发", "progress": 65, "reason": "对象数组输出",
                       "next_steps": [{"step": "补齐API测试", "acceptance": "记录通过与失败数"}]}), None


progress_module.chat_once = object_steps
third = client.post("/api/v1/progress/1/refresh", headers=h).json()
check("对象数组next_steps不降级", third["metrics"]["assessment_mode"] == "llm" and third["progress_pct"] == 55)
check("对象数组建议保留验收条件", third["metrics"]["next_steps"][-1]["source"] == "模型" and
      "补齐API测试" in third["metrics"]["next_steps"][-1]["action"] and
      "记录通过与失败数" in third["metrics"]["next_steps"][-1]["action"])


async def bad(*args, **kwargs):
    return '{"stage":"部署","progress":NaN,"reason":"错误"}', None


progress_module.chat_once = bad
fallback = client.post("/api/v1/progress/1/refresh", headers=h).json()
check("非有限模型分降级", fallback["progress_pct"] == 45 and fallback["metrics"]["warning"])
async def mismatch(*args, **kwargs):
    return json.dumps({"stage": "开发", "progress": 80, "alignment": "mismatch",
                       "reason": "与任务书核心目标无关", "next_steps": ["不应进入计划"]}), None


progress_module.chat_once = mismatch
pending = client.post("/api/v1/progress/1/refresh", headers=h).json()
check("源码不匹配时拒绝融合高分，保留原证据", pending["progress_pct"] is None and
      pending["metrics"]["assessment_mode"] == "review" and pending["metrics"]["model"]["progress"] == 80 and
      pending["metrics"]["schedule"]["gap_pct"] is None and pending["metrics"]["next_steps"][0]["source"] == "证据核对")
dashboard = client.get("/api/v1/dashboard/teams", headers=login("teacher001", "Teacher@123")).json()
entry = next(team for team in dashboard if team["id"] == 1)
check("教师看板标记待核对，不当作无快照或低分", entry["health"] == "review" and entry["progress_pct"] is None)
progress_module.chat_once = original
client.put("/api/v1/progress/1/schedule", headers=h, json={"start_date": "2026-10-01", "total_days": 60})
history = client.get("/api/v1/progress/1", headers=h).json()
check("工期修改不改历史", history["history"][-1]["metrics"]["schedule"]["total_days"] == 30 and history["schedule"]["total_days"] == 60)
check("current历史契约", history["current"]["id"] == history["history"][0]["id"] and len(history["history"]) == 5 and history["current"]["progress_pct"] is None)
check("快照含trigger", history["current"]["trigger"] == "manual")

# ---- 公开地址走真实 API 校验；测试只替换出网传输，实际执行 Git 静态扫描 ----
def git(*args):
    subprocess.run(["git", *args], check=True, capture_output=True)

demo_repo = scratch / "demo_repo"
demo_repo.mkdir()
(demo_repo / "api").mkdir()
(demo_repo / "docs").mkdir()
(demo_repo / "api" / "main.py").write_text("print('one')\nprint('two')\n", encoding="utf-8")
(demo_repo / "docs" / "design.md").write_text("# 设计\n", encoding="utf-8")
(demo_repo / "Dockerfile").write_text("FROM python:3.12-slim\nCMD [\"python\", \"-m\", \"app.main\"]\n", encoding="utf-8")
git("init", "-b", "main", str(demo_repo))
git("-C", str(demo_repo), "config", "user.email", "t@example.com")
git("-C", str(demo_repo), "config", "user.name", "tester")
git("-C", str(demo_repo), "add", ".")
git("-C", str(demo_repo), "commit", "-m", "feat: 初版API骨架")
git("-C", str(demo_repo), "commit", "--allow-empty", "-m", "chore: 保持活跃")
public_url = "https://github.com/fixture/zhidao"
for label, invalid in [
    ("本地文件", demo_repo.as_uri()),
    ("非 HTTPS", "http://github.com/fixture/zhidao"),
    ("非 GitHub 主机", "https://example.test/fixture/zhidao"),
    ("带参数", public_url + "?ref=main"),
]:
    check(label + "拒绝绑定", client.post("/api/v1/progress/1/repo", headers=h,
          json={"repo_url": invalid}).status_code == 400)
real_clone = analyzer._clone
def fixture_clone(url, path):
    assert url == public_url
    return real_clone(demo_repo.as_uri(), path, fixture=True)
analyzer._clone = fixture_clone
check("非法协议拒绝绑定", client.post("/api/v1/progress/1/repo", headers=h, json={"repo_url": "ext::ssh::evil"}).status_code == 400)
check("绑定仓库", client.post("/api/v1/progress/1/repo", headers=h, json={"repo_url": public_url}).status_code == 200)
check("进度页回显绑定", client.get("/api/v1/progress/1", headers=h).json()["repo_url"] == public_url)
git_resp = client.post("/api/v1/progress/1/refresh", headers=member, json={"source": "git"})
check("组员Git刷新成功", git_resp.status_code == 200)
git_snap = git_resp.json()
check("commit指标真实", git_snap["metrics"]["commits_7d"] >= 1)
check("Git快照来源标记", git_snap["metrics"]["source"] == "git" and git_snap["metrics"]["algorithm_version"] == "git-evidence-v1")
check("Git快照结构证据", any("api/main.py" in c["paths"] for c in git_snap["metrics"]["rule"]["checks"]))
check("Git部署标记与ZIP同构", git_snap["metrics"]["markers"]["deploy"] is True and
      any(c["label"] == "部署配置" and c["found"] for c in git_snap["metrics"]["rule"]["checks"]))
check("Git证据留痕", git_snap["metrics"]["evidence"]["repo_url"] == public_url and git_snap["metrics"]["evidence"]["archive"] is None)
check("未绑定Git刷新400", client.post("/api/v1/progress/2/refresh", headers=login("stu201"), json={"source": "git"}).status_code == 400)
check("解绑", client.post("/api/v1/progress/1/repo", headers=h, json={"repo_url": ""}).status_code == 200)
check("解绑后Git刷新400", client.post("/api/v1/progress/1/refresh", headers=h, json={"source": "git"}).status_code == 400)
client.post("/api/v1/progress/1/repo", headers=h, json={"repo_url": public_url})
check("ZIP路径不受影响", client.post("/api/v1/progress/1/refresh", headers=h).status_code == 200 and
      client.get("/api/v1/progress/1", headers=h).json()["current"]["metrics"]["source"] == "zip")

before_limit = client.get("/api/v1/progress/1", headers=h).json()["current"]["id"]
old_limit, analyzer.MAX_BLOB_BYTES = analyzer.MAX_BLOB_BYTES, 1
try:
    over_budget = client.post("/api/v1/progress/1/refresh", headers=h, json={"source": "git"})
    check("Git 文件超预算拒绝且不保存快照", over_budget.status_code == 400 and
          client.get("/api/v1/progress/1", headers=h).json()["current"]["id"] == before_limit)
finally:
    analyzer.MAX_BLOB_BYTES = old_limit
analyzer._clone = real_clone
# 同样保护旧绑定；刷新必须拒绝并且不产生快照。
from app.models import Team  # noqa: E402

with SessionLocal() as db:
    db.get(Team, 1).repo_url = demo_repo.as_uri()
    db.commit()
previous = client.get("/api/v1/progress/1", headers=h).json()["current"]["id"]
check("遗留地址刷新失败且不保存", client.post("/api/v1/progress/1/refresh", headers=h,
      json={"source": "git"}).status_code == 400
      and client.get("/api/v1/progress/1", headers=h).json()["current"]["id"] == previous)

for day, expected, state in [(1, 10, "领先"), (5, 50, "基本同步"), (10, 100, "滞后"), (11, 100, "已逾期")]:
    outcome = schedule_status(date(2026, 1, 1), 10, datetime(2026, 1, day, tzinfo=timezone.utc), 50)
    check("工期边界第" + str(day) + "天", outcome["expected_pct"] == expected and outcome["status"] == state)
check("开始前0%", schedule_status(date(2026, 2, 1), 10, datetime(2026, 1, 31, tzinfo=timezone.utc), 0)["expected_pct"] == 0)
check("无工期不虚构", not schedule_status(None, None, datetime.now(timezone.utc), 50)["configured"])

settings.LLM_LOCAL = True
settings.DEEPSEEK_BASE_URL = "http://localhost:11434/v1"
check("本地无Key可用", gateway._headers() == {"Content-Type": "application/json"})
settings.DEEPSEEK_BASE_URL = "http://example.com/v1"
try:
    gateway._headers()
    raise AssertionError("应拒绝公网HTTP")
except gateway.LLMError:
    check("本地模式拒绝公网HTTP", True)
settings.DEEPSEEK_BASE_URL = "http://localhost:11434/v1"
settings.LLM_LOCAL = False
try:
    gateway._headers()
    raise AssertionError("应拒绝未启用本地模式")
except gateway.LLMError:
    check("远程模式拒绝HTTP", True)

# Real host gateway HTTP payload and LangGraph parser, using a local in-process mock transport.
import httpx  # noqa: E402

settings.LLM_LOCAL = True
real_client = httpx.AsyncClient


def handler(request):
    payload = json.loads(request.content)
    assert str(request.url) == "http://localhost:11434/v1/chat/completions"
    assert "authorization" not in request.headers
    assert payload["model"] == settings.DEEPSEEK_MODEL
    return httpx.Response(200, json={"choices": [{"message": {"content": '{"stage":"开发","progress":55,"reason":"本地网关已通过","next_steps":[]}'}}]})


gateway.httpx.AsyncClient = lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)
try:
    text, _ = asyncio.run(gateway.chat_once([{"role": "user", "content": "验证"}]))
    check("真实网关本地HTTP契约", json.loads(text)["progress"] == 55)
finally:
    gateway.httpx.AsyncClient = real_client
    settings.LLM_LOCAL = False
from pypdf import PdfWriter  # noqa: E402
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject  # noqa: E402

writer = PdfWriter()
page = writer.add_blank_page(300, 300)
stream = DecodedStreamObject()
stream.set_data(b"BT /F1 12 Tf 20 250 Td (Project goals and acceptance) Tj ET")
page[NameObject("/Contents")] = writer._add_object(stream)
page[NameObject("/Resources")] = DictionaryObject({
    NameObject("/Font"): DictionaryObject({NameObject("/F1"): DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica")})})})
pdf = io.BytesIO()
writer.write(pdf)
check("文字PDF提取", "Project goals" in extract_taskbook("project.pdf", pdf.getvalue())[0])
blank = PdfWriter()
blank.add_blank_page(300, 300)
empty_pdf = io.BytesIO()
blank.write(empty_pdf)
try:
    extract_taskbook("scan.pdf", empty_pdf.getvalue())
    raise AssertionError("无文字PDF应拒绝")
except ValueError as exc:
    check("扫描或空PDF明确提示OCR", "OCR" in str(exc))
settings.LLM_LOCAL = False
settings.DEEPSEEK_BASE_URL = "https://api.deepseek.com"
progress_module.chat_once = original
print(f"\n{checks} 项进度验收全部通过")
