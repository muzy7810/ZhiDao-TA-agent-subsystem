"""Original AI26 sample materials and import through the local application API."""

import hashlib
import json
import os
import secrets
import subprocess
import sys
import uuid
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import httpx
from openpyxl import load_workbook

# Configured only by the local launcher; no standalone write command.
ROOT: Path
OUT: Path
C: httpx.Client
N = "AI26"
scenes = [
    (
        "A",
        "校园知识问答",
        "校园办事指南常因不同版本出现冲突。设计可追溯的关键词检索与拒答流程。",
        "比较精确匹配与词项检索，区分无答案和多条候选",
        "标注四类问题；逐条核对引用；未命中时明确提示无法回答",
        "检索、引用、拒答分别验收；不使用真实个人记录",
        "知识条目清单",
        """KB={"借阅":"图书借阅期为30天（合成指南 KB01）","报修":"通过服务台登记（合成指南 KB02）","教室":"向教学服务台查询空闲时段（合成指南 KB03）"}
def solve(q):
    return [v for k,v in KB.items() if k in q] or ["未找到依据"]
if __name__=="__main__":
    assert solve("如何借阅")[0].endswith("KB01）")
    assert solve("天气") == ["未找到依据"]
    assert len(solve("借阅和报修")) == 2
    print(solve("如何报修"))
""",
    ),
    (
        "B",
        "实验设备故障分类",
        "根据合成温度和振动读数，把设备分为正常和需巡检。",
        "比较多数类基线与监督学习模型，解释混淆矩阵",
        "固定训练与留出数据；禁止把标签或样本编号作为特征",
        "报告准确率及假阴性，并解释合成数据不代表真实设备",
        "合成传感器数据",
        """import csv
import os
from pathlib import Path
def fit(train):
    return {y: sum(float(r["temperature"])+5*float(r["vibration"]) for r in train if r["label"]==y)/sum(r["label"]==y for r in train) for y in ("normal","inspect")}
if __name__=="__main__":
    rows=list(csv.DictReader(Path(__file__).with_name("samples.csv").open()))
    centers=fit([r for r in rows if r["split"]=="train"])
    holdout=[r for r in rows if r["split"]=="holdout"]
    predicted=[min(centers,key=lambda y:abs(centers[y]-float(r["temperature"])-5*float(r["vibration"]))) for r in holdout]
    print("holdout",len(holdout),"correct",sum(a==r["label"] for a,r in zip(predicted,holdout)),"false_negative",sum(a=="normal" and r["label"]=="inspect" for a,r in zip(predicted,holdout)))
""",
    ),
    (
        "C",
        "多角色教学助手",
        "项目组收集任务、证据和疑问，由规划与评审角色给出不同建议。",
        "区分规划建议、证据评价与汇总，避免把建议当作已交付结果",
        "实现两个本地规则角色；对照智导真实会诊，标记未知事实",
        "能复现实例、区分事实和建议；两角色结论要有各自依据",
        "合成协作输入",
        """import json
import os
from pathlib import Path
def solve(case):
    return {"planner":"先明确交付条件："+case["task"],"reviewer":"待核对："+case["missing"],"status":"待核对"}
if __name__=="__main__":
    case=json.loads(Path(__file__).with_name("case.json").read_text(encoding="utf-8"))
    print(json.dumps(solve(case),ensure_ascii=False))
""",
    ),
    (
        "D",
        "校园地图路径规划",
        "校园导览图中，部分道路临时关闭；在有限网格中规划可达路线。",
        "解释 BFS 最短步数条件及 A* 启发式的作用",
        "验证四邻接、障碍、不可达和起终点相同；记录访问节点数",
        "比较路径步数与搜索开销，结果须可从地图复算",
        "合成校园地图",
        """from collections import deque
import os
from pathlib import Path
def solve(grid,start,goal):
    q=deque([(start,[start])]); seen={start}
    while q:
        (x,y),path=q.popleft()
        if (x,y)==goal: return path
        for a,b in [(x+1,y),(x-1,y),(x,y+1),(x,y-1)]:
            if 0<=b<len(grid) and 0<=a<len(grid[b]) and grid[b][a]!="#" and (a,b) not in seen:
                seen.add((a,b)); q.append(((a,b),path+[(a,b)]))
    return None
if __name__=="__main__":
    grid=Path(__file__).with_name("map.txt").read_text().splitlines()
    path=solve(grid,(0,0),(4,3)); assert len(path)==8
    assert solve([".#."],(0,0),(2,0)) is None
    print(path)
""",
    ),
]


