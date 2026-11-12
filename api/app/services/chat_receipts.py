"""Retry keys never store message bodies; the receipt commits with the full turn."""
import hashlib
import json
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock

from app.models import ChatTurnReceipt
from app.schemas.chat import ChatIn

_in_flight = set()
_guard = Lock()


@dataclass(frozen=True)
class TurnKey:
    user_id: int
    team_id: int
    request_key: str
    fingerprint: str

    @classmethod
    def from_body(cls, user_id, team_id, body: ChatIn):
        if body.request_key is None:
            return None
        payload = json.dumps(
            [body.session_id, body.message, body.role_code, body.consult_roles],
            ensure_ascii=False, separators=(",", ":"),
        )
        return cls(user_id, team_id, str(body.request_key), hashlib.sha256(payload.encode()).hexdigest())

    @property
    def scope(self):
        return self.user_id, self.team_id, self.request_key

    def receipt(self, db):
        return db.get(ChatTurnReceipt, self.scope, populate_existing=True)

    def store(self, db, session_id):
        db.add(ChatTurnReceipt(user_id=self.user_id, team_id=self.team_id, request_key=self.request_key,
                               fingerprint=self.fingerprint, session_id=session_id))


@contextmanager
def claim_turn(key):
    """Avoid parallel model calls in the single-worker runtime; DB key protects cross-worker writes."""
    if key is None:
        yield True
        return
    scope = key.scope
    with _guard:
        claimed = scope not in _in_flight
        if claimed:
            _in_flight.add(scope)
    try:
        yield claimed
    finally:
        if claimed:
            with _guard:
                _in_flight.discard(scope)
