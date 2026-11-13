"""Loopback-only Playwright fixture with an isolated database and deterministic model."""
import argparse
import asyncio
import io
import json
import os
import secrets
import sys
import tempfile
import zipfile
from pathlib import Path

import uvicorn
from alembic.config import Config
from fastapi import Request, Response
from fastapi.responses import StreamingResponse
from openpyxl import Workbook

from alembic import command

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=18099)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))

with tempfile.TemporaryDirectory(prefix="zd_browser_") as scratch:
    os.environ.update(APP_ENV="test", DATABASE_URL="sqlite:///" + (Path(scratch) / "test.db").as_posix(),
                      SOURCE_ARCHIVE_DIR=str(Path(scratch) / "archives"), SCHEDULER_ENABLED="false",
                      SECRET_KEY="browser-fixture-only-fixed-signing-key",
                      DEMO_LOGIN_ENABLED="true",
                      LLM_LOCAL="true", DEEPSEEK_API_KEY="",
                      DEEPSEEK_BASE_URL=f"http://127.0.0.1:{args.port}/__fixture")

    from app.core.security import hash_password  # noqa: E402
    from app.database import SessionLocal, engine  # noqa: E402
    from app.main import app  # noqa: E402
    from app.models import User  # noqa: E402
    from app.seeds.seed import seed  # noqa: E402

    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "head")
    with SessionLocal() as db:
        seed(db)
        db.query(User).filter_by(username="admin").update({User.must_change_password: False})
        db.add(User(username="r4-admin", real_name="隔离导入管理员", role="admin",
                    password_hash=hash_password("TestOnly-Admin!123"), must_change_password=False))
        first_login_password = secrets.token_urlsafe(24)
        db.add(User(username="first-login", real_name="首次登录体验", role="student",
                    password_hash=hash_password(first_login_password), must_change_password=True))
        db.commit()

    @app.post("/__fixture/chat/completions", include_in_schema=False)
    async def model(request: Request):
        body = await request.json()
        if not body.get("stream"):
            content = body["messages"][-1]["content"]
            if "alignment" in body["messages"][0]["content"] and "隔离借阅项目" in content:
                result = {"stage": "开发", "progress": 30, "alignment": "mismatch",
                          "reason": "静态证据是健康检查函数，任务书要求借阅流程。", "next_steps": []}
                return {"choices": [{"message": {"content": json.dumps(result, ensure_ascii=False)}}]}
            # Invalid semantic output exercises the application's explicit rule/taskbook fallback.
            return {"choices": [{"message": {"content": "{}"}}]}
        question = body["messages"][-1]["content"]

        async def generate():
            if "停止夹具" in question:
                yield 'data: {"choices":[{"delta":{"content":"这是暂存预览"}}]}\n\n'
                await asyncio.sleep(15)
            if "失败夹具" in question:
                yield 'data: {"choices":[{"delta":{"content":"不应保存的片段"}}]}\n\n'
                return
            yield 'data: {"choices":[{"delta":{"content":"浏览器夹具回复：请核对测试证据。"}}]}\n\n'
            yield 'data: {"choices":[{"finish_reason":"stop"}]}\n\n'
            yield "data: [DONE]\n\n"

        return StreamingResponse(generate(), media_type="text/event-stream")

    @app.get("/__fixture/source.zip", include_in_schema=False)
    def source():
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("api/main.py", "def health():\n    return {'status': 'ok'}\n")
        return Response(buffer.getvalue(), media_type="application/zip")

    @app.get("/__fixture/first-login", include_in_schema=False)
    def first_login():
        return {"username": "first-login", "password": first_login_password}

    @app.get("/__fixture/accounts.xlsx", include_in_schema=False)
    def accounts(invalid: bool = False):
        book = Workbook()
        book.active.append(["账号", "姓名", "角色", "初始密码"])
        book.active.append(["r4-import-student", "隔离导入学生", "student", "TestOnly-Import!123"])
        if invalid:
            book.active.append(["r4-invalid", "隔离错误行", "unknown", "TestOnly-Import!123"])
        buffer = io.BytesIO()
        book.save(buffer)
        return Response(buffer.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    @app.get("/__fixture/teams.xlsx", include_in_schema=False)
    def teams():
        book = Workbook()
        book.active.append(["组号", "组名", "学号", "姓名", "是否组长", "助教工号"])
        book.active.append(["G88", "浏览器编组课题", "browser88", "隔离浏览器学生", "是", "ta001"])
        book.active.append(["", "无效行", "", "", "", ""])
        buffer = io.BytesIO()
        book.save(buffer)
        return Response(buffer.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    engine.dispose()
