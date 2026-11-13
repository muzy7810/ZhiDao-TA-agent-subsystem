"""PostgreSQL迁移验收，只操作随机临时schema，保留目标库既有schema与数据。"""
import os
import subprocess
import sys
import uuid
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

ROOT = Path(__file__).resolve().parents[1]
url = make_url(os.environ["MIGRATION_TEST_URL"])
assert url.drivername.startswith("postgresql"), "仅适用于显式指定的PostgreSQL测试库"
admin_engine = create_engine(url)
checks = 0


def check(name, condition):
    global checks
    assert condition, name
    checks += 1
    print("PASS", name)


for baseline in ["0004", "0005", "0003", "0006", "0008", "0009", "0010"]:
    schema = "zd_migration_" + uuid.uuid4().hex
    assert schema.startswith("zd_migration_") and schema.isidentifier()
    scoped_url = url.update_query_dict({"options": "-csearch_path=" + schema})
    scoped = create_engine(scoped_url)
    with admin_engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    env = {**os.environ, "DATABASE_URL": scoped_url.render_as_string(hide_password=False), "DEEPSEEK_API_KEY": ""}

    def migrate(*args):
        r = subprocess.run([sys.executable, "-X", "utf8", "-m", "alembic", *args], cwd=ROOT,
                           env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            # Alembic errors do not need to expose a configured connection URL.
            print(r.stderr.replace(scoped_url.render_as_string(hide_password=False), "[test database]")[-3000:])
        check("PG " + baseline + " " + " ".join(args), r.returncode == 0)

    try:
        migrate("upgrade", "head")
        check("PG新库19表", len(inspect(scoped).get_table_names()) == 20)  # 含alembic_version
        migrate("downgrade", baseline)
        check("PG对话回执表符合目标版本", inspect(scoped).has_table("chat_turn_receipt") == (baseline == "0010"))
        check("PG回滚移除进度回执", "request_key" not in {c["name"] for c in inspect(scoped).get_columns("progress_snapshot")})
        with scoped.begin() as conn:
            conn.execute(text('INSERT INTO "user" (username,password_hash,real_name,role,status,must_change_password) '
                              "VALUES ('preserved','synthetic','迁移保留记录','student','active',false)"))
            if baseline in {"0009", "0010"}:
                conn.execute(text("INSERT INTO team (team_no,name) VALUES ('Glegacy','legacy course project')"))
                conn.execute(text('INSERT INTO chat_session (team_id,user_id,title,status) '
                                  'SELECT t.id,u.id,\'legacy chat\',\'active\' FROM team t CROSS JOIN "user" u '
                                  "WHERE t.team_no='Glegacy' AND u.username='preserved'"))
                conn.execute(text("INSERT INTO chat_message (session_id,sender,content) "
                                  "SELECT id,'user','legacy question' FROM chat_session WHERE title='legacy chat'"))
        migrate("upgrade", "head")
        with scoped.connect() as conn:
            if baseline in {"0009", "0010"}:
                check("PG 保留既有会话正文", conn.scalar(text(
                    "SELECT count(*) FROM chat_message WHERE content='legacy question'")) == 1)
            check("PG数据保留 " + baseline, conn.scalar(text('SELECT count(*) FROM "user" WHERE username=\'preserved\'')) == 1)
            check("PG唯一head " + baseline, conn.execute(text("SELECT version_num FROM alembic_version")).scalars().all() == ["0011"])
        check("PG列合并完整 " + baseline, {"auth_version", "username"} <= {c["name"] for c in inspect(scoped).get_columns("user")})
        check("PG进度工期完整 " + baseline, {"project_start_date", "project_total_days"} <= {c["name"] for c in inspect(scoped).get_columns("team")})
    finally:
        scoped.dispose()
        with admin_engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
admin_engine.dispose()
print(f"RESULT: {checks} passed")
