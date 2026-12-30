"""Authentification JWT (OAuth2 password flow) avec rôles admin / operator.

Created By Sabir MGALLES
"""
import os
import warnings
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select

from .db import SessionLocal, User

SECRET = os.getenv("NS_JWT_SECRET", "dev-only-change-me-please-0123456789abcdef")
ALGO = "HS256"
EXPIRE_MIN = int(os.getenv("NS_TOKEN_MINUTES", "480"))
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/token")


def hash_pw(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_pw(pw: str, h: str) -> bool:
    return bcrypt.checkpw(pw.encode(), h.encode())


def make_token(username: str, role: str) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=EXPIRE_MIN)
    return jwt.encode({"sub": username, "role": role, "exp": exp}, SECRET, algorithm=ALGO)


def seed_users():
    admin_pw = os.getenv("NS_ADMIN_PASSWORD", "admin123")
    if admin_pw == "admin123" or SECRET.startswith("dev-only"):
        warnings.warn("RAN Foresight: mot de passe / secret JWT par défaut — à changer avant tout déploiement.")
    with SessionLocal() as db:
        for name, pw, role in (("admin", admin_pw, "admin"), ("operator", os.getenv("NS_OPERATOR_PASSWORD", "operator123"), "operator")):
            if not db.scalar(select(User).where(User.username == name)):
                db.add(User(username=name, password_hash=hash_pw(pw), role=role))
        db.commit()


def authenticate(username: str, password: str):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.username == username))
        if u and verify_pw(password, u.password_hash):
            return u
    return None


def current_user(token: str = Depends(oauth2)) -> dict:
    try:
        p = jwt.decode(token, SECRET, algorithms=[ALGO])
        return {"username": p["sub"], "role": p["role"]}
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide ou expiré", headers={"WWW-Authenticate": "Bearer"})


def require_admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Rôle admin requis")
    return user
