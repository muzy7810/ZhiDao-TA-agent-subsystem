"""代码感知模块冒烟：不依赖 PostgreSQL 与 DeepSeek Key，用 SQLite + 本地 git 仓库验证：

  迁移(含 0002) → 仓库绑定（组内共享/越权）→ 特征提取（真实 git 仓库）→
  规则层快照 → LLM 降级与融合（mock）→ 历史快照 → 异常路径

运行：cd api && python scripts/smoke_progress.py
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_tmpdir = tempfile.mkdtemp(prefix="zd_prog_smoke_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdir}/smoke.db"
os.environ["DEEPSEEK_API_KEY"] = ""  # 置空占位：config 的 .env 自动加载用 setdefault，不会覆盖

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seeds.seed import seed  # noqa: E402
from app.services.progress import analyzer  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(f"  {'✓' if cond else '✗'} {name} {extra}")


def _git_available() -> bool:
    try:
        analyzer.ensure_git_executable()
        return True
    except RuntimeError:
        return False


def _make_local_repo(path: str) -> None:
    os.makedirs(path, exist_ok=True)
    git_exe = analyzer._git_exe()

    def git(*args):
        subprocess.run(
            [git_exe, "-C", path, *args], check=True, capture_output=True,
        )
    git("init")
    git("config", "user.name", "smoke")
    git("config", "user.email", "smoke@test")
    with open(os.path.join(path, "README.md"), "w", encoding="utf-8") as f:
        f.write("# demo\n")
    git("add", ".")
    git("commit", "-m", "init project")
    os.makedirs(os.path.join(path, "test"), exist_ok=True)
    with open(os.path.join(path, "test", "test_demo.py"), "w", encoding="utf-8") as f:
        f.write("def test_ok():\n    assert True\n")
    with open(os.path.join(path, "app.py"), "w", encoding="utf-8") as f:
        f.write("print('hello')\n")
    git("add", ".")
    git("commit", "-m", "feat: add app and tests")


Base.metadata.create_all(bind=engine)
seed(sessionmaker(bind=engine)())
# These fixtures focus on progress permissions; password gates are in smoke_workflows.
from app.database import SessionLocal  # noqa: E402
from app.models import User as FixtureUser  # noqa: E402

with SessionLocal() as fixture_db:
    fixture_db.query(FixtureUser).update({"must_change_password": False})
    fixture_db.commit()
client = TestClient(app)


def _login(username, password):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


print("\n[1] 仓库绑定")
H = _login("stu101", "Stu@1234")  # G01 组长
H2 = _login("stu102", "Stu@1234")  # G01 组员
HX = _login("stu201", "Stu@1234")  # G02 组长

r = client.post("/api/v1/progress/1/refresh", headers=H)
check("未绑定仓库刷新 400", r.status_code == 400)
r = client.post(
    "/api/v1/progress/1/repo", headers=H,
    json={"repo_url": "ext::sh -c curl@evil.sh"},
)
check("恶意协议 URL 绑定 400（命令注入防护）", r.status_code == 400, r.text[:80])
r = client.post("/api/v1/progress/1/repo", headers=HX, json={"repo_url": "https://x.com/a/b.git"})
check("跨组绑定 404", r.status_code == 404)
r = client.get("/api/v1/progress/1", headers=HX)
check("跨组查询 404", r.status_code == 404)

print("\n[2] Git 特征与快照（本地真实仓库）")
if not _git_available():
    print("  ! 未找到 git 可执行文件，跳过特征用例（CI 的 ubuntu 自带 git，不受影响）")
    sys.exit(1 if FAIL else 0)

repo_path = os.path.join(_tmpdir, "demo_repo")
_make_local_repo(repo_path)
from pathlib import Path as _Path  # noqa: E402

repo_uri = _Path(repo_path).as_uri()  # file:///…，白名单内

r = client.post("/api/v1/progress/1/repo", headers=H, json={"repo_url": repo_uri})
check("组长绑定仓库", r.status_code == 200)
r = client.get("/api/v1/progress/1", headers=H2)
check("组内共享可见 repo_url", r.status_code == 200 and r.json()["repo_url"] == repo_uri)

r = client.post("/api/v1/progress/1/refresh", headers=H2)
check("组员刷新生成快照", r.status_code == 200, r.text[:120])
snap = r.json()
check("commit 数与净增量正确", snap["metrics"]["commits_7d"] == 2 and snap["metrics"]["net_loc_7d"] > 0,
      str(snap["metrics"]))
check("stage 合法且进度在区间", snap["stage"] in analyzer.STAGE_OPTIONS
      and 0 <= snap["progress_pct"] <= 100, f"{snap['stage']} {snap['progress_pct']}")
check("无 Key 走规则层降级", "规则层判定" in snap["detail"])

r = client.post("/api/v1/progress/1/refresh", headers=H)
check("再次刷新 history 累积", r.status_code == 200)
r = client.get("/api/v1/progress/1", headers=H)
check("历史快照 2 条", len(r.json()["history"]) == 2)

bad_path = os.path.join(_tmpdir, "not_a_repo")
os.makedirs(bad_path, exist_ok=True)
r = client.post("/api/v1/progress/1/repo", headers=H, json={"repo_url": _Path(bad_path).as_uri()})
check("绑定非 git 目录后刷新 400", client.post(
    "/api/v1/progress/1/refresh", headers=H).status_code == 400)
client.post("/api/v1/progress/1/repo", headers=H, json={"repo_url": repo_uri})  # 恢复

r = client.get("/api/v1/progress/1", params={"limit": 1}, headers=H)
check("limit=1 只返回 1 条历史", len(r.json()["history"]) == 1)
r = client.get("/api/v1/progress/1", params={"limit": 500}, headers=H)
check("超限 limit 正常钳制返回", r.status_code == 200 and len(r.json()["history"]) >= 2)

print("\n[3] LLM 融合层（mock chat_once）")
import app.api.progress as progress_module  # noqa: E402

_orig_chat = progress_module.chat_once


async def _fake_chat(messages, temperature=0.0, max_tokens=100):
    import json as _json
    return _json.dumps({"stage": "开发", "progress": 70, "reason": "已有测试目录与多模块结构"}), None


progress_module.chat_once = _fake_chat
r = client.post("/api/v1/progress/1/refresh", headers=H)
snap = r.json()
check("LLM 可用时融合判定", r.status_code == 200 and "LLM 层" in snap["detail"], snap["detail"][:80])
rule_pct = float(snap["detail"].split("规则层 ")[1].split("%")[0])
check("融合进度 = 规则×0.5 + LLM×0.5", abs(snap["progress_pct"] - round(0.5 * rule_pct + 0.5 * 70, 1)) < 0.11,
      f"progress={snap['progress_pct']} rule={rule_pct}")


async def _bad_chat(messages, temperature=0.0, max_tokens=100):
    return "not json", None


progress_module.chat_once = _bad_chat
r = client.post("/api/v1/progress/1/refresh", headers=H)
check("LLM 输出非法自动降级规则层", r.status_code == 200 and "规则层判定" in r.json()["detail"])
progress_module.chat_once = _orig_chat

print(f"\n结果：{len(PASS)} 通过 / {len(FAIL)} 失败")
if FAIL:
    print("失败项：", FAIL)
    sys.exit(1)
print("代码感知冒烟全部通过 ✔")
