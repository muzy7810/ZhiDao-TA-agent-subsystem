"""Copy and launch the existing demo on loopback with independent credentials."""
import argparse
import json
import os
import secrets
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path, help="directory containing dev.db and archives")
parser.add_argument("copy", type=Path, help="new directory outside source and repository")
parser.add_argument("--port", type=int, default=18250)
parser.add_argument("--resume", action="store_true", help="reuse this prepared copy after stopping it")
parser.add_argument(
    "--live-model",
    action="store_true",
    help="use the loopback Qwen-compatible endpoint instead of disabling model calls",
)
args = parser.parse_args()
source, dest = args.source.resolve(), args.copy.resolve()
root = Path(__file__).resolve().parents[1]
if (dest == source or source in dest.parents or dest in source.parents or dest == root.parent
        or root.parent in dest.parents):
    sys.exit("Choose a separate directory outside the source and checkout.")
db_file = dest / "demo.db"
credentials = dest / "local-credentials.json"
if args.resume:
    if not credentials.is_file() or not db_file.is_file() or not (dest / "archives").is_dir():
        sys.exit("The isolated demo copy is incomplete.")
    login = json.loads(credentials.read_text(encoding="utf-8"))
else:
    archive_dir = source / "archives"
    if not (source / "dev.db").is_file() or not archive_dir.is_dir():
        sys.exit("Existing demo database or archives are missing.")
    if archive_dir.is_symlink() or any(p.is_symlink() for p in archive_dir.rglob("*")):
        sys.exit("The demo archive directory contains symbolic links.")
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    with closing(sqlite3.connect((source / "dev.db").as_uri() + "?mode=ro", uri=True)) as original:
        with closing(sqlite3.connect(db_file)) as copied:
            original.backup(copied)
    shutil.copytree(archive_dir, dest / "archives")
    login = {"password": secrets.token_urlsafe(18), "signing_key": secrets.token_urlsafe(40)}

model_settings = {
    "LLM_LOCAL": "true" if args.live_model else "false",
    "DEEPSEEK_API_KEY": os.getenv(
        "ZHIDAO_DEMO_MODEL_KEY", "sk-anything" if args.live_model else ""
    ),
    "DEEPSEEK_BASE_URL": os.getenv(
        "ZHIDAO_DEMO_MODEL_BASE_URL",
        "http://127.0.0.1:9002/v1" if args.live_model else "https://api.deepseek.com",
    ),
    "DEEPSEEK_MODEL": os.getenv(
        "ZHIDAO_DEMO_MODEL_NAME", "Qwen3-8B" if args.live_model else "deepseek-chat"
    ),
}
os.environ.update(
    {
        "APP_ENV": "test",
        "DATABASE_URL": "sqlite:///" + db_file.as_posix(),
        "SOURCE_ARCHIVE_DIR": str(dest / "archives"),
        "SCHEDULER_ENABLED": "false",
        "SECRET_KEY": login["signing_key"],
        "DEMO_LOGIN_ENABLED": "true",
        **model_settings,
    }
)
sys.path.insert(0, str(root))

import uvicorn  # noqa: E402
from alembic.config import Config  # noqa: E402

from alembic import command  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402

if not args.resume:
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "head")
    with SessionLocal() as session:
        session.query(User).update({User.password_hash: hash_password(login["password"]),
                                   User.must_change_password: False, User.auth_version: User.auth_version + 1})
        session.commit()
    with os.fdopen(os.open(credentials, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   "w", encoding="utf-8") as handle:
        json.dump(login, handle)
print(f"Local credentials: {credentials}. Do not share this file.", flush=True)
print(
    f"Model mode: local={model_settings['LLM_LOCAL']}, "
    f"model={model_settings['DEEPSEEK_MODEL']}",
    flush=True,
)
uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
