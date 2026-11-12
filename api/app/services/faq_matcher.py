"""FAQ 匹配：字符 bigram Jaccard 相似度（embedding 方案 W3 后期再上的过渡实现）。

量级预期 <500 条，内存全扫 <2ms，不做 LIKE 预过滤；超 5000 条再考虑预过滤或向量检索。
候选保留组范围；仅助教明确发布的标准问答为全局。
"""
import re

from sqlalchemy.orm import Session

from app.models import CommonQuestion

_CONFIRMED_THRESHOLD = 0.6  # 命中即不调 LLM，错答代价高，阈值保守
_CANDIDATE_THRESHOLD = 0.5  # 合并错仅影响审核展示，助教可见可拆，取宽松
_MIN_LEN = 6
_NOISE_RE = re.compile(r"^(谢谢|感谢|好的|嗯+|哦+|继续|收到|明白|ok|thanks)[！!。.~\s]*$", re.I)
_PUNCT_RE = re.compile(r"[\s，。？！,.\?!~()（）【】\[\]「」\"'’‘：:；;—-]+")


def normalize(q: str) -> str:
    return _PUNCT_RE.sub("", (q or "").lower())


def bigrams(s: str) -> set:
    if not s:
        return set()
    if len(s) < 2:
        return {s}
    return {s[i : i + 2] for i in range(len(s) - 1)}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter)


def is_noise(q: str) -> bool:
    return len(normalize(q)) < _MIN_LEN or bool(_NOISE_RE.match((q or "").strip()))


def match_confirmed(db: Session, question: str) -> CommonQuestion | None:
    """与已入库 FAQ 比对，Jaccard ≥ 0.6 返回最佳命中，否则 None。"""
    if is_noise(question):
        return None
    q_bigrams = bigrams(normalize(question))
    if not q_bigrams:
        return None
    rows = db.query(CommonQuestion).filter(CommonQuestion.status == "confirmed").all()
    best, best_score = None, 0.0
    for row in rows:
        score = jaccard(q_bigrams, bigrams(normalize(row.question)))
        if score > best_score:
            best, best_score = row, score
    return best if best_score >= _CONFIRMED_THRESHOLD else None


def record_candidate(db: Session, question: str, team_id: int) -> None:
    """未命中问题沉淀为候选：与既有候选相似（≥0.5）则 frequency+1，否则新建。"""
    if is_noise(question):
        return
    q_bigrams = bigrams(normalize(question))
    rows = db.query(CommonQuestion).filter_by(status="candidate", team_id=team_id).all()
    for row in rows:
        if jaccard(q_bigrams, bigrams(normalize(row.question))) >= _CANDIDATE_THRESHOLD:
            row.frequency += 1
            db.commit()
            return
    db.add(
        CommonQuestion(
            team_id=team_id,
            question=question.strip(),
            answer="",
            tags=[],
            frequency=1,
            status="candidate",
        )
    )
    db.commit()
