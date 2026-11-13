"""Git 仓库特征提取：近 7 天 commit 活跃度 + 与 ZIP 同构的静态结构证据。

仅依赖本地 git 可执行文件（subprocess）；分析在临时浅克隆中完成，用完即删。
当前仅支持公开仓库（https）；ZHIDAO_GIT_PROXY 环境变量可为克隆配置 HTTP 代理。
"""
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path, PurePosixPath
from threading import BoundedSemaphore

from app.services.progress.source import EXCLUDED, SOURCE_SUFFIXES, is_test_path

GIT_FEATURE_VERSION = "git-static-v1"
API_PARTS = {"api", "apis", "routes", "controllers"}
MODEL_PARTS = {"model", "models", "algorithm", "algorithms"}
DESIGN_PARTS = {"docs", "design"}
DEPLOY_NAMES = {"dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}
MAX_SCAN_FILES = 5000
MAX_TREE = 400

MAX_REPO_BYTES = 64 * 1024 * 1024
MAX_BLOB_BYTES = 10 * 1024 * 1024
MAX_OUTPUT_BYTES = 4 * 1024 * 1024
_CLONE_SLOTS = BoundedSemaphore(2)
_GITHUB_REPO = re.compile(r"https://github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9_.-]{1,100})/?", re.IGNORECASE)


def validate_repo_url(url: str) -> str:
    """所有运行环境只接受 GitHub 公共仓库入口；不透传用户提供的主机、端口或参数。"""
    match = _GITHUB_REPO.fullmatch((url or "").strip())
    if not match or match[2] in {".", ".."} or match[2].removesuffix(".git") in {"", ".", ".."}:
        raise ValueError("请输入 https://github.com/组织或账号/仓库 格式的公开仓库地址")
    return f"https://github.com/{match[1]}/{match[2]}"


def _git_exe() -> str:
    exe = shutil.which("git")
    if not exe:
        raise RuntimeError("服务端未安装 Git，请联系管理员或使用 ZIP")
    return exe


def _git_env(*, fixture=False) -> dict:
    env = {key: os.environ[key] for key in ("PATH", "SystemRoot", "WINDIR", "TEMP", "TMP", "TMPDIR")
           if key in os.environ}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_ALLOW_PROTOCOL="file" if fixture else "https", GIT_LFS_SKIP_SMUDGE="1")
    return env


def _disk_bytes(path: Path) -> int:
    size = 0
    for item in path.rglob("*"):
        try:
            if item.is_file() and not item.is_symlink():
                size += item.stat().st_size
        except FileNotFoundError:
            continue  # pack 下载过程中临时文件可能被重命名
    return size


def _stop_tree(proc):
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=False)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if proc.poll() is None:
        proc.kill()


def _git(args, *, repo_path, timeout=15, watch_disk=False, fixture=False):
    # 不继承 Git 配置、凭证、URL 重写、代理环境或用户 hooks。只读 HTTPS；不跟重定向。
    config = ["-c", "http.followRedirects=false", "-c", "http.sslVerify=true",
              "-c", "credential.helper=", "-c", f"core.hooksPath={os.devnull}",
              "-c", "core.symlinks=false", "-c", "fetch.recurseSubmodules=false"]
    proxy = os.getenv("ZHIDAO_GIT_PROXY", "").strip()
    if proxy and not fixture:
        config += ["-c", f"http.proxy={proxy}"]
    launch = {"start_new_session": True} if os.name != "nt" else {}
    with tempfile.TemporaryFile() as out, subprocess.Popen(
        [_git_exe(), *config, *args], env=_git_env(fixture=fixture), stdout=out,
        stderr=subprocess.DEVNULL, **launch,
    ) as proc:
        deadline = time.monotonic() + timeout
        try:
            while True:
                rc = proc.poll()
                if os.fstat(out.fileno()).st_size > MAX_OUTPUT_BYTES:
                    raise RuntimeError("Git 分析输出超过限制，请改用 ZIP")
                if watch_disk and _disk_bytes(Path(repo_path) / ".git") > MAX_REPO_BYTES:
                    raise RuntimeError("Git 仓库超过大小限制，请改用 ZIP")
                if rc is not None:
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError("Git 仓库读取超时，请稍后重试或改用 ZIP")
                time.sleep(0.15)
        finally:
            if proc.poll() is None:
                _stop_tree(proc)
        if rc != 0:
            raise RuntimeError("无法读取 GitHub 仓库，请确认仓库公开且地址有效，或使用 ZIP")
        out.seek(0)
        return out.read(MAX_OUTPUT_BYTES + 1).decode("utf-8", errors="replace")


