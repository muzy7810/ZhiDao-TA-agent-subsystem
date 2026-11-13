"""三类课程任务书→规划→源码→快照的隔离验收；--files只读外部附件，不入仓库。"""
import argparse
import hashlib
import io
import json
import os
import sys
import tempfile
import zipfile
from datetime import date, timedelta
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--files", nargs=3)
parser.add_argument("--live-model", action="store_true")
parser.add_argument("--report")
args = parser.parse_args()
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
folder = Path(tempfile.mkdtemp(prefix="zd_taskbooks_"))
os.environ["DATABASE_URL"] = "sqlite:///" + (folder / "test.db").as_posix()
os.environ["SOURCE_ARCHIVE_DIR"] = str(folder / "archives")
os.environ["SCHEDULER_ENABLED"] = "false"
if not args.live_model:
    os.environ["DEEPSEEK_API_KEY"] = ""
    os.environ["LLM_LOCAL"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.seeds.seed import seed  # noqa: E402
from app.services.plan_generator import PlanParseError, _extract_milestones  # noqa: E402
from app.services.progress.source import analyze_zip  # noqa: E402
from app.services.taskbook_structure import weekly_plan  # noqa: E402

if args.live_model and not (settings.DEEPSEEK_API_KEY or settings.LLM_LOCAL):
    sys.exit("真实模型未配置，不能将本次验证标记为真实模型验收")
Base.metadata.create_all(engine)
with SessionLocal() as db:
    seed(db)
    db.query(User).update({"must_change_password": False})
    db.commit()
c = TestClient(app)
count = 0
report = {"real_model_requested": args.live_model, "cases": []}


def check(name, condition):
    global count
    assert condition, name
    count += 1
    print("PASS", name, flush=True)


explicit_weeks = weekly_plan("""## 第 1 周：准备
- [x] 设计测试
## 验收说明
- 不应该进入任务
## W2
1. 实现接口
~~~md
## 第3周
- 这是代码示例
~~~
""")
check("普通周标题和列表可回退，忽略无关段落和代码围栏",
      [[task["title"] for task in week["tasks"]] for week in explicit_weeks] == [["设计测试"], ["实现接口"]])


def login(name, password):
    r = c.post("/api/v1/auth/login", json={"username": name, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


h = login("stu101", "Stu@1234")
teacher = login("teacher001", "Teacher@123")
ta = login("ta001", "Ta@123456")
topics = ["图像分类与轻量化", "金融文本情感分析", "多智能体资源推荐"]
sources = [
    {"train.py": "import torch\ndef build_cnn(): return torch.nn.Linear(4, 2)\ndef train(): return build_cnn()\n",
     "compression/quantize.py": "def prune_and_quantize(model): return model\n", "tests/test_model.py": "def test_shape(): assert True\n"},
    {"finetune.ipynb": json.dumps({"cells": [{"cell_type": "code", "source": ["from transformers import AutoModel\n", "def finetune(): pass\n"],
                                               "outputs": [{"text": "this output is ignored"}]}]}).replace("def finetune(): pass", "def finetune(): return AutoModel"),
     "data/clean.py": "def clean_text(): pass\n"},
    {"agents/recommender.py": "class ProfileAgent:\n    def profile(self): return {}\ndef q_learning(): return 0\n",
     "tests/test_recommender.py": "def test_recommend(): assert True\n"}]
for i, topic in enumerate(topics):
    if args.files:
        path = Path(args.files[i])
        raw = path.read_bytes()
        title = path.stem
    else:
        title = topic
        raw = ("# " + topic + "\n| 周次 | 核心任务 | 交付物 | 工作量 | 合格线 | 良好线 | 优秀线 |\n"
               + "\n".join(f"| W{w} | {topic}第{w}阶段 | 第{w}周交付 | 5小时 | 基线可复现 | 指标表完整 | 有消融验证 |" for w in range(1, 6))).encode()
    text = raw.decode("utf-8-sig").strip()
    start = date.today() - timedelta(days=12)
    r = c.post("/api/v1/taskbooks/upload", headers=h, data={"title": title, "start_date": start.isoformat(), "total_days": "35"},
               files={"file": ("taskbook.md", raw)})
    check(topic + "全文导入", r.status_code == 200 and r.json()["content"] == text)
    book = r.json()
    check(topic + "来源哈希", book["source_metadata"]["sha256"] == hashlib.sha256(raw).hexdigest())
    r = c.post("/api/v1/plan/generate", headers=h, json={"task_book_id": book["id"], "mode": "auto"})
    check(topic + "生成规划可用", r.status_code == 200)
    plan = r.json()
    milestones = {t["milestone"] for t in plan["tasks"]}
    check(topic + "五周完整", len(milestones) == 5 and all(any(m.upper().startswith(f"W{w}") for m in milestones) for w in range(1, 6)))
    check(topic + "任务在35天工期内", all(start <= date.fromisoformat(t["due_date"]) <= start + timedelta(days=34) for t in plan["tasks"]))
    check(topic + "规划绑定本版任务书", plan["task_book_id"] == book["id"])
    if not args.live_model:
        check(topic + "降级来源明确", plan["generated_by"] == "taskbook" and bool(plan["generation_note"]))
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for filename, content in sources[i].items():
            z.writestr(filename, content)
        z.writestr("README.md", "Synthetic acceptance fixture; no training metrics, weights or claimed outcomes.\n")
    r = c.post("/api/v1/progress/1/archives", headers=h, files={"file": ("synthetic-source.zip", stream.getvalue())})
    check(topic + "源码上传", r.status_code == 201)
    r = c.post("/api/v1/progress/1/refresh", headers=h)
    check(topic + "快照生成", r.status_code == 200)
    snapshot = r.json()
    evidence = snapshot["metrics"]["evidence"]
    check(topic + "任务书与规划基线一致", evidence["taskbook"]["id"] == book["id"] and evidence["plan_id"] == plan["id"])
    check(topic + "机器学习源码识别", snapshot["metrics"]["markers"]["model"] is True)
    check(topic + "静态代码证据", bool(evidence["code_evidence"]) and all("this output" not in str(x) for x in evidence["code_evidence"]))
    check(topic + "未执行训练不冒充验收", snapshot["progress_pct"] < 100 and "未执行" in str(evidence["limitations"]))
    for staff in [teacher, ta]:
        r = c.get("/api/v1/dashboard/teams/1", headers=staff)
        check(topic + "教学端看同一快照", r.status_code == 200 and r.json()["history"][0]["id"] == snapshot["id"])
    report["cases"].append({"title": title, "taskbook_sha256": book["source_metadata"]["sha256"], "characters": len(text),
        "milestones": sorted(milestones), "task_count": len(plan["tasks"]), "plan_source": plan["generated_by"],
        "assessment_mode": snapshot["metrics"]["assessment_mode"], "progress": snapshot["progress_pct"],
        "model_reason": (snapshot["metrics"].get("model") or {}).get("reason"), "snapshot_id": snapshot["id"]})
history = c.get("/api/v1/progress/1", headers=h).json()["history"]
check("三次快照固定不同任务书", len(history) == 3 and len({s["metrics"]["evidence"]["taskbook"]["id"] for s in history}) == 3)
for invalid in ["[]", '{"milestones":[{"name":"bad","tasks":1}]}']:
    try:
        _extract_milestones(invalid)
    except PlanParseError:
        check("畸形模型输出可处理", True)
    else:
        raise AssertionError("畸形模型输出未拒绝")
with zipfile.ZipFile(folder / "malformed.zip", "w") as z:
    z.writestr("broken.ipynb", "not json")
    z.writestr("broken.py", "def invalid syntax(")
    z.writestr("empty.py", "")
    z.writestr("valid_magic.ipynb", json.dumps({"cells":[{"cell_type":"code","source":["%matplotlib inline\n","import torch\n","def train(): return torch.nn.Linear(2, 1)\n"]},{"cell_type":"code","source":["%%bash\n","echo should_not_run\n"]}]}))
features = analyze_zip(folder / "malformed.zip")
check("坏Notebook和语法反馈", len(features["diagnostics"]) == 2 and features["source_files"] == 2)
check("Notebook魔法命令不误报", not any(d['path']=='valid_magic.ipynb' for d in features['diagnostics']) and any(e['path']=='valid_magic.ipynb' and e['syntax_status']=='parsed' for e in features['code_evidence']))
report["checks"] = count
if args.report:
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"RESULT: {count} passed")
