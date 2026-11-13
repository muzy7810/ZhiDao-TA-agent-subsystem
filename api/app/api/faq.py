"""FAQ 共性问答：检索、热点统计、候选审核与维护。"""
import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database import get_db
from app.models import CommonQuestion, Team, User
from app.schemas.faq import FaqConfirmIn, FaqCreateIn, FaqPatchIn
from app.services.faq_matcher import normalize

faq_router = APIRouter(prefix="/faq", tags=["faq"])


def _faq_out(f: CommonQuestion) -> dict:
    return {
        "id": f.id,
        "question": f.question,
        "answer": f.answer,
        "tags": f.tags or [],
        "frequency": f.frequency,
        "status": f.status,
        "created_at": f.created_at.isoformat(),
    }


def _get_managed_faq(db: Session, faq_id: int, user: User) -> CommonQuestion:
    """审核维护只针对已入库（confirmed/disabled）的 FAQ；候选走 confirm 接口。"""
    faq = db.query(CommonQuestion).filter(CommonQuestion.id == faq_id, _faq_scope(db, user)).first()
    if faq is None or faq.status == "candidate":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "FAQ 不存在")
    return faq


def _faq_scope(db, user):
    team_ids = [t.id for t in db.query(Team).filter(Team.ta_id == user.id).all()]
    return CommonQuestion.team_id.in_(team_ids) | (
        CommonQuestion.team_id.is_(None) & (CommonQuestion.status != "candidate")
    )


@faq_router.get("")
def search_faq(
    keyword: str | None = None,
    tag: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """FAQ 检索（confirmed，按频次降序）。"""
    rows = (
        db.query(CommonQuestion)
        .filter(CommonQuestion.status == "confirmed")
        .order_by(CommonQuestion.frequency.desc())
        .all()
    )
    if keyword:
        kw = normalize(keyword)
        rows = [r for r in rows if kw in normalize(r.question) or kw in normalize(r.answer)]
    if tag:
        rows = [r for r in rows if tag in (r.tags or [])]
    return [_faq_out(r) for r in rows[:50]]


@faq_router.get("/stats")
def faq_stats(user: User = Depends(require_roles("ta", "teacher")), db: Session = Depends(get_db)):
    """FAQ 统计（按角色分流）：

    - teacher：全局热点（频次排行 + 标签分布 + 总数），共性堵点视角
    - ta：所带组跟进指标（候选待审数 + 今日入库数；仅已发布 FAQ 全局共享，原始候选仅所带组可见）
    """
    if user.role == "ta":
        team_ids = [t.id for t in db.query(Team).filter(Team.ta_id == user.id).all()]
        cand_q = db.query(CommonQuestion).filter(CommonQuestion.status == "candidate")
        cand_q = cand_q.filter(_faq_scope(db, user))
        candidate_pending = cand_q.count()
        shanghai = datetime.timezone(datetime.timedelta(hours=8))
        day = datetime.datetime.now(shanghai).date()
        today_start = datetime.datetime.combine(day, datetime.time.min, tzinfo=shanghai)
        today_start = today_start.astimezone(datetime.timezone.utc).replace(tzinfo=None)
        today_confirmed = (
            db.query(CommonQuestion)
            .filter(
                CommonQuestion.status == "confirmed",
                CommonQuestion.updated_at >= today_start,
            )
            .count()
        )
        return {
            "scope": "ta",
            "candidate_pending": candidate_pending,
            "today_confirmed": today_confirmed,
            "team_count": len(team_ids),
        }

    rows = (
        db.query(CommonQuestion)
        .filter(CommonQuestion.status == "confirmed")
        .order_by(CommonQuestion.frequency.desc())
        .all()
    )
    top = [{"id": r.id, "question": r.question, "frequency": r.frequency, "tags": r.tags or []} for r in rows[:10]]
    tag_count: dict[str, int] = {}
    for r in rows:
        for t in r.tags or []:
            tag_count[t] = tag_count.get(t, 0) + 1
    tags = sorted(({"tag": t, "count": c} for t, c in tag_count.items()), key=lambda x: -x["count"])[:10]
    return {"scope": "teacher", "top": top, "tags": tags, "total": len(rows)}


@faq_router.get("/candidates")
def list_candidates(user: User = Depends(require_roles("ta")), db: Session = Depends(get_db)):
    """候选审核队列（按频次降序）。"""
    rows = (
        db.query(CommonQuestion)
        .filter(CommonQuestion.status == "candidate", _faq_scope(db, user))
        .order_by(CommonQuestion.frequency.desc())
        .all()
    )
    return [_faq_out(r) for r in rows]


@faq_router.post("")
def create_faq(
    body: FaqCreateIn,
    user: User = Depends(require_roles("ta")),
    db: Session = Depends(get_db),
):
    """助教手动创建已入库 FAQ。"""
    faq = CommonQuestion(
        team_id=None,
        question=body.question,
        answer=body.answer,
        tags=body.tags,
        frequency=0,
        status="confirmed",
    )
    db.add(faq)
    db.commit()
    db.refresh(faq)
    return _faq_out(faq)


@faq_router.post("/{faq_id}/confirm")
def confirm_faq(
    faq_id: int,
    body: FaqConfirmIn,
    user: User = Depends(require_roles("ta")),
    db: Session = Depends(get_db),
):
    """候选 FAQ 编辑标准问法与答案后入库。"""
    faq = db.query(CommonQuestion).filter(CommonQuestion.id == faq_id, _faq_scope(db, user)).first()
    if faq is None or faq.status != "candidate":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "候选 FAQ 不存在")
    faq.question = body.question
    faq.answer = body.answer
    faq.tags = body.tags
    faq.status = "confirmed"
    faq.team_id = None
    db.commit()
    db.refresh(faq)
    return _faq_out(faq)


@faq_router.patch("/{faq_id}")
def patch_faq(
    faq_id: int,
    body: FaqPatchIn,
    user: User = Depends(require_roles("ta")),
    db: Session = Depends(get_db),
):
    """编辑 / 停用 / 启用已入库 FAQ（停用后不再参与命中）。"""
    faq = _get_managed_faq(db, faq_id, user)
    for field in ("question", "answer", "tags", "status"):
        value = getattr(body, field)
        if value is not None:
            setattr(faq, field, value)
    db.commit()
    db.refresh(faq)
    return _faq_out(faq)
