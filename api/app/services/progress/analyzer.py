"""Git 仓库特征提取（近 7 天窗口）与规则层进度。

只依赖本地 git 可执行文件（GitPython）；分析在临时 clone 中完成，用完即删。
私有仓库 token 属后续迭代，当前仅支持公开仓库与本地路径。
"""
import os
import re
import shutil
import subprocess
import tempfile

# GitPython 在 import 时即校验 git 可执行文件，需先探测 PATH 与常见安装位置
_GIT_CANDIDATES = [
    shutil.which("git"),
    r"C:\Program Files\Git\cmd\git.exe",
    r"C:\Program Files\Git\bin\git.exe",
    os.path.expanduser(r"~\PortableGit\cmd\git.exe"),
    os.path.expanduser(r"~\PortableGit\bin\git.exe"),
    "/usr/bin/git",
]
if not shutil.which("git"):
    for _c in _GIT_CANDIDATES:
        if _c and os.path.isfile(_c):
            os.environ.setdefault("GIT_PYTHON_GIT_EXECUTABLE", _c)
            break
os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")

from git import Repo  # noqa: E402

STAGE_OPTIONS = ["规划", "设计", "开发", "联调", "部署"]
SIGNIFICANT_FILES = ["docker-compose.yml", "Dockerfile", "requirements.txt", "package.json", "README.md"]

_ALLOWED_SCHEMES = ("https://", "http://", "file://")


def validate_repo_url(url: str) -> str:
    """仓库地址白名单：仅允许 https/http/file 协议。

    GitPython 会把 URL 透传给 git，ext::ssh:: 等协议可携带任意命令，必须在绑定与
    分析前拦截。本地测试场景使用 file:// （Path.as_uri() 生成）。
    """
    u = (url or "").strip()
    if not u.lower().startswith(_ALLOWED_SCHEMES):
        raise ValueError("仅支持 https:// 的公开 Git 仓库地址（本地测试可用 file://）")
    if u.lower().startswith(("https://", "http://")) and " " in u:
        raise ValueError("仓库地址不能包含空格")
    return u


def _git_exe() -> str:
    return os.environ.get("GIT_PYTHON_GIT_EXECUTABLE") or "git"


def ensure_git_executable() -> None:
    """供冒烟/启动自检：确认 git 可用，否则抛 RuntimeError。"""
    try:
        subprocess.run([_git_exe(), "--version"], capture_output=True, check=True)
    except Exception as e:
        raise RuntimeError("未找到 git 可执行文件，无法进行代码感知分析") from e


def _run_git(repo_path: str, *args: str) -> str:
    out = subprocess.run(
        [_git_exe(), "-C", repo_path, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])} 失败: {out.stderr.strip()[:200]}")
    return out.stdout


def extract_features(repo_url: str) -> dict:
    """clone 仓库并提取近 7 天特征。失败抛 RuntimeError；URL 非法抛 ValueError。"""
    repo_url = validate_repo_url(repo_url)
    ensure_git_executable()
    workdir = tempfile.mkdtemp(prefix="zd_repo_")
    repo_path = os.path.join(workdir, "repo")
    try:
        Repo.clone_from(repo_url, repo_path, depth=200)
        commits_7d, log_lines = _commit_stats(repo_path)
        loc_add, loc_del = _numstat(repo_path)
        markers = _significant_files(repo_path)
        tree_summary = _tree_summary(repo_path)
        return {
            "commits_7d": commits_7d,
            "loc_add": loc_add,
            "loc_del": loc_del,
            "log_lines": log_lines,
            "markers": markers,
            "tree_summary": tree_summary,
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _commit_stats(repo_path: str) -> tuple[int, list[str]]:
    out = _run_git(repo_path, "log", "--since=7.days", "--pretty=format:%s", "--all")
    subjects = [s for s in out.splitlines() if s.strip()]
    oneline = _run_git(repo_path, "log", "--pretty=format:%s (%ad)", "--date=short", "-10", "--all")
    return len(subjects), oneline.splitlines()


def _numstat(repo_path: str) -> tuple[int, int]:
    out = _run_git(repo_path, "log", "--since=7.days", "--numstat", "--pretty=format:", "--all")
    add = dele = 0
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3:
            add += int(parts[0]) if parts[0].isdigit() else 0
            dele += int(parts[1]) if parts[1].isdigit() else 0
    return add, dele


def _significant_files(repo_path: str) -> list[str]:
    found = []
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d != ".git"]
        rel = os.path.relpath(root, repo_path)
        for f in files:
            relpath = os.path.normpath(os.path.join(rel, f)).replace("\\", "/")
            if relpath in SIGNIFICANT_FILES or relpath.startswith("test"):
                found.append(relpath)
        if len(found) > 20:
            break
    return found[:20]


def _tree_summary(repo_path: str, max_entries: int = 40) -> str:
    entries = []
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d != ".git"]
        rel = os.path.relpath(root, repo_path)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth > 2:
            dirs[:] = []
            continue
        indent = "  " * depth
        for d in dirs[:10]:
            entries.append(f"{indent}{d}/")
        for f in files[:10]:
            entries.append(f"{indent}{f}")
        if len(entries) > max_entries:
            break
    return "\n".join(entries[:max_entries])


def rule_stage_progress(features: dict, task_progress: float | None) -> tuple[str, float]:
    """规则层：commit 活跃度（+任务完成率，若有）映射为阶段与进度。

    返回 (stage, progress_pct 0-100)。task_progress 为 plan_task 完成率（0-1），无规划时 None。
    """
    commits = features["commits_7d"]
    if commits == 0:
        activity = 10.0
        stage = "规划"
    elif commits <= 2:
        activity = 25.0
        stage = "规划"
    elif commits <= 6:
        activity = 45.0
        stage = "设计"
    elif commits <= 15:
        activity = 65.0
        stage = "开发"
    else:
        activity = 80.0
        stage = "开发"
    if any(m.startswith(("Dockerfile", "docker-compose", "deploy")) for m in features["markers"]):
        stage = "部署" if activity >= 65 else stage

    if task_progress is not None:
        rule = 0.5 * (task_progress * 100) + 0.5 * activity
    else:
        rule = activity
    return stage, round(min(95.0, rule), 1)


def parse_llm_judgement(text: str) -> dict | None:
    """解析 LLM 判定输出 JSON：{stage, progress, reason}。失败返回 None。"""
    import json

    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(t[start : end + 1])
    except json.JSONDecodeError:
        return None
    stage = str(data.get("stage") or "").strip()
    progress = data.get("progress")
    if stage not in STAGE_OPTIONS or not isinstance(progress, (int, float)):
        return None
    return {
        "stage": stage,
        "progress": max(0.0, min(100.0, float(progress))),
        "reason": str(data.get("reason") or "")[:500],
    }
