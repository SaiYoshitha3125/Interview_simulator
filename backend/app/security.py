import hashlib
import hmac
import os
import time
from collections import defaultdict
from typing import Dict, List, Optional

import jwt
from fastapi import Depends, Header, HTTPException
from sqlmodel import Session

from .config import ADMIN_PASSWORD, ADMIN_USER, JWT_SECRET
from .db import get_db
from .models import Mentor, Student

_ITER = 200_000
_fails: Dict[str, List[float]] = defaultdict(list)


def rate_check(key: str, limit: int = 8, window: int = 600) -> None:
    now = time.time()
    _fails[key] = [t for t in _fails[key] if now - t < window]
    if len(_fails[key]) >= limit:
        raise HTTPException(429, "Too many failed attempts. Please wait a few minutes and try again.")


def rate_fail(key: str) -> None:
    _fails[key].append(time.time())


def rate_reset(key: str) -> None:
    _fails.pop(key, None)


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, _ITER)
    return f"pbkdf2${_ITER}${salt.hex()}${dk.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, it, salt, dk = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(calc.hex(), dk)
    except Exception:
        return False


def check_login(username: str, password: str) -> bool:
    ok_u = hmac.compare_digest(username.encode(), ADMIN_USER.encode())
    ok_p = hmac.compare_digest(password.encode(), ADMIN_PASSWORD.encode())
    return ok_u and ok_p


def create_token(subject: str, role: str = "admin", hours: int = 12) -> str:
    return jwt.encode({"sub": subject, "role": role, "exp": int(time.time()) + hours * 3600}, JWT_SECRET, algorithm="HS256")


def decode_token(token: str) -> Optional[dict]:
    if not token:
        return None
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def _decode(authorization: str) -> Optional[dict]:
    if not authorization.startswith("Bearer "):
        return None
    return decode_token(authorization[7:])


def require_admin(authorization: str = Header(default="")) -> str:
    data = _decode(authorization)
    if not data:
        raise HTTPException(401, "Admin login required")
    if data.get("role", "admin") != "admin":
        raise HTTPException(403, "Admin access only")
    return data["sub"]


def optional_student(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> Optional[Student]:
    data = _decode(authorization)
    if not data or data.get("role") != "student":
        return None
    st = db.get(Student, int(data["sub"]))
    return st if st and st.is_active else None


def require_student(student: Optional[Student] = Depends(optional_student)) -> Student:
    if not student:
        raise HTTPException(401, "Please sign in")
    return student


def optional_mentor(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> Optional[Mentor]:
    data = _decode(authorization)
    if not data or data.get("role") != "mentor":
        return None
    m = db.get(Mentor, int(data["sub"]))
    return m if m and m.is_active else None


def require_mentor(mentor: Optional[Mentor] = Depends(optional_mentor)) -> Mentor:
    if not mentor:
        raise HTTPException(401, "Mentor sign-in required")
    return mentor
