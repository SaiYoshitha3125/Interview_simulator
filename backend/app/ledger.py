"""Append-only hash chain with Ed25519-signed head and deterministic replay (paper Section IV-D)."""
import hashlib
import json
from typing import Any, Dict, List

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from sqlmodel import Session, select

from .config import DATA_DIR
from .engine import kalman_update
from .models import InterviewSession, LedgerEvent

_KEY = None


def canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _key() -> Ed25519PrivateKey:
    global _KEY
    if _KEY is None:
        path = DATA_DIR / "signing_key.pem"
        if path.exists():
            _KEY = serialization.load_pem_private_key(path.read_bytes(), password=None)
        else:
            _KEY = Ed25519PrivateKey.generate()
            path.write_bytes(_KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                serialization.NoEncryption()))
    return _KEY


def public_key_hex() -> str:
    return _key().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def sign(head: str) -> str:
    return _key().sign(bytes.fromhex(head)).hex()


def verify_signature(pub_hex: str, sig_hex: str, head: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(pub_hex)).verify(bytes.fromhex(sig_hex), bytes.fromhex(head))
        return True
    except Exception:
        return False


def event_hash(prev: str, seq: int, etype: str, payload: Dict[str, Any]) -> str:
    return sha(prev + canon({"seq": seq, "type": etype, "payload": payload}))


def append(db: Session, sess: InterviewSession, etype: str, payload: Dict[str, Any]) -> LedgerEvent:
    last = db.exec(select(LedgerEvent).where(LedgerEvent.session_id == sess.id).order_by(LedgerEvent.seq.desc())).first()
    seq = (last.seq + 1) if last else 1
    prev = last.hash if last else sess.header_hash
    ev = LedgerEvent(session_id=sess.id, seq=seq, type=etype, payload=payload, prev_hash=prev,
                     hash=event_hash(prev, seq, etype, payload))
    db.add(ev)
    db.flush()
    return ev


def verify_session(db: Session, sess: InterviewSession) -> Dict[str, Any]:
    events = db.exec(select(LedgerEvent).where(LedgerEvent.session_id == sess.id).order_by(LedgerEvent.seq)).all()
    checks: List[Dict[str, Any]] = []
    # 1. header and chain consistency
    header_ok = sha(canon(sess.header)) == sess.header_hash
    prev, chain_ok = sess.header_hash, True
    for i, ev in enumerate(events, 1):
        if ev.seq != i or ev.prev_hash != prev or ev.hash != event_hash(prev, ev.seq, ev.type, ev.payload):
            chain_ok = False
            break
        prev = ev.hash
    checks.append({"name": "header hash", "ok": header_ok})
    checks.append({"name": "hash chain intact", "ok": chain_ok})
    head = events[-1].hash if events else sess.header_hash
    if sess.status == "completed":
        checks.append({"name": "stored head matches chain", "ok": sess.head_hash == head})
        checks.append({"name": "Ed25519 signature on head", "ok": verify_signature(public_key_hex(), sess.signature, head)})
    # 2. deterministic replay of beliefs and subject choice
    s = sess.settings_snapshot
    beliefs = {int(k): (float(s["prior_mu"]), float(s["prior_sigma"]) ** 2) for k in sess.weights}
    weights = {int(k): float(v) for k, v in sess.weights.items()}
    replay_ok, detail = True, ""
    for ev in events:
        p = ev.payload
        if ev.type == "submission":
            mu, s2, _ = kalman_update(*beliefs[p["subject_id"]], p["a"], p["b"], p["r"], p["omega"], s["R0"], s["sigma_min"])
            beliefs[p["subject_id"]] = (mu, s2)
            for sec in p.get("secondary", []):
                sid = int(sec["subject_id"])
                if sid in beliefs:
                    m2, v2, _ = kalman_update(*beliefs[sid], p["a"], p["b"], p["r"], p["omega"], s["R0"], s["sigma_min"], sec["lambda"])
                    beliefs[sid] = (m2, v2)
        elif ev.type == "belief":
            for sid, vals in p["beliefs"].items():
                mu, s2 = beliefs[int(sid)]
                if round(mu, 12) != vals["mu"] or round(s2 ** 0.5, 12) != vals["sigma"]:
                    replay_ok, detail = False, f"belief mismatch at event {ev.seq}"
        elif ev.type == "selection":
            cand = [int(k) for k in p["candidate_subjects"]]
            expected = max(sorted(cand), key=lambda k: weights.get(k, 1.0) * beliefs[k][1])
            if expected != p["target_subject_id"]:
                replay_ok, detail = False, f"selection mismatch at event {ev.seq}"
    checks.append({"name": "replay of beliefs and subject selection", "ok": replay_ok, "detail": detail})
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "events": len(events), "head_hash": head,
            "public_key": public_key_hex()}
