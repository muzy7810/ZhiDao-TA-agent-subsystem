"""PostgreSQL真实竞争测试。仅允许名称以_adversarial结尾的空测试库。"""
import asyncio
import io
import json
import os
import sys
import tempfile
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy.engine import make_url

url = os.environ.get('ADVERSARIAL_PG_URL', '')
if not url or not (make_url(url).database or '').endswith('_adversarial'):
    sys.exit('设置ADVERSARIAL_PG_URL为专用的*_adversarial空库；禁止使用开发/生产库')
folder = Path(tempfile.mkdtemp(prefix='zd_concurrent_'))
os.environ.update(DATABASE_URL=url, DEEPSEEK_API_KEY='', LLM_LOCAL='false', SCHEDULER_ENABLED='false',
                  SOURCE_ARCHIVE_DIR=str(folder / 'archives'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import inspect  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    ChatMessage,
    ChatSession,
    ChatTurnReceipt,
    Notification,
    NotificationRead,
    PlanTask,
    ProgressSnapshot,
    RiskRecord,
    SourceArchive,
    Team,
    User,
)
from app.seeds.seed import seed  # noqa: E402
from app.services.progress.job import analyze_and_snapshot  # noqa: E402

if inspect(engine).get_table_names():
    sys.exit('测试库非空，停止；未改动数据')
Base.metadata.create_all(engine)
with SessionLocal() as db:
    seed(db)
    db.query(User).update({'must_change_password': False})
    db.commit()
c = TestClient(app, raise_server_exceptions=False)
count = 0


def check(label, value):
    global count
    assert value, label
    count += 1
    print('PASS', label, flush=True)


def login(name, password):
    r = c.post('/api/v1/auth/login', json={'username': name, 'password': password})
    assert r.status_code == 200, r.text
    return {'Authorization': 'Bearer ' + r.json()['access_token']}


def compete(action, workers=4):
    gate = threading.Barrier(workers)
    def run(i):
        gate.wait(timeout=20)
        return action(i)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(run, range(workers)))


leader = login('stu101', 'Stu@1234')
member = login('stu102', 'Stu@1234')
ta = login('ta001', 'Ta@123456')
message = {'title': 'isolated race', 'content': 'synthetic concurrency acceptance', 'request_key': str(uuid4())}
responses = compete(lambda _: c.post('/api/v1/teams/1/notify', headers=ta, json=message))
check('并发重试均成功', all(r.status_code == 201 for r in responses))
check('并发重试同一消息ID', len({r.json()['id'] for r in responses}) == 1)
with SessionLocal() as db:
    check('只写一份正文和三个收件记录', db.query(Notification).count() == 1 and db.query(NotificationRead).count() == 3)
notification_id = responses[0].json()['id']
responses = compete(lambda _: c.patch(f'/api/v1/notifications/{notification_id}/read', headers=leader))
check('并发标已读无500', all(r.status_code == 200 for r in responses))
check('所有已读响应保留同一初次时间', len({r.json()['read_at'] for r in responses}) == 1)

stream = io.BytesIO()
with zipfile.ZipFile(stream, 'w') as z:
    z.writestr('model.py', 'def predict(x): return x * 2')
archive = stream.getvalue()
responses = compete(lambda _: c.post('/api/v1/progress/1/archives', headers=leader, files={'file': ('race.zip', archive)}))
check('同组竞争上传仅成功或明确冲突', all(r.status_code in (201, 409) for r in responses) and any(r.status_code == 201 for r in responses))
with SessionLocal() as db:
    check('并发相同源码只保留一个版本', db.query(SourceArchive).count() == 1)


assessment_key = str(uuid4())
assessment_body = {"source": "zip", "request_key": assessment_key}
responses = compete(lambda _: c.post('/api/v1/progress/1/refresh', headers=leader, json=assessment_body))
check("PG 评估并发只成功或明确繁忙", all(r.status_code in (200, 409) for r in responses)
      and any(r.status_code == 200 for r in responses))
replayed = c.post('/api/v1/progress/1/refresh', headers=leader, json=assessment_body)
check("PG 评估重试复用同一快照", replayed.status_code == 200 and
      {r.json()['id'] for r in responses if r.status_code == 200} == {replayed.json()['id']})
with SessionLocal() as db:
    check("PG 评估并发只写一份持久快照", db.query(ProgressSnapshot).filter_by(request_key=assessment_key).count() == 1)
mine = c.get('/api/v1/progress/1', headers=leader, params={'request_key': assessment_key})
other = c.get('/api/v1/progress/1', headers=member, params={'request_key': assessment_key})
check("PG 回执仅发起者可以对账", mine.json()["requested_snapshot"]["id"] == replayed.json()["id"]
      and other.json()["requested_snapshot"] is None)


async def no_model(*args, **kwargs):
    raise ValueError('offline test')


def daily(_):
    with SessionLocal() as db:
        try:
            snapshot = asyncio.run(analyze_and_snapshot(db, db.get(Team, 1), trigger='scheduled', chat=no_model))
            return snapshot.id
        except OperationalError:
            db.rollback()
            return 'busy'


