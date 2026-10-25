"""Read-only external repository acceptance. No imports/execution of uploaded code.

Run manually with --repos CIFAR FINANCE NOTEBOOK --taskbooks CIFAR.md FINANCE.md
--report output.json [--live-model] [--self-repo repository]. Repositories must
already be downloaded; private attachments and third-party code never enter Git.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

parser = argparse.ArgumentParser()
parser.add_argument('--repos', nargs=3, required=True, type=Path)
parser.add_argument('--taskbooks', nargs=2, required=True, type=Path)
parser.add_argument('--self-repo', type=Path)
parser.add_argument('--live-model', action='store_true')
parser.add_argument('--report', required=True, type=Path)
args = parser.parse_args()
folder = Path(tempfile.mkdtemp(prefix='zd_student_audit_'))
os.environ.update(DATABASE_URL='sqlite:///' + (folder / 'test.db').as_posix(),
                  SOURCE_ARCHIVE_DIR=str(folder / 'archives'), SCHEDULER_ENABLED='false')
if not args.live_model:
    os.environ.update(DEEPSEEK_API_KEY='', LLM_LOCAL='false')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.seeds.seed import seed  # noqa: E402

if args.live_model and not (settings.DEEPSEEK_API_KEY or settings.LLM_LOCAL):
    sys.exit('真实模型未配置，停止；不将降级结果标记为真实模型结果')
Base.metadata.create_all(engine)
with SessionLocal() as db:
    seed(db)
    db.query(User).update({'must_change_password': False})
    db.commit()
c = TestClient(app)
report = {'real_model_requested': args.live_model, 'database': str(folder / 'test.db'),
          'archive_dir': str(folder / 'archives'), 'cases': [], 'checks': 0}


def check(label, value):
    assert value, label
    report['checks'] += 1
    print('PASS', label, flush=True)


def login(name, password):
    r = c.post('/api/v1/auth/login', json={'username': name, 'password': password})
    assert r.status_code == 200
    return {'Authorization': 'Bearer ' + r.json()['access_token']}


student = login('stu101', 'Stu@1234')
teacher = login('teacher001', 'Teacher@123')
ta = login('ta001', 'Ta@123456')
books = [p.read_bytes() for p in args.taskbooks]
cases = [(args.repos[0], 0, 'CIFAR课程源码'), (args.repos[1], 1, '金融NLP课程源码'),
         (args.repos[2], 0, 'GAN课程Notebook对照CIFAR分类任务：有意错配')]
if args.self_repo:
    cases.append((args.self_repo, 1, '智导完整源码对照金融任务：有意错配'))
snapshots = []
for index, (repo, book_index, label) in enumerate(cases):
    repo = repo.resolve()
    print('CASE', label, flush=True)
    revision = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
    remote = subprocess.check_output(['git', '-C', str(repo), 'remote', 'get-url', 'origin'], text=True).strip()
    archive = folder / f'student-{index}.zip'
    # git archive copies tracked input bytes only; it never executes repository code.
    subprocess.run(['git', '-C', str(repo), 'archive', '--format=zip', '--output=' + str(archive), revision], check=True)
    raw = archive.read_bytes()
    r = c.post('/api/v1/taskbooks/upload', headers=student,
               data={'title': args.taskbooks[book_index].stem, 'start_date': (date.today() - timedelta(days=10)).isoformat(), 'total_days': '35'},
               files={'file': ('taskbook.md', books[book_index])})
    check(label + '任务书全文导入', r.status_code == 200 and r.json()['content'] == books[book_index].decode('utf-8-sig').strip())
    book = r.json()
    r = c.post('/api/v1/plan/generate', headers=student, json={'task_book_id': book['id'], 'mode': 'taskbook'})
    check(label + '原文五周规划', r.status_code == 200 and len({t['milestone'] for t in r.json()['tasks']}) == 5)
    plan = r.json()
    r = c.post('/api/v1/progress/1/archives', headers=student, files={'file': (repo.name + '.zip', raw)})
    check(label + '完整Git源码ZIP接收', r.status_code == 201)
    source = r.json()
    check(label + '源码哈希相同', source['sha256'] == hashlib.sha256(raw).hexdigest())
    check(label + '有实际源码', source['source_files'] > 0)
    r = c.post('/api/v1/progress/1/refresh', headers=student)
    check(label + '评估快照成功', r.status_code == 200)
    snap = r.json()
    if args.live_model:
        check(label + '真实模型已参与', snap['metrics']['assessment_mode'] == 'llm')
    evidence = snap['metrics']['evidence']
    check(label + '证据关联本版任务书规划源码', evidence['archive']['sha256'] == source['sha256']
          and evidence['taskbook']['id'] == book['id'] and evidence['plan_id'] == plan['id'])
    check(label + '有静态函数与依赖证据', any(x['definitions'] or x['imports'] for x in evidence['code_evidence']))
    check(label + '没有冒称全部验收完成', snap['progress_pct'] < 100 and '未执行' in str(evidence['limitations']))
    for headers, name in ((teacher, '教师'), (ta, '助教')):
        r = c.get('/api/v1/dashboard/teams/1', headers=headers)
        check(label + name + '可查看同一快照', r.status_code == 200 and r.json()['history'][0]['id'] == snap['id'])
    r = c.post('/api/v1/risks/scan', headers=ta, json={'team_id': 1})
    check(label + '风险扫描可用', r.status_code == 200)
    r = c.get('/api/v1/risks?team_id=1', headers=ta)
    check(label + '风险结果可查询', r.status_code == 200)
    key = str(uuid4())
    body = {'title': '学生源码对抗审查：' + label, 'content': '请核对任务书与源码证据，静态评估未执行训练或测试。', 'request_key': key}
    r = c.post('/api/v1/teams/1/notify', headers=ta, json=body)
    check(label + '助教提醒送达全组', r.status_code == 201 and r.json()['recipients'] == 3)
    notification = r.json()['id']
    check(label + '学生能读本人提醒', c.patch(f'/api/v1/notifications/{notification}/read', headers=student).status_code == 200)
    snapshots.append(snap)
    row = {'case': label, 'repository': remote, 'commit': revision, 'zip_sha256': source['sha256'],
           'source_files': source['source_files'], 'source_lines': source['total_source_lines'],
           'snapshot_id': snap['id'], 'assessment_mode': snap['metrics']['assessment_mode'],
           'structure_score': snap['metrics']['rule']['structure_score'], 'progress_pct': snap['progress_pct'],
           'markers': snap['metrics']['markers'], 'diagnostics': snap['metrics']['diagnostics'],
           'model_reason': (snap['metrics'].get('model') or {}).get('reason'), 'code_evidence': evidence['code_evidence']}
    report['cases'].append(row)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
history = c.get('/api/v1/progress/1', headers=student).json()['history']
check('历次快照不随后续任务书与源码改变', all(next(h for h in history if h['id'] == s['id']) == s for s in snapshots))
args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
print(f"RESULT: {report['checks']} passed; isolated artifacts: {folder}", flush=True)