def _run_git(repo_path: str, *args: str) -> str:
    return _git(["-C", repo_path, *args], repo_path=repo_path)


def _clone(repo_url: str, repo_path: str, *, fixture=False) -> None:
    # fixture 只由测试显式调用；请求、应用环境配置都不能启用。
    _git(["clone", "--template=", "--no-checkout", "--no-tags", "--depth", "200", "--single-branch",
          "--", repo_url, repo_path], repo_path=repo_path, timeout=45, watch_disk=True, fixture=fixture)


def _checkout(repo_path):
    tree = _run_git(repo_path, "ls-tree", "-r", "-l", "-z", "HEAD")
    total, count = 0, 0
    for line in tree.split("\0"):
        if not line:
            continue
        count += 1
        header, _, _ = line.partition("\t")
        mode, kind, _, size = header.split()
        if mode == "120000":
            raise RuntimeError("Git 仓库含符号链接，请提交不含链接的源码 ZIP")
        if kind != "blob":
            continue
        size = int(size)
        total += size
        if count > MAX_SCAN_FILES or size > MAX_BLOB_BYTES or total > MAX_REPO_BYTES:
            raise RuntimeError("Git 仓库文件超出分析限制，请改用 ZIP")
    if count > MAX_SCAN_FILES:
        raise RuntimeError("Git 仓库文件数量超出分析限制，请改用 ZIP")
    _run_git(repo_path, "checkout", "--detach", "HEAD")


def _commit_stats(repo_path: str) -> tuple[int, list[str]]:
    out = _run_git(repo_path, "log", "--since=7.days", "--pretty=format:%h")
    subjects = [s for s in out.splitlines() if s.strip()]
    oneline = _run_git(repo_path, "log", "--pretty=format:%s (%ad)", "--date=short", "-10")
    return len(subjects), [s[:160] for s in oneline.splitlines()]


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
    code_evidence: list[dict] = []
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
            if Path(abs_path).is_symlink() or (suffix not in SOURCE_SUFFIXES and not deploy):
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
            if len(code_evidence) < 12:
                code_evidence.append(signal)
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
            "markers": markers, "marker_paths": marker_paths, "code_evidence": code_evidence, **stats}


def collect_repo_features(repo_url: str) -> dict:
    """克隆公开仓库，返回与 analyze_zip 同构的特征字典 + commit 活跃度。

    失败抛 RuntimeError（克隆/git 命令失败）或 ValueError（URL 非法）。
    """
    repo_url = validate_repo_url(repo_url)
    if not _CLONE_SLOTS.acquire(blocking=False):
        raise RuntimeError("Git 分析繁忙，请稍后重试")
    workdir = None
    try:
        workdir = tempfile.mkdtemp(prefix="zd_repo_")
        repo_path = os.path.join(workdir, "repo")
        _clone(repo_url, repo_path)
        _checkout(repo_path)
        git_tree = _run_git(repo_path, "rev-parse", "HEAD^{tree}").strip()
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
            "code_evidence": structure["code_evidence"],
            "commits_7d": commits_7d,
            "loc_add": loc_add,
            "loc_del": loc_del,
            "recent_commits": recent_commits,
            "git_tree": git_tree,
        }
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("Git 分析未完成，请稍后重试或改用 ZIP") from None
    finally:
        if workdir is not None:
            shutil.rmtree(workdir, ignore_errors=True)
        _CLONE_SLOTS.release()