results = compete(daily)
check('同日并发快照有一个成功且其余复用或冲突', any(isinstance(r, int) for r in results) and all(isinstance(r, int) or r == 'busy' for r in results))
with SessionLocal() as db:
    check('每日快照数据库只保存一份', db.query(ProgressSnapshot).filter(ProgressSnapshot.scheduled_day.is_not(None)).count() == 1)
responses = compete(lambda _: c.post('/api/v1/risks/scan', headers=ta, json={'team_id': 1}))
check('并发风险扫描无500', all(r.status_code == 200 for r in responses))
with SessionLocal() as db:
    risks = db.query(RiskRecord).all()
    check('并发风险按类型唯一', bool(risks) and len(risks) == len({(r.team_id, r.risk_type) for r in risks}))

proposal = c.post('/api/v1/plan/tasks', headers=member, json={'title': 'approved-once', 'milestone': 'race', 'description': 'race guard'})
check('组员只产生申请', proposal.status_code == 200 and proposal.json()['pending'])
request_id = proposal.json()['request_id']
responses = compete(lambda _: c.post(f'/api/v1/plan/requests/{request_id}/review', headers=leader, json={'decision': 'approved'}))
check('并发审批结果一致', all(r.status_code == 200 and r.json()['status'] == 'approved' for r in responses))
with SessionLocal() as db:
    check('并发审批只新增一个任务', db.query(PlanTask).filter_by(title='approved-once').count() == 1)



task = next(task for task in c.get('/api/v1/plan', headers=leader).json()['current']['tasks']
            if task['title'] == 'approved-once')
task_url = f"/api/v1/plan/tasks/{task['id']}"
responses = compete(lambda i: c.patch(task_url,
    headers={**(leader if i == 0 else member), 'X-Task-Revision': task['revision']},
    json={'title': f'concurrent title {i}'}), workers=2)
check('同版竞争编辑只有一个成功，旧编辑明确冲突', sorted(r.status_code for r in responses) == [200, 409])
winning_task = next(r.json() for r in responses if r.status_code == 200)
with SessionLocal() as db:
    check('并发任务只保留成功的编辑', db.get(PlanTask, task['id']).title == winning_task['title'])
check('批量编辑的旧版本整体拒绝', c.post('/api/v1/plan/tasks/bulk', headers=leader, json={
    'action': 'edit', 'task_ids': [task['id']], 'patch': {'status': 'done'},
    'revisions': {str(task['id']): task['revision']},
}).status_code == 409)
with SessionLocal() as db:
    check('批量冲突没有改变任务状态', db.get(PlanTask, task['id']).status == task['status'])
# Both simulated workers miss the receipt before the model returns.
# Disable the process-local claim only for this fixture to exercise the DB guarantee.
@contextmanager
def other_worker(_):
    yield True


model_ready = threading.Barrier(2)


async def synthetic_stream(*args, **kwargs):
    model_ready.wait(timeout=15)
    yield "synthetic reply to one logical chat turn"


chat_key = str(uuid4())
chat_body = {"message": "concurrent receipt after stream disconnect", "role_code": "backend", "request_key": chat_key}
with patch("app.api.agents.claim_turn", other_worker), patch("app.services.agent_runtime.stream_chat", synthetic_stream):
    chat_responses = compete(lambda _: c.post("/api/v1/agent/chat", headers=leader, json=chat_body), workers=2)
check("PG 并发对话均返回成功终态", all(
    r.status_code == 200 and "event: done" in r.text and "event: error" not in r.text for r in chat_responses))
done = [json.loads(r.text.split("event: done\ndata: ", 1)[1].strip()) for r in chat_responses]
check("PG 并发对话复用唯一会话", done[0]["session_id"] == done[1]["session_id"] and
      sum(bool(item.get("replayed")) for item in done) == 1)
with SessionLocal() as db:
    check("PG 并发对话只保存一轮且无孤儿会话", db.query(ChatTurnReceipt).filter_by(request_key=chat_key).count() == 1 and
          db.query(ChatSession).filter_by(title=chat_body["message"][:30]).count() == 1 and
          db.query(ChatMessage).filter_by(session_id=done[0]["session_id"]).count() == 2)

responses = compete(lambda i: c.post('/api/v1/auth/change-password', headers=leader,
    json={'old_password': 'Stu@1234', 'new_password': f'RaceNew@{i}234567'}), workers=2)
check('并发改密只有一个成功', sum(r.status_code == 200 for r in responses) == 1)
check('另一个请求拒绝且无500', all(r.status_code in (200, 400, 401) for r in responses))
check('并发改密后旧凭证失效', c.get('/api/v1/teams/my', headers=leader).status_code == 401)
winner = next(r.json()['access_token'] for r in responses if r.status_code == 200)
check('唯一成功的新凭证可用', c.get('/api/v1/teams/my', headers={'Authorization': 'Bearer ' + winner}).status_code == 200)
print(f'RESULT: {count} passed')
