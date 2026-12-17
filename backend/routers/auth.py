from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from .. import database as db
from ..deps import get_current_user, get_db
from ..schemas import LoginRequest, RegisterRequest, UserOut
from ..security import hash_password, hash_token, new_session_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE = "session"


def _start_session(conn, response: Response, settings, user_id: int) -> None:
    token = new_session_token()
    db.purge_expired_sessions(conn)
    db.create_session(conn, hash_token(token), user_id, db.now_iso(timedelta(hours=settings.session_ttl_hours)))
    response.set_cookie(COOKIE, token, max_age=settings.session_ttl_hours * 3600, httponly=True,
                        secure=settings.cookie_secure, samesite="strict", path="/")


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterRequest, request: Request, response: Response, conn=Depends(get_db)):
    settings = request.app.state.settings
    date_of_birth = db.normalize_date_of_birth(body.date_of_birth)
    if db.age_from_date_of_birth(date_of_birth) < 18:
        raise HTTPException(403, "You must be at least 18 years old to register")
    uid = None
    if settings.allow_registration:
        uid = db.create_first_user(conn, body.username, hash_password(body.password), body.date_of_birth)
    if uid is None:
        raise HTTPException(403, "Registration is closed")
    _start_session(conn, response, settings, uid)
    return UserOut(id=uid, username=body.username)


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest, request: Request, response: Response, conn=Depends(get_db)):
    settings, limiter = request.app.state.settings, request.app.state.limiter
    ip = request.client.host if request.client else "unknown"
    keys = (f"ip:{ip}", f"user:{body.username.lower()}")
    wait = max(limiter.retry_after(k) for k in keys)
    if wait:
        raise HTTPException(429, "Too many failed attempts. Try again later.", headers={"Retry-After": str(wait)})

    user = db.get_user_by_username(conn, body.username)
    if not verify_password(user["password_hash"] if user else None, body.password):
        for k in keys:
            limiter.record_failure(k)
        raise HTTPException(401, "Invalid credentials")  # same message for unknown user / wrong password

    if user["date_of_birth"] is None:
        if body.date_of_birth is None:
            raise HTTPException(403, "Date of birth is required for age verification")
        db.set_user_date_of_birth(conn, user["id"], body.date_of_birth)
        user = db.get_user_by_username(conn, body.username)
    if not db.is_adult(user["date_of_birth"]):
        raise HTTPException(403, "You must be at least 18 years old to sign in")

    for k in keys:
        limiter.reset(k)
    _start_session(conn, response, settings, user["id"])
    return UserOut(id=user["id"], username=user["username"])


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, conn=Depends(get_db)):
    token = request.cookies.get(COOKIE)
    if token:
        db.delete_session(conn, hash_token(token))
    response.delete_cookie(COOKIE, path="/")
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user=Depends(get_current_user)):
    return UserOut(**user)
