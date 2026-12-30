"""Password hashing (PBKDF2-SHA256, standard library) and JWT login tokens. Role checks as FastAPI dependencies."""
import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import getDb
from app.models import User
from app.settings import settings

ITERATIONS = 240_000
TOKEN_HOURS = 12
bearer = HTTPBearer(auto_error=False)


def hashPassword(pw):
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, ITERATIONS)
    return f"pbkdf2${ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def checkPassword(pw, stored):
    try:
        _, it, salt, dk = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", pw.encode(), base64.b64decode(salt), int(it))
        return hmac.compare_digest(got, base64.b64decode(dk))
    except (ValueError, TypeError):
        return False


def makeToken(user):
    exp = datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)
    return jwt.encode({"sub": str(user.id), "role": user.role, "exp": exp}, settings.jwtSecret, algorithm="HS256")


def optionalUser(cred: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(getDb)):
    if cred is None:
        return None
    try:
        data = jwt.decode(cred.credentials, settings.jwtSecret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "invalid or expired login, please log in again")
    user = db.get(User, int(data["sub"]))
    if user is None:
        raise HTTPException(401, "user not found")
    return user


def requireRole(*roles):
    def dep(user=Depends(optionalUser)):
        if user is None:
            raise HTTPException(401, "login required")
        if user.role not in roles:
            raise HTTPException(403, f"needs role {' or '.join(roles)}")
        return user
    return dep


requirePhi = requireRole("phi", "admin")
requireAdmin = requireRole("admin")
