from __future__ import annotations

from fastapi import Depends, HTTPException, Request

from . import database as db
from .security import hash_token


def get_db(request: Request):
    conn = db.connect(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def get_current_user(request: Request, conn=Depends(get_db)) -> dict:
    token = request.cookies.get("session")
    row = db.get_valid_session(conn, hash_token(token)) if token else None
    if not row:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if not db.is_adult(row["date_of_birth"]):
        raise HTTPException(status_code=403, detail="You must be at least 18 years old to use this service")
    return {"id": row["user_id"], "username": row["username"]}
