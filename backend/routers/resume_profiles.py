"""Base resumes, one row per track entry. Content must validate against that track's own schema
and must be PII-free (checked against the user's vault) before it is stored."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError

from .. import database as db
from ..deps import get_current_user, get_db
from ..pii_guard import find_pii_leaks
from ..resume_schemas import TRACKS, get_track
from ..schemas import ResumeProfileCreate, ResumeProfileOut, ResumeProfileUpdate
from .profile import load_pii

router = APIRouter(tags=["resume-profiles"])
MAX_PROFILE_BYTES = 200_000


def _clean_profile(track_tag: str, parsed_json: dict, conn, request: Request, user_id: int) -> str:
    try:
        spec = get_track(track_tag)
    except KeyError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        model = spec.schema.model_validate(parsed_json)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False, include_context=False, include_input=False)) from exc

    clean = model.model_dump(mode="json", exclude_none=True)
    blob = json.dumps(clean, ensure_ascii=False)
    if len(blob.encode()) > MAX_PROFILE_BYTES:
        raise HTTPException(413, "Resume profile too large")

    pii = load_pii(conn, request.app.state.cipher, user_id)
    if pii is None:  # fail closed: without a vault we cannot prove the profile is PII-free
        raise HTTPException(409, "Save your profile details (PUT /profile/pii) before adding resumes")
    if leaks := find_pii_leaks(clean, pii):
        raise HTTPException(422, {"error": "pii_detected", "fields": leaks})
    return blob


def _out(row) -> ResumeProfileOut:
    return ResumeProfileOut(
        id=row["id"], track_tag=row["track_tag"], label=row["label"],
        target_roles=json.loads(row["target_roles"]), parsed_json=json.loads(row["anonymized_profile_json"]),
        source_pdf_path=row["source_pdf_path"], is_active=bool(row["is_active"]),
        created_at=row["created_at"], updated_at=row["updated_at"],
    )


@router.get("/tracks")
def list_tracks(_user=Depends(get_current_user)):
    return [{"slug": t.slug, "label": t.label, "description": t.description,
             "json_schema": t.schema.model_json_schema()} for t in TRACKS.values()]


@router.post("/resume-profiles", response_model=ResumeProfileOut, status_code=201)
def create(body: ResumeProfileCreate, request: Request, user=Depends(get_current_user), conn=Depends(get_db)):
    blob = _clean_profile(body.track_tag, body.parsed_json, conn, request, user["id"])
    pid = db.create_profile(conn, user["id"], body.track_tag, body.label, json.dumps(body.target_roles), blob, body.is_active)
    return _out(db.get_profile(conn, user["id"], pid))


@router.get("/resume-profiles", response_model=list[ResumeProfileOut])
def list_(track_tag: str | None = None, user=Depends(get_current_user), conn=Depends(get_db)):
    return [_out(r) for r in db.list_profiles(conn, user["id"], track_tag)]


@router.get("/resume-profiles/{profile_id}", response_model=ResumeProfileOut)
def read(profile_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    row = db.get_profile(conn, user["id"], profile_id)
    if not row:
        raise HTTPException(404, "Not found")
    return _out(row)


@router.patch("/resume-profiles/{profile_id}", response_model=ResumeProfileOut)
def update(profile_id: int, body: ResumeProfileUpdate, request: Request,
           user=Depends(get_current_user), conn=Depends(get_db)):
    row = db.get_profile(conn, user["id"], profile_id)
    if not row:
        raise HTTPException(404, "Not found")
    fields: dict = {}
    if body.label is not None:
        fields["label"] = body.label
    if body.target_roles is not None:
        fields["target_roles"] = json.dumps(body.target_roles)
    if body.is_active is not None:
        fields["is_active"] = int(body.is_active)
    if body.parsed_json is not None:  # validated against the profile's ORIGINAL track
        fields["anonymized_profile_json"] = _clean_profile(row["track_tag"], body.parsed_json, conn, request, user["id"])
    db.update_profile(conn, user["id"], profile_id, fields)
    return _out(db.get_profile(conn, user["id"], profile_id))


@router.delete("/resume-profiles/{profile_id}", status_code=204)
def delete(profile_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    if not db.delete_profile(conn, user["id"], profile_id):
        raise HTTPException(404, "Not found")