def make():
    for k, title, background, goal, steps, accept, data, code in scenes:
        d = OUT / (N + k + "_" + title)
        d.mkdir(exist_ok=True)
        tasks = [
            f"整理{data}并确认数据边界",
            f"实现{title}基础流程",
            "复核边界样例与复现实验",
            "整理证据、局限和最终演示",
        ]
        book = f"""# {title}
人工智能原理 · {N}{k} · 原创合成课程案例

## 项目背景与目标
{background}
学习目标：{goal}。提交时应能解释选择依据、输入输出和至少一种失败场景。

## 功能和技术要求
{steps}。程序需在 Python 3.11+ 运行；记录复现命令、依赖及实际输出。不得把合成案例结果泛化为真实教学或生产结论。

## 分工
组长负责范围、验收口径与合并成果；组员负责数据复核、边界用例和复现记录。建议分工不是系统个人派单。

## 交付及评分
提交可运行 ZIP、项目说明、输入数据及复现记录。{accept}。
评分建议：目标及边界 20%，算法与实现 35%，复现证据 30%，局限与展示 15%。系统进度估计不等同于评分。
开始日期：{(date.today() - timedelta(days=7)).isoformat()}；演示提交截止：{(date.today() + timedelta(days=20)).isoformat()}。

### 第1周
- {tasks[0]}
### 第2周
- {tasks[1]}
### 第3周
- {tasks[2]}
### 第4周
- {tasks[3]}
"""
        (d / "任务书.md").write_text(book, encoding="utf-8")
        src = d / "示例源码"
        src.mkdir(exist_ok=True)
        (src / "main.py").write_text(code, encoding="utf-8")
        (src / "README.md").write_text(
            f"# {title}\n\n运行：python main.py。\n\n{data}为合成资料。当前源码为课程阶段样例，不能当作期末验收。\n\n{accept}。\n",
            encoding="utf-8",
        )
        if k == "A":
            (src / "knowledge.md").write_text(
                "KB01 借阅 30 天；KB02 服务台登记报修；KB03 查询空闲教室。全部为虚构规则。",
                encoding="utf-8",
            )
        if k == "B":
            (src / "samples.csv").write_text(
                "temperature,vibration,label,split\n"
                + "".join(
                    f"{t},{v},{y},{split}\n"
                    for t, v, y, split in [
                        (23, 1, "normal", "train"),
                        (26, 2, "normal", "train"),
                        (30, 1, "normal", "train"),
                        (60, 6, "inspect", "train"),
                        (65, 5, "inspect", "train"),
                        (57, 7, "inspect", "train"),
                        (28, 2, "normal", "holdout"),
                        (62, 6, "inspect", "holdout"),
                        (45, 4, "inspect", "holdout"),
                    ]
                ),
                encoding="utf-8",
            )
            (src / "字段说明.md").write_text(
                "temperature：摄氏度；vibration：合成振动指标；label：人工合成标签；split：预先固定的训练/留出划分。",
                encoding="utf-8",
            )
        if k == "C":
            (src / "case.json").write_text(
                json.dumps(
                    {"task": "实现任务书版本回看", "missing": "没有可复现的版本切换证据"},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        if k == "D":
            (src / "map.txt").write_text("..#..\n..#..\n.....\n.#...\n", encoding="utf-8")
        if k == "A":
            (src / "test_sample.py").write_text(
                'from main import solve\nassert solve("未知问题")==["未找到依据"]\nassert len(solve("借阅报修"))==2\n',
                encoding="utf-8",
            )
            subprocess.run([sys.executable, str(src / "test_sample.py")], check=True)
        run = subprocess.run(
            [sys.executable, str(src / "main.py")],
            check=True,
            capture_output=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        (d / "本地样例运行输出.txt").write_text(run.stdout, encoding="utf-8")
        zp = d / f"阶段成果_{N + k}.zip"
        with ZipFile(zp, "w", ZIP_DEFLATED) as z:
            for f in sorted(src.iterdir()):
                if f.is_file() and f.suffix != ".pyc":
                    z.writestr(
                        ZipInfo(f.name, (2026, 11, 13, 0, 0, 0)),
                        f.read_bytes(),
                        compress_type=ZIP_DEFLATED,
                    )
        with ZipFile(zp) as z:
            assert z.testzip() is None and "main.py" in z.namelist()


def req(method, path, token=None, **kw):
    r = C.request(
        method,
        "/api/v1" + path,
        headers=({"Authorization": "Bearer " + token} if token else {}) | kw.pop("headers", {}),
        **kw,
    )
    if not r.is_success:
        raise RuntimeError(f"{method} {path}: {r.status_code} {r.text[:400]}")
    return r


def call(method, path, token=None, **kw):
    return req(method, path, token, **kw).json()


def demo(role):
    return call("POST", "/auth/demo-login", json={"role_key": role})["access_token"]


def stable(key):
    return str(uuid.UUID(bytes=hashlib.sha256((N + key).encode()).digest()[:16], version=4))


def login(name, pwd):
    return call("POST", "/auth/login", json={"username": name, "password": pwd})


def import_data():
    admin, teacher, ta = [demo(r) for r in ["admin", "teacher", "ta"]]
    vault = ROOT / "student-credentials.json"
    if not vault.exists():
        with os.fdopen(
            os.open(vault, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf8"
        ) as file:
            json.dump(
                {
                    N + k + i: {
                        "initial": "Az9!" + secrets.token_urlsafe(18),
                        "final": "Fz8!" + secrets.token_urlsafe(20),
                    }
                    for k, *_ in scenes
                    for i in "12"
                },
                file,
            )
    creds = json.loads(vault.read_text())
    names = ["林星禾", "许知远", "沈听澜", "程予安", "顾明栩", "宋云舟", "苏映川", "陆清乔"]
    tokens = {}
    for j, (k, *_) in enumerate(scenes):
        for i in "12":
            u = N + k + i
            p = creds[u]
            real = "演示·" + names[j * 2 + int(i) - 1]
            prior = call("GET", "/admin/users", admin, params={"q": u})["items"]
            match = next((x for x in prior if x["username"].lower() == u.lower()), None)
            if not match:
                call(
                    "POST",
                    "/admin/users",
                    admin,
                    json={
                        "username": u,
                        "real_name": real,
                        "role": "student",
                        "password": p["initial"],
                    },
                )
            elif match["real_name"] != real or match["role"] != "student":
                raise RuntimeError("账号命名冲突：" + u)
            r = C.post("/auth/login", json={"username": u, "password": p["final"]})
            a = r.json() if r.is_success else login(u, p["initial"])
            if a["must_change_password"]:
                a = call(
                    "POST",
                    "/auth/change-password",
                    a["access_token"],
                    json={"old_password": p["initial"], "new_password": p["final"]},
                )
            tokens[u] = a["access_token"]
    old = {x["team_no"]: x for x in call("GET", "/teams", teacher)}
    wb = load_workbook(BytesIO(req("GET", "/teams/import-template", teacher).content))
    ws = wb.active
    ws.delete_rows(2, ws.max_row)
    for j, (k, title, *_) in enumerate(scenes):
        num = N + k
        if num in old:
            if old[num]["name"] != "【课程演示】" + title:
                raise RuntimeError("分组冲突 " + num)
            continue
        for i in "12":
            ws.append(
                [
                    num,
                    "【课程演示】" + title,
                    num + i,
                    "演示·" + names[j * 2 + int(i) - 1],
                    "是" if i == "1" else "否",
                    "ta001",
                ]
            )
    if ws.max_row > 1:
        temp = BytesIO()
        wb.save(temp)
        res = call(
            "POST",
            "/teams/import",
            teacher,
            files={"file": ("AI26-课程分组.xlsx", temp.getvalue())},
        )
        print(res, flush=True)
        assert not res["failed"]
    manifest = {}
    for k, title, *_ in scenes:
        num = N + k
        leader, member = tokens[num + "1"], tokens[num + "2"]
        d = OUT / (num + "_" + title)
        path = d / "任务书.md"
        zp = d / f"阶段成果_{num}.zip"
        team = call("GET", "/teams/my", leader)["teams"][0]
        mid = call("GET", "/teams/my", member)["teams"][0]["id"]
        tid = team["id"]
        assert team["team_no"] == num and tid == mid
        books = call("GET", "/taskbooks", leader)["items"]
        book = next((x for x in books if x["title"] == title), None)
        if not book:
            book = call(
                "POST",
                "/taskbooks/upload",
                leader,
                files={"file": (path.name, path.read_bytes())},
                data={
                    "title": title,
                    "start_date": (date.today() - timedelta(days=7)).isoformat(),
                    "total_days": "28",
                },
            )
        plan = call("GET", "/plan", leader)["current"]
        if not plan and k != "D":
            call("POST", "/plan/generate", leader, json={"task_book_id": book["id"], "mode": "taskbook"})
            plan = call("GET", "/plan", leader)["current"]
        if plan:
            statuses = {
                "A": ["done", "done", "doing", "todo"],
                "B": ["done", "doing", "blocked", "todo"],
                "C": ["done", "doing", "todo", "todo"],
            }[k]
            for task, status in zip(plan["tasks"], statuses):
                if task["status"] != status and task["status"] == "todo":
                    call(
                        "PATCH",
                        f"/plan/tasks/{task['id']}",
                        member,
                        json={"status": status},
                        headers={"X-Task-Revision": task["revision"]},
                    )
        entry = {"team_id": tid, "taskbook_id": book["id"], "plan_id": plan["id"] if plan else None}
        if k in "AB":
            path = f"/progress/{tid}"
            state = call("GET", path, leader)
            digest = hashlib.sha256(zp.read_bytes()).hexdigest()
            archive = state["archive"]
            if not archive or archive["sha256"] != digest:
                if archive:
                    raise RuntimeError("不覆盖不同的现有档案 " + num)
                archive = call(
                    "POST",
                    path + "/archives",
                    member,
                    files={"file": (zp.name, zp.read_bytes(), "application/zip")},
                )
            entry.update(archive_id=archive["id"], sha256=digest)
            if k == "A":
                row = call(
                    "POST",
                    path + "/refresh",
                    leader,
                    json={"source": "zip", "request_key": stable("assessmentA")},
                )
                entry.update(
                    snapshot_id=row["id"], assessment_mode=row["metrics"].get("assessment_mode")
                )
        if k in "AC":
            name = "补充拒答边界示例" if k == "A" else "补充角色意见冲突的处理记录"
            requests = call("GET", "/plan/requests", leader)
            row = next(
                (r for r in requests if r.get("payload", {}).get("task", {}).get("title") == name),
                None,
            )
            if not row:
                pending = call(
                    "POST",
                    "/plan/tasks",
                    member,
                    json={
                        "milestone": "证据补充",
                        "title": name,
                        "description": "记录最小复现输入、实际观察和待确认事项。",
                        "role_tag": "test",
                        "due_date": (date.today() + timedelta(days=10)).isoformat(),
                    },
                )
                row = next(
                    r for r in call("GET", "/plan/requests", leader) if r["id"] == pending["request_id"]
                )
            entry["request_id"] = row["id"]
            if k == "A" and row["status"] == "pending":
                call(
                    "POST",
                    f"/plan/requests/{row['id']}/review",
                    leader,
                    json={"decision": "approved", "reason": "请附合成输入和复现命令。"},
                )
        if k in "ABC":
            tips = {
                "A": "请复核无匹配问题的拒答，以及引用能否对应到条目编号。",
                "B": "请补充假阴性的解释及留出集边界；先不要把样例指标写成真实设备效果。",
                "C": "请区分规划角色和测试角色的结论，汇总时标明未核对的内容。",
            }
            n = call(
                "POST",
                f"/teams/{tid}/notify",
                teacher,
                json={
                    "title": "课程反馈｜" + title,
                    "content": tips[k],
                    "request_key": stable("notice" + k),
                },
            )
            entry["notification_id"] = n["id"]
            if k == "A":
                call("PATCH", f"/notifications/{n['id']}/read", member)
        manifest[num] = entry
        (ROOT / "已导入清单.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(num, entry, flush=True)
    question = "【人工智能原理】如何用最小示例验证问答系统的拒答？"
    if not any(
        x["question"] == question
        for x in call("GET", "/faq", ta, params={"keyword": "最小示例验证问答系统"})
    ):
        call(
            "POST",
            "/faq",
            ta,
            json={
                "question": question,
                "answer": "准备一个能命中知识条目的问题和一个没有条目支持的问题。分别检查引用与拒答提示；不能用流畅的回答代替可追溯依据。",
                "tags": ["人工智能原理", "知识问答"],
            },
        )


def populate(directory: Path, client: httpx.Client) -> None:
    global ROOT, OUT, C
    ROOT, C = directory, client
    OUT = ROOT / "课程材料"
    OUT.mkdir(exist_ok=True)
    make()
    import_data()
