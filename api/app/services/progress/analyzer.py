"""Git 仓库特征提取：近 7 天 commit 活跃度 + 与 ZIP 同构的静态结构证据。

仅依赖本地 git 可执行文件（subprocess）；分析在临时浅克隆中完成，用完即删。
当前仅支持公开仓库（https）；ZHIDAO_GIT_PROXY 环境变量可为克隆配置 HTTP 代理。
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

from app.services.progress.source import EXCLUDED, SOURCE_SUFFIXES, is_test_path

GIT_FEATURE_VERSION = "git-static-v1"
API_PARTS = {"api", "apis", "routes", "controllers"}
MODEL_PARTS = {"model", "models", "algorithm", "algorithms"}
DESIGN_PARTS = {"docs", "design"}
DEPLOY_NAMES = {"dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
MAX_SCAN_FILES = 5000
MAX_TREE = 400

_ALLOWED_SCHEMES = ("https://", "http://", "file://")


def validate_repo_url(url: str) -> str:
    """仓库地址白名单：仅允许 https/http/file 协议。

    Git 会把 URL 透传给远端，ext::ssh:: 等协议可携带任意命令，必须在绑定与
    分析前拦截；克隆命令额外使用 "--" 分隔防选项注入。本地测试用 file://。
    """
    u = (url or "").strip()
    if not u.lower().startswith(_ALLOWED_SCHEMES):
        raise ValueError("仅支持 https:// 的公开 Git 仓库地址（本地测试可用 file://）")
    if u.lower().startswith(("https://", "http://")) and " " in u:
        raise ValueError("仓库地址不能包含空格")
    return u


def ensure_git_executable() -> None:
    """供冒烟/启动自检：确认 git 可用，否则抛 RuntimeError。"""
    try:
        subprocess.run([_git_exe(), "--version"], capture_output=True, check=True)
    except Exception as e:
        raise RuntimeError("未找到 git 可执行文件，无法进行 Git 代码感知分析") from e


def _git_exe() -> str:
    return shutil.which("git") or "git"


def _git_env() -> dict:
    env = os.environ.copy()
    proxy = os.getenv("ZHIDAO_GIT_PROXY", "").strip()
    if proxy:
        # git >= 2.31 支持环境变量注入配置，避免改动用户全局 git config
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "http.proxy"
        env["GIT_CONFIG_VALUE_0"] = proxy
    return env


def _run_git(repo_path: str, *args: str, timeout: int = 120) -> str:
    out = subprocess.run(
        [_git_exe(), "-C", repo_path, *args],
        capture_output=True, text=True, encoding="utf-8", errors="ignore", env=_git_env(), timeout=timeout,
    )
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])} 失败: {out.stderr.strip()[:200]}")
    return out.stdout


def _clone(repo_url: str, repo_path: str) -> None:
    out = subprocess.run(
        [_git_exe(), "clone", "--depth", "200", "--single-branch", "--", repo_url, repo_path],
        capture_output=True, text=True, encoding="utf-8", errors="ignore", env=_git_env(), timeout=300,
    )
    if out.returncode != 0:
        detail = out.stderr.strip().splitlines()[-1][:160] if out.stderr.strip() else "请确认地址为公开仓库"
        raise RuntimeError(f"仓库克隆失败：{detail}")


def _commit_stats(repo_path: str) -> tuple[int, list[str]]:
    out = _run_git(repo_path, "log", "--since=7.days", "--pretty=format:%s")
    subjects = [s for s in out.splitlines() if s.strip()]
    oneline = _run_git(repo_path, "log", "--pretty=format:%s (%ad)", "--date=short", "-10")
    return len(subjects), oneline.splitlines()


def _numstat(repo_path: str) -> tuple[int, int]:
    out = _run_git(repo_path, "log", "--since=7.days", "--numstat", "--pretty=format:")
    add = dele = 0
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3:
            add += int(parts[0]) if parts[0].isdigit() else 0
            dele += int(parts[1]) if parts[1].isdigit() else 0
    return add, dele


def _structure(repo_path: str) -> dict:
    """目录静态扫描：与 analyze_zip 相同的标记谓词与"有效源码"口径。"""
    from app.services.progress.code_signals import inspect_code

    file_count = 0
    stats = {"source_files": 0, "analyzable": 0, "total_lines": 0}
    eligible: set[str] = set()
    model_paths: list[str] = []
    nonempty_deploy: list[str] = []
    tree: list[str] = []
    truncated = False
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d != ".git" and d.lower() not in EXCLUDED]
        for name in files:
            abs_path = os.path.join(root, name)
            rel = os.path.relpath(abs_path, repo_path).replace("\\", "/")
            file_count += 1
            if file_count > MAX_SCAN_FILES:
                truncated = True
                break
            if len(tree) < MAX_TREE:
                tree.append(rel)
            # 与ZIP轨一致：部署文件名和源码后缀按小写判断，"Dockerfile"等不能漏检。
            lower = PurePosixPath(rel.lower())
            deploy = lower.name in DEPLOY_NAMES
            suffix = lower.suffix
            if suffix not in SOURCE_SUFFIXES and not deploy:
                continue
            try:
                content = Path(abs_path).read_text(encoding="utf-8-sig")
                if "\x00" in content:
                    raise UnicodeError
            except (UnicodeError, OSError):
                continue
            if deploy:
                if any(line.strip() and not line.lstrip().startswith("#") for line in content.splitlines()):
                    nonempty_deploy.append(rel)
                continue
            if not content.strip():
                continue
            stats["source_files"] += 1
            stats["total_lines"] += len(content.splitlines())
            signal = inspect_code(rel, content)
            if signal["has_implementation"] and signal["syntax_status"] not in {"parse_error", "incomplete"}:
                stats["analyzable"] += 1
                eligible.add(rel)
                if signal["ml_structure"]:
                    model_paths.append(rel)
        if truncated:
            break
    lower_tree = [p.lower() for p in tree]
    predicates = {
        "api": lambda p: bool(set(PurePosixPath(p).parts) & API_PARTS),
        "model": lambda p: bool(set(PurePosixPath(p).parts) & MODEL_PARTS),
        "test": is_test_path,
        "deploy": lambda p: PurePosixPath(p).name in DEPLOY_NAMES,
        "design": lambda p: bool(set(PurePosixPath(p).parts) & DESIGN_PARTS),
    }
    markers = {"api": False, "model": False, "test": False, "deploy": bool(nonempty_deploy), "design": False}
    marker_paths = {key: sorted(p for p in tree if predicates[key](p.lower()))[:20] for key, predicate in predicates.items()}
    marker_paths["deploy"] = sorted(set(nonempty_deploy))[:20]
    for key in ("api", "model", "test"):
        marker_paths[key] = sorted(p for p in eligible if predicates[key](p.lower()))[:20]
        markers[key] = bool(marker_paths[key])
    markers["design"] = any(predicates["design"](p) for p in lower_tree)
    if model_paths:
        markers["model"] = True
        marker_paths["model"] = sorted(set(marker_paths["model"] + model_paths))[:20]
    marker_paths["source"] = sorted(eligible)[:20]
    return {"file_count": file_count, "tree": sorted(tree)[:MAX_TREE], "tree_truncated": truncated,
            "markers": markers, "marker_paths": marker_paths, **stats}


def collect_repo_features(repo_url: str) -> dict:
    """克隆公开仓库，返回与 analyze_zip 同构的特征字典 + commit 活跃度。

    失败抛 RuntimeError（克隆/git 命令失败）或 ValueError（URL 非法）。
    """
    repo_url = validate_repo_url(repo_url)
    ensure_git_executable()
    workdir = tempfile.mkdtemp(prefix="zd_repo_")
    repo_path = os.path.join(workdir, "repo")
    try:
        _clone(repo_url, repo_path)
        commits_7d, recent_commits = _commit_stats(repo_path)
        loc_add, loc_del = _numstat(repo_path)
        structure = _structure(repo_path)
        return {
            "feature_version": GIT_FEATURE_VERSION,
            "file_count": structure["file_count"],
            "source_files": structure["source_files"],
            "analyzable_source_files": structure["analyzable"],
            "total_source_lines": structure["total_lines"],
            "markers": structure["markers"],
            "marker_paths": structure["marker_paths"],
            "tree": structure["tree"],
            "tree_truncated": structure["tree_truncated"],
            "commits_7d": commits_7d,
            "loc_add": loc_add,
            "loc_del": loc_del,
            "recent_commits": recent_commits,
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
