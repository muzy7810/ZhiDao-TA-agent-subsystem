"""一次性导入SQLite预览备份。仅允许目标业务库为空，不覆盖既有数据。"""
import argparse
import hashlib
import shutil
import sys
from pathlib import Path

from sqlalchemy import create_engine, func, select, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic.config import Config  # noqa: E402

from alembic import command  # noqa: E402
from app.config import settings  # noqa: E402
from app.database import Base  # noqa: E402
from app.models import SourceArchive  # noqa: E402,F401 (register all models)


def transfer(source_path, archive_dir, target_engine, destination):
    source_path, archive_dir, destination = map(Path, (source_path, archive_dir, destination))
    if not source_path.is_file():
        raise ValueError("SQLite备份不存在")
    source = create_engine("sqlite:///" + source_path.resolve().as_posix())
    copied = []
    counts = {}
    try:
        with source.connect() as src, target_engine.begin() as dst:
            tables = Base.metadata.sorted_tables
            if any(dst.scalar(select(func.count()).select_from(t)) for t in tables):
                raise ValueError("目标数据库已有业务数据，已停止导入；不会覆盖或清空")
            destination.mkdir(parents=True, exist_ok=True)
            for row in src.execute(select(SourceArchive.__table__)).mappings():
                key = row["storage_key"]
                if not key or Path(key).name != key or "/" in key or "\\" in key or key in {".", ".."}:
                    raise ValueError("归档文件名不安全")
                original, target = archive_dir / key, destination / key
                if not original.is_file() or hashlib.sha256(original.read_bytes()).hexdigest() != row["sha256"]:
                    raise ValueError("归档缺失或SHA-256不一致，导入已停止")
                if target.exists():
                    if hashlib.sha256(target.read_bytes()).hexdigest() != row["sha256"]:
                        raise ValueError("目标已有不同内容的同名归档")
                else:
                    with original.open("rb") as inp, target.open("xb") as out:
                        copied.append(target)
                        shutil.copyfileobj(inp, out)
            for table in tables:
                rows = [dict(row) for row in src.execute(select(table)).mappings()]
                if rows:
                    dst.execute(table.insert(), rows)
                counts[table.name] = len(rows)
                if target_engine.dialect.name == "postgresql" and "id" in table.c:
                    maximum = dst.scalar(select(func.max(table.c.id)))
                    # Names are trusted ORM metadata; values remain bound parameters.
                    qualified = '"' + table.name.replace('"', '""') + '"'
                    sequence = dst.scalar(text("SELECT pg_get_serial_sequence(:name, 'id')"), {"name": qualified})
                    if sequence:
                        dst.execute(text("SELECT setval(CAST(:seq AS regclass), :value, :used)"),
                                    {"seq": sequence, "value": maximum or 1, "used": maximum is not None})
        return counts
    except Exception:
        for path in copied:
            path.unlink(missing_ok=True)
        raise
    finally:
        source.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--archives", required=True)
    args = parser.parse_args()
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    engine = create_engine(settings.DATABASE_URL)
    try:
        counts = transfer(args.source, args.archives, engine, settings.SOURCE_ARCHIVE_DIR)
        print("导入完成：", sum(counts.values()), "条业务记录；归档哈希已核对。")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
