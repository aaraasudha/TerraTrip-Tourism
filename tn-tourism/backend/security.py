import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.errors import DuplicateKeyError

from database import get_collection


_bearer = HTTPBearer(auto_error=False)
_HASH_ROUNDS = 310000


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _HASH_ROUNDS)
    return f"pbkdf2_sha256${_HASH_ROUNDS}${_b64(salt)}${_b64(digest)}"


def verify_password(password, encoded):
    try:
        scheme, rounds, salt, expected = encoded.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), base64.urlsafe_b64decode(salt + "==="), int(rounds)
        )
        return hmac.compare_digest(_b64(actual), expected)
    except (AttributeError, ValueError):
        return False


def _token_secret():
    secret = os.getenv("ADMIN_TOKEN_SECRET")
    if not secret or len(secret) < 32:
        raise HTTPException(status_code=503, detail="ADMIN_TOKEN_SECRET must contain at least 32 characters")
    return secret.encode("utf-8")


def _create_token(username, role):
    payload = _b64(json.dumps({
        "sub": username, "role": role, "exp": int(time.time()) + 8 * 60 * 60
    }, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(_token_secret(), payload.encode("ascii"), hashlib.sha256).digest()
    return f"{payload}.{_b64(signature)}"


def _read_token(token):
    try:
        payload, signature = token.split(".")
        expected = _b64(hmac.new(_token_secret(), payload.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("Invalid signature")
        padded = payload + "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
        if data.get("exp", 0) <= int(time.time()) or data.get("role") != "admin":
            raise ValueError("Expired or unauthorized token")
        return data
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired admin token") from exc


def login_admin(username, password):
    _token_secret()
    users = get_collection("admins")
    user = users.find_one({"_id": username})
    bootstrap_username = os.getenv("ADMIN_USERNAME")
    bootstrap_password = os.getenv("ADMIN_PASSWORD")
    if user is None and username == bootstrap_username and bootstrap_password:
        if len(bootstrap_password) < 12:
            raise HTTPException(status_code=503, detail="ADMIN_PASSWORD must contain at least 12 characters")
        try:
            users.update_one(
            {"_id": username},
            {"$setOnInsert": {
                "_id": username,
                "username": username,
                "password_hash": hash_password(bootstrap_password),
                "role": "admin",
            }},
            upsert=True,
            )
        except DuplicateKeyError:
            pass
        user = users.find_one({"_id": username})
    if not user or not verify_password(password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid admin credentials")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return {"access_token": _create_token(user["username"], user["role"]), "token_type": "bearer"}


def require_admin(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Admin authentication required")
    return _read_token(credentials.credentials)
