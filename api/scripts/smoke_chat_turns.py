"""API/数据库/模型 HTTP 消息序列回归，使用临时 SQLite 和确定性模型响应。"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
scratch = tempfile.TemporaryDirectory(prefix="zhidao_chat_test_", ignore_cleanup_errors=True)
os.environ.update(APP_ENV="test", DATABASE_URL="sqlite:///" + (Path(scratch.name) / "test.db").as_posix(),
                  SOURCE_ARCHIVE_DIR=str(Path(scratch.name) / "archives"),
                  SCHEDULER_ENABLED="false", DEEPSEEK_API_KEY="", LLM_LOCAL="true",
                  DEEPSEEK_BASE_URL="http://127.0.0.1:1/v1")
from app.api.agents import chat  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import ChatMessage, ChatSession, ChatTurnReceipt, CommonQuestion, Team, User  # noqa: E402
from app.schemas.chat import ChatIn  # noqa: E402
from app.seeds.seed import seed  # noqa: E402
from app.services import llm_gateway  # noqa: E402

Base.metadata.create_all(engine)
with SessionLocal() as db:
    seed(db)
    team = db.query(Team).filter_by(team_no="G02").one()
    team.ta_id = None
    db.add(CommonQuestion(question="历史全局原始聊天候选", answer="", status="candidate"))
    db.commit()

client = TestClient(app)
real_client = httpx.AsyncClient
requests = []
responses = []
checks = 0


def check(label, predicate):
    global checks
    assert predicate, label
    checks += 1
    print("PASS", label)


def good(content):
    return [
        {"choices": [{"delta": {"content": content}}]},
        {"choices": [{"finish_reason": "stop"}]},
        {"usage": {"prompt_tokens": 5, "completion_tokens": 2}},
        "[DONE]",
    ]


def provider(request):
    req = json.loads(request.content)
    requests.append(req)
    if not req.get("stream"):
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"role_code":"test"}'}}]})
    frames = responses.pop(0)
    if frames == "timeout":
        raise httpx.ReadTimeout("fixture timeout")
    return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, text="".join(
        "data: " + (f if isinstance(f, str) else json.dumps(f, ensure_ascii=False)) + "\n\n" for f in frames))


def login(username, password):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def events(message, *, sid=None, roles=None, role="backend", headers=None, request_key=None):
    r = client.post("/api/v1/agent/chat", headers=headers or h, json={
        "message": message, "role_code": role if not roles else None, "session_id": sid,
        "consult_roles": roles or [], "request_key": str(request_key) if request_key else None,
    })
    r.raise_for_status()
    return [(part.splitlines()[0][7:], json.loads(part.splitlines()[1][6:]))
            for part in r.text.strip().split("\n\n")]


def terminal(items):
    return [name for name, _ in items if name in {"done", "error"}]


def history(sid, headers=None):
    r = client.get(f"/api/v1/sessions/{sid}/messages", headers=headers or h)
    r.raise_for_status()
    return r.json()


h = login("stu101", "Stu@1234")
member = login("stu102", "Stu@1234")
foreign = login("stu201", "Stu@1234")
ta = login("ta001", "Ta@123456")
with patch.object(llm_gateway.httpx, "AsyncClient", lambda **kw: real_client(
    transport=httpx.MockTransport(provider), **kw
)):
    q = "如何为当前项目确定验收范围？"
    responses.append(good("第一轮回答"))
    items = events(q)
    check("单轮成功只发一次 done", terminal(items) == ["done"])
    sid = items[-1][1]["session_id"]
    sent = requests[-1]["messages"]
    check("发往模型的当前问题只有一次", [m["content"] for m in sent].count(q) == 1 and sent[-1]["content"] == q)
    check("模型团队资料不发送姓名和账号", all("stu101" not in m["content"] and "陈一组" not in m["content"] for m in sent))

    responses.append(good("第二轮回答"))
    items = events("继续", sid=sid, role=None, headers=member)
    check("短追问沿用角色且组员可继续", items[0][1]["route"]["source"] == "keep" and terminal(items) == ["done"])
    check("实际模型历史按发送顺序读取", [m["content"] for m in requests[-1]["messages"][-3:]] ==
          [q, "第一轮回答", "继续"])
    req_count = len(requests)
    items = events("嗯。", sid=sid, role=None)
    check("纯应答词用确定性澄清，不调用模型", terminal(items) == ["done"] and
          items[0][1]["route"]["source"] == "clarify" and len(requests) == req_count)
    before = history(sid)

    for name, frames in [
        ("提供方超时", "timeout"),
        ("输出后缺终止", good("不完整")[:1]),
        ("输出后超长", good("截断文本")[:1] + [{"choices": [{"finish_reason": "length"}]}, "[DONE]"]),
        ("空回复", good(" ")),
        ("模型错误事件", [{"error": {"message": "fixture failure"}}]),
        ("畸形模型数据", [{"choices": ["invalid"]}, "[DONE]"]),
    ]:
        responses.append(frames)
        result = events(f"验证{name}的处理", sid=sid)
        check(name + "仅 error 且历史不变", terminal(result) == ["error"] and history(sid) == before)

    question = "会诊需要核对证据与验收步骤"
    start = len(requests)
    responses.extend([good("开发意见"), good("测试意见"), good("调度总结")])
    items = events(question, sid=sid, roles=["backend", "test"])
    model_calls = requests[start:]
    check("会诊专家独立且问题各仅一次", len(model_calls) == 3 and all(
        [m["content"] for m in req["messages"]].count(question) == 1 for req in model_calls[:2])
        and all(m["content"] != "开发意见" for m in model_calls[1]["messages"]))
    summary = json.loads(model_calls[-1]["messages"][-1]["content"])
    check("汇总使用同一问题和已完成的观点", summary["question"] == question and len(summary["opinions"]) == 2)
    check("会诊只完成一次并原子保存四行", terminal(items) == ["done"] and items[-1][1]["tokens_in"] == 15
          and [m["content"] for m in history(sid)[-4:]] == [question, "开发意见", "测试意见", "调度总结"])
    before = history(sid)
    responses.extend([good("已完成预览"), good("第二段"), good("汇总中断")[:1]])
    failed = events("会诊汇总异常需要回滚", sid=sid, roles=["backend", "test"])
    check("会诊汇总断流后不留下已预览段", terminal(failed) == ["error"] and history(sid) == before)

    # 关闭 SSE iterator 模拟 ASGI 在客户端断开时停止取数；未到 commit 不写任何行。
    async def disconnect():
        with SessionLocal() as db:
            user = db.query(User).filter_by(username="stu101").one()
            response = chat(ChatIn(session_id=sid, message="这轮模拟断开", role_code="backend"), user, db)
            iterator = response.body_iterator
            await anext(iterator)
            assert "event: delta" in await anext(iterator)
            await iterator.aclose()
    responses.append(good("只在预览出现"))
    asyncio.run(disconnect())
    check("客户端断开不写入消息", history(sid) == before)
    responses.append(good("可以重试"))
    result = events("这轮模拟断开", sid=sid)
    check("重试仅保存一次", terminal(result) == ["done"] and
          [m["content"] for m in history(sid)].count("这轮模拟断开") == 1)

    # Force a failure after the question has been flushed, but before the commit.
    before = history(sid)

    def deny_commit(db):
        if any(isinstance(row, ChatMessage) and row.sender == "agent" for row in db.new):
            raise OperationalError("fixture transaction", {}, RuntimeError("fixture failure"))

    responses.append(good("不能当作已提交"))
    event.listen(Session, "before_commit", deny_commit)
    try:
        failure = events("事务写入失败时不能报告成功", sid=sid)
    finally:
        event.remove(Session, "before_commit", deny_commit)
    check("数据库提交失败只报 error 并回滚已 flush 的问题", terminal(failure) == ["error"] and history(sid) == before)

    async def archive_midstream():
        with SessionLocal() as db:
            user = db.query(User).filter_by(username="stu101").one()
            response = chat(ChatIn(session_id=sid, message="归档中的迟到回复", role_code="backend"), user, db)
            iterator = response.body_iterator
            await anext(iterator)
            assert "event: delta" in await anext(iterator)
            changed = client.patch(f"/api/v1/sessions/{sid}", headers=h, json={"status": "archived"})
            changed.raise_for_status()
            return [frame async for frame in iterator]

    responses.append(good("迟到的预览"))
    frames = asyncio.run(archive_midstream())
    check("模型返回后重查归档状态，阻止迟到的写入", len(frames) == 1 and
          "event: error" in frames[0] and history(sid) == before)
    client.patch(f"/api/v1/sessions/{sid}", headers=h, json={"status": "active"}).raise_for_status()


    # Same first-turn key with session_id=null recovers the DB-allocated session.
    key = uuid4()
    question = "断线发生在提交之后，确认同一次发送"
    responses.append(good("已经保存的回复"))
    first = events(question, request_key=key)
    recovered_id = first[-1][1]["session_id"]
    called = len(requests)
    replay = events(question, request_key=key)
    check("终帧丢失后，原请求键只恢复已保存会话且不再次调用模型",
          replay == [("done", {"session_id": recovered_id, "replayed": True})] and len(requests) == called)
    check("恢复不会新增会话或重复写消息", [row["content"] for row in history(recovered_id)] ==
          [question, "已经保存的回复"] and
          len([s for s in client.get("/api/v1/sessions", headers=h).json() if s["title"] == question]) == 1)
    receipt_path = f"/api/v1/agent/chat/receipts/{key}"
    mine = client.get(receipt_path, headers=h)
    check("已提交的回执可通过只读接口对账", mine.status_code == 200 and mine.json() == {"session_id": recovered_id}
          and len(requests) == called)
    check("回执查询不泄露给同组或其他组", all(
        client.get(receipt_path, headers=other).status_code == 404 for other in (member, foreign)))
    collision = client.post("/api/v1/agent/chat", headers=h,
                            json={"message": "更改过的问题", "request_key": str(key), "role_code": "backend"})
    check("请求键不能用于改变后的问题", collision.status_code == 409 and len(requests) == called)
    for other in [member, foreign]:
        responses.append(good("其他账号各自提交"))
        result = events(question, headers=other, request_key=key)
        check("恢复只对原账号和课题组生效", not result[-1][1].get("replayed")
              and result[-1][1]["session_id"] != recovered_id)

    busy_key = uuid4()

    async def hold_and_retry():
        with SessionLocal() as original, SessionLocal() as duplicate:
            request = ChatIn(message="测试并行恢复", request_key=busy_key, role_code="backend")
            a = original.query(User).filter_by(username="stu101").one()
            b = duplicate.query(User).filter_by(username="stu101").one()
            running = chat(request, a, original).body_iterator
            assert "event: meta" in await anext(running)
            rejected = [frame async for frame in chat(request, b, duplicate).body_iterator]
            await running.aclose()
            return rejected

    count = len(requests)
    duplicate = asyncio.run(hold_and_retry())
    check("同时重试不能启动第二次模型调用", len(duplicate) == 1 and "仍在处理" in duplicate[0]
          and len(requests) == count)
    responses.append(good("中止后重新生成"))
    retried = events("测试并行恢复", request_key=busy_key)
    check("中止未提交的轮次可以用原请求键重试", terminal(retried) == ["done"]
          and not retried[-1][1].get("replayed") and len(requests) == count + 1)

    with SessionLocal() as db:
        receipt = db.query(ChatTurnReceipt).filter_by(request_key=str(key), session_id=recovered_id).one()
        check("回执只持久化摘要和会话关联", receipt.fingerprint != question and len(receipt.fingerprint) == 64)

    responses.append(good("隔离组回答"))
    events("这是另一组的原始待审核问题", headers=foreign)
    items = client.get("/api/v1/faq/candidates", headers=ta).json()
    check("助教看不到外组和历史无来源原文", not any(
        "另一组" in item["question"] or "历史全局" in item["question"] for item in items)
        and any(item["question"] == q for item in items))

    count = len(requests)
    denied = events("跨组不应该调用模型", sid=sid, headers=foreign)
    check("跨组不读取上下文、不调用模型", terminal(denied) == ["error"] and len(requests) == count)
    resp = client.post("/api/v1/agent/chat", headers=h, json={"message": "长" * 4001})
    check("超长消息在入库/模型前拒绝", resp.status_code == 422 and len(requests) == count)
    blank = client.post("/api/v1/agent/chat", headers=h, json={"message": "  \n  "})
    check("空白问题不调用模型", blank.status_code == 422 and len(requests) == count)

with SessionLocal() as db:
    check("保存的消息都有会话，无孤儿", db.query(ChatMessage).count() > 0 and
          not db.query(ChatSession).filter(~ChatSession.id.in_(db.query(ChatMessage.session_id))).count())
engine.dispose()
scratch.cleanup()
print(f"{checks} chat contract checks passed.")
