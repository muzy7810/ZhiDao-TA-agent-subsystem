"""Build a fresh AI26 course demo and serve it on this computer only."""

import argparse
import os
import secrets
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new data directory outside the checkout")
    parser.add_argument("--port", type=int, default=5189)
    parser.add_argument(
        "--resume", action="store_true", help="keep the previously initialized demo"
    )
    parser.add_argument(
        "--live-model", action="store_true", help="enable your local OpenAI-compatible server"
    )
    args = parser.parse_args()
    api_dir = Path(__file__).resolve().parents[1]
    checkout = api_dir.parent
    dest = args.directory.resolve()
    db = dest / "course.db"
    ready = dest / ".ai26-initialized"
    if dest == checkout or checkout in dest.parents or dest in checkout.parents:
        parser.error("Choose a dedicated data directory outside the checkout.")
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535.")
    if not (checkout / "web/dist/index.html").is_file():
        parser.error("Run npm ci and npm run build in web/ first.")
    if args.resume:
        if not ready.is_file() or not db.is_file() or not (dest / "archives").is_dir():
            parser.error("This directory does not contain a complete demo.")
    else:
        dest.mkdir(mode=0o700, parents=True, exist_ok=False)
        (dest / "archives").mkdir()
    os.environ.update(
        APP_ENV="test",
        DEMO_LOGIN_ENABLED="true",
        DATABASE_URL="sqlite:///" + db.as_posix(),
        SOURCE_ARCHIVE_DIR=str(dest / "archives"),
        WEB_DIST_DIR=str(checkout / "web/dist"),
        SECRET_KEY=secrets.token_urlsafe(40),
        SCHEDULER_ENABLED="false",
        LLM_LOCAL="true" if args.live_model else "false",
        DEEPSEEK_BASE_URL=os.getenv("ZHIDAO_DEMO_MODEL_BASE_URL", "http://127.0.0.1:9002/v1"),
        DEEPSEEK_MODEL=os.getenv("ZHIDAO_DEMO_MODEL_NAME", "Qwen3-8B"),
        DEEPSEEK_API_KEY=os.getenv("ZHIDAO_DEMO_MODEL_KEY", "sk-anything")
        if args.live_model
        else "",
    )
    if args.live_model:
        from urllib.parse import urlsplit

        model_url = urlsplit(os.environ["DEEPSEEK_BASE_URL"])
        if model_url.scheme not in {"http", "https"} or model_url.hostname not in {
            "127.0.0.1",
            "::1",
        }:
            parser.error("The model endpoint must be on loopback.")
    sys.path.insert(0, str(api_dir))

    import uvicorn
    from alembic.config import Config
    from fastapi.testclient import TestClient
    from local_course_data import populate

    from alembic import command
    from app.database import SessionLocal
    from app.models import User
    from app.seeds.seed import seed
    from z3_app import app

    if not args.resume:
        config = Config(str(api_dir / "alembic.ini"))
        config.set_main_option("script_location", str(api_dir / "alembic"))
        command.upgrade(config, "head")
        with SessionLocal() as session:
            seed(session)
            session.query(User).filter_by(username="admin").update(
                {User.must_change_password: False}
            )
            session.commit()
        # Initialization calls the same API in-process. It cannot connect to another deployment.
        # Keep bootstrap offline even when the subsequent web session uses a live model.
        from app.config import settings

        local = settings.LLM_LOCAL
        key = settings.DEEPSEEK_API_KEY
        settings.LLM_LOCAL, settings.DEEPSEEK_API_KEY = False, ""
        try:
            with TestClient(app, client=("127.0.0.1", 12345)) as client:
                populate(dest, client)
        finally:
            settings.LLM_LOCAL, settings.DEEPSEEK_API_KEY = local, key
        ready.touch()

    print(f"Open http://127.0.0.1:{args.port}/login", flush=True)
    print(f"AI26 student logins are local only: {dest / 'student-credentials.json'}", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
