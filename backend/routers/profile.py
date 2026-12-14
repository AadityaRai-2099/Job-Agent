"""PII vault endpoints. Values are encrypted before they touch SQLite."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import database as db
from ..deps import get_current_user, get_db
from ..schemas import PIIIn, PIIOut

router = APIRouter(prefix="/profile", tags=["profile"])


def load_pii(conn, cipher, user_id: int) -> dict | None:
    """Decrypted vault as a plain dict (shape used by pii_guard), or None if not set up yet."""
    row = db.get_pii_row(conn, user_id)
    if not row:
        return None
    links = cipher.decrypt(row["other_links_enc"])
    return {
        "full_name": cipher.decrypt(row["full_name_enc"]),
        "email": cipher.decrypt(row["email_enc"]),
        "phone": cipher.decrypt(row["phone_enc"]),
        "linkedin_url": cipher.decrypt(row["linkedin_url_enc"]),
        "github_url": cipher.decrypt(row["github_url_enc"]),
        "portfolio_url": cipher.decrypt(row["portfolio_url_enc"]),
        "other_links": json.loads(links) if links else [],
    }


@router.put("/pii", response_model=PIIOut)
def put_pii(body: PIIIn, request: Request, user=Depends(get_current_user), conn=Depends(get_db)):
    cipher = request.app.state.cipher
    plain = {
        "full_name": body.full_name, "email": str(body.email), "phone": body.phone,
        "linkedin_url": str(body.linkedin_url),
        "github_url": str(body.github_url) if body.github_url else None,
        "portfolio_url": str(body.portfolio_url) if body.portfolio_url else None,
        "other_links": [str(u) for u in body.other_links],
    }
    enc = {
        "full_name_enc": cipher.encrypt(plain["full_name"]),
        "email_enc": cipher.encrypt(plain["email"]),
        "phone_enc": cipher.encrypt(plain["phone"]),
        "linkedin_url_enc": cipher.encrypt(plain["linkedin_url"]),
        "github_url_enc": cipher.encrypt(plain["github_url"]),
        "portfolio_url_enc": cipher.encrypt(plain["portfolio_url"]),
        "other_links_enc": cipher.encrypt(json.dumps(plain["other_links"])) if plain["other_links"] else None,
    }
    db.upsert_pii(conn, user["id"], enc)
    return PIIOut(**plain)


@router.get("/pii", response_model=PIIOut)
def get_pii(request: Request, user=Depends(get_current_user), conn=Depends(get_db)):
    pii = load_pii(conn, request.app.state.cipher, user["id"])
    if pii is None:
        raise HTTPException(404, "No profile details saved yet")
    return PIIOut(**pii)
