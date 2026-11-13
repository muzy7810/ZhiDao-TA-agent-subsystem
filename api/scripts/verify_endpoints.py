"""运行隔离套件并核对每个活跃OpenAPI接口至少一次成功响应；不记录请求正文或凭证。"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--report", required=True)
args = parser.parse_args()
root = Path(__file__).resolve().parents[2]
folder = Path(tempfile.mkdtemp(prefix="zd_api_coverage_"))
trace = folder / "coverage.jsonl"
(folder / "sitecustomize.py").write_text('''import json, os
from urllib.parse import urlsplit
from starlette.testclient import TestClient
from starlette.routing import compile_path
_request = TestClient.request
def request(self, method, url, *args, **kwargs):
    response = _request(self, method, url, *args, **kwargs)
    path = urlsplit(str(response.request.url)).path
    # Use public OpenAPI paths; newer FastAPI lazily includes child routers.
    for route_path, methods in self.app.openapi()["paths"].items():
        regex = compile_path(route_path)[0]
        if regex.fullmatch(path) and method.lower() in methods:
            with open(os.environ["API_TRACE_FILE"], "a", encoding="utf-8") as f:
                f.write(json.dumps({"method": method.upper(), "path": route_path, "status": response.status_code})+"\\n")
            break
    return response
TestClient.request = request
''', encoding="utf-8")
env = {**os.environ, "APP_ENV": "test", "SCHEDULER_ENABLED": "false", "LLM_LOCAL": "false",
       "SOURCE_ARCHIVE_DIR": str(folder / "archives"), "API_TRACE_FILE": str(trace), "PYTHONPATH": str(folder), "PYTHONIOENCODING": "utf-8"}
suites = ["smoke_api", "smoke_login_entry", "smoke_progress", "smoke_workflows", "smoke_roles", "smoke_guidance", "smoke_taskbooks", "smoke_adversarial", "smoke_chat_turns"]
for suite in suites:
    result = subprocess.run([sys.executable, "-X", "utf8", str(root / "api/scripts" / (suite + ".py"))],
                            cwd=root, env=env, capture_output=True, encoding="utf-8", errors="replace")
    (folder / (suite + ".log")).write_text(result.stdout + result.stderr, encoding="utf-8")
    print(suite, result.returncode, result.stdout.strip().splitlines()[-1] if result.stdout.strip() else "", flush=True)
    if result.returncode:
        print(result.stderr[-2000:])
        sys.exit(result.returncode)
os.environ["DATABASE_URL"] = "sqlite:///" + (folder / "unused.db").as_posix()
os.environ["SCHEDULER_ENABLED"] = "false"
sys.path.insert(0, str(root / "api"))
from app.main import app  # noqa: E402

observed = {}
for line in trace.read_text(encoding="utf-8").splitlines():
    row = json.loads(line)
    observed.setdefault((row["method"], row["path"]), set()).add(row["status"])
rows, missing = [], []
for path, methods in app.openapi()["paths"].items():
    for method, spec in methods.items():
        if method not in {"get", "post", "put", "patch", "delete"}:
            continue
        codes = sorted(observed.get((method.upper(), path), set()))
        deprecated = bool(spec.get("deprecated"))
        verified = any(200 <= code < 300 for code in codes)
        row = {"method": method.upper(), "path": path, "codes": codes, "deprecated": deprecated, "success_verified": verified}
        rows.append(row)
        if not deprecated and not verified:
            missing.append(row)
report = {"endpoints": rows, "active_count": sum(not r["deprecated"] for r in rows),
          "active_success_count": sum(not r["deprecated"] and r["success_verified"] for r in rows),
          "missing_success": missing, "logs": str(folder)}
Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: v for k, v in report.items() if k != "endpoints"}, ensure_ascii=False))
sys.exit(1 if missing else 0)
