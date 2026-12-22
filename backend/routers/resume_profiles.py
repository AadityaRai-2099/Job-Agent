"""Resume profiles (identity per track) and their immutable versions.

Rules: content is validated against the profile's own track schema, must be PII-free (vault check, fail closed),
versions are never edited or deleted by normal use, and only the single 'confirmed' version is active.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import ValidationError

from .. import database as db
from ..deps import get_current_user, get_db
from ..pii_guard import find_pii_leaks
from ..resume_schemas import TRACKS, get_track
from ..schemas import (ResumeProfileCreate, ResumeProfileMetaUpdate, ResumeProfileOut, UploadMeta,
                       TrackOut, VersionCreate, VersionOut, VersionSummary)
from ..services.resume_parser import ParseError, parse_resume, sha256_hex, validate_pdf_bytes
from .profile import load_pii

router = APIRouter(tags=["resume-profiles"])
MAX_PROFILE_BYTES = 200_000


def _clean_profile(track_tag: str, parsed_json: dict, conn, request: Request, user_id: int) -> tuple[str, str]:
    """Validate against the track schema + vault leak check. Returns (json_blob, schema_version)."""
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
    if leaks := find_pii_leaks(clean, pii, name_parts=True):
        raise HTTPException(422, {"error": "pii_detected", "fields": leaks})
    return blob, spec.schema_version


def _own_profile(conn, user_id: int, profile_id: int):
    row = db.get_profile(conn, user_id, profile_id)
    if not row:
        raise HTTPException(404, "Not found")
    return row


def _profile_out(conn, user_id: int, row) -> ResumeProfileOut:
    active, latest = db.get_active_version(conn, user_id, row["id"]), db.get_latest_version(conn, row["id"])
    return ResumeProfileOut(
        id=row["id"], track_tag=row["track_tag"], label=row["label"], target_roles=json.loads(row["target_roles"]),
        is_active=bool(row["is_active"]),
        active_version_no=active["version_no"] if active else None,
        parsed_json=json.loads(active["anonymized_profile_json"]) if active else None,
        latest_version_no=latest["version_no"] if latest else None,
        latest_status=latest["status"] if latest else None,
        created_at=row["created_at"], updated_at=row["updated_at"])


def _summary(row, **extra) -> dict:
    return dict(profile_id=row["profile_id"], version_no=row["version_no"], status=row["status"],
                schema_version=row["schema_version"], parser_meta=json.loads(row["parser_meta"]),
                created_at=row["created_at"], confirmed_at=row["confirmed_at"], **extra)


def _version_out(row, **extra) -> VersionOut:
    return VersionOut(**_summary(row, **extra), parsed_json=json.loads(row["anonymized_profile_json"]))


@router.get("/tracks", response_model=list[TrackOut])
def list_tracks(_user=Depends(get_current_user)):
    return [{"slug": t.slug, "label": t.label, "description": t.description, "schema_version": t.schema_version,
             "json_schema": t.schema.model_json_schema()} for t in TRACKS.values()]


# ---- upload (PDF -> redact -> Gemini -> draft version) ---------------------------------------------------
@router.post("/resume-profiles/upload", response_model=VersionOut, status_code=201)
def upload(request: Request, response: Response, file: UploadFile = File(...), track_tag: str = Form(...),
           label: str | None = Form(None), target_roles: list[str] = Form([]), profile_id: int | None = Form(None),
           user=Depends(get_current_user), conn=Depends(get_db)):
    settings = request.app.state.settings
    try:
        meta = UploadMeta(track_tag=track_tag, label=label, target_roles=target_roles, profile_id=profile_id)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False, include_context=False, include_input=False)) from exc
    try:
        spec = get_track(meta.track_tag)
    except KeyError as exc:
        raise HTTPException(422, str(exc)) from exc

    profile = None
    if meta.profile_id is not None:
        profile = _own_profile(conn, user["id"], meta.profile_id)
        if profile["track_tag"] != spec.slug:
            raise HTTPException(422, "track_tag does not match this resume profile (tracks never mix)")
    elif not meta.label:
        raise HTTPException(422, "label is required when creating a new resume profile")

    pii = load_pii(conn, request.app.state.cipher, user["id"])
    if pii is None:
        raise HTTPException(409, "Save your profile details (PUT /profile/pii) before uploading resumes")
    llm = request.app.state.llm
    if llm is None:
        raise HTTPException(503, {"error": "llm_not_configured",
                                  "message": "Set GEMINI_API_KEY and GEMINI_MODEL in .env, then restart"})

    data = file.file.read(settings.max_upload_bytes + 1)  # the filename is never read or stored
    try:
        validate_pdf_bytes(data, settings.max_upload_bytes)
        digest = sha256_hex(data)
        if profile is not None:
            latest = db.get_latest_version(conn, profile["id"])
            if latest and latest["source_sha256"] == digest:  # identical re-upload: no new version, no Gemini call
                if not db.has_original(conn, latest["id"]):  # versions uploaded before originals were kept: attach it now
                    db.put_original(conn, latest["id"], request.app.state.cipher.encrypt_bytes(data), digest)
                response.status_code = 200
                return _version_out(latest, duplicate=True)
        result = parse_resume(data, spec, pii, llm, settings)
    except ParseError as exc:
        raise HTTPException(exc.status, {"error": exc.code, "message": exc.message, **exc.extra}) from None

    pid = profile["id"] if profile else db.create_profile(
        conn, user["id"], spec.slug, meta.label, json.dumps(meta.target_roles))
    vno = db.add_version(conn, pid, json.dumps(result.profile, ensure_ascii=False), spec.schema_version, digest,
                         json.dumps(result.meta))
    version = db.get_version(conn, pid, vno)
    db.put_original(conn, version["id"], request.app.state.cipher.encrypt_bytes(data), digest)
    return _version_out(version)


# ---- manual JSON path -----------------------------------------------------------------------------------
@router.post("/resume-profiles", response_model=ResumeProfileOut, status_code=201)
def create(body: ResumeProfileCreate, request: Request, user=Depends(get_current_user), conn=Depends(get_db)):
    blob, schema_version = _clean_profile(body.track_tag, body.parsed_json, conn, request, user["id"])
    pid = db.create_profile(conn, user["id"], body.track_tag, body.label, json.dumps(body.target_roles), body.is_active)
    db.add_version(conn, pid, blob, schema_version, None, json.dumps({"source": "manual_json"}))
    return _profile_out(conn, user["id"], db.get_profile(conn, user["id"], pid))


@router.get("/resume-profiles", response_model=list[ResumeProfileOut])
def list_(track_tag: str | None = None, user=Depends(get_current_user), conn=Depends(get_db)):
    return [_profile_out(conn, user["id"], r) for r in db.list_profiles(conn, user["id"], track_tag)]


@router.get("/resume-profiles/{profile_id}", response_model=ResumeProfileOut)
def read(profile_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    return _profile_out(conn, user["id"], _own_profile(conn, user["id"], profile_id))


@router.patch("/resume-profiles/{profile_id}", response_model=ResumeProfileOut)
def update_meta(profile_id: int, body: ResumeProfileMetaUpdate, user=Depends(get_current_user), conn=Depends(get_db)):
    row = _own_profile(conn, user["id"], profile_id)
    fields: dict = {}
    if body.label is not None:
        fields["label"] = body.label
    if body.target_roles is not None:
        fields["target_roles"] = json.dumps(body.target_roles)
    if body.is_active is not None:
        fields["is_active"] = int(body.is_active)
    db.update_profile_meta(conn, user["id"], row["id"], fields)
    return _profile_out(conn, user["id"], db.get_profile(conn, user["id"], profile_id))


@router.delete("/resume-profiles/{profile_id}", status_code=204)
def delete(profile_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    if not db.delete_profile(conn, user["id"], profile_id):  # explicit user action; removes its versions too
        raise HTTPException(404, "Not found")


# ---- versions -------------------------------------------------------------------------------------------
@router.get("/resume-profiles/{profile_id}/versions", response_model=list[VersionSummary])
def list_versions(profile_id: int, user=Depends(get_current_user), conn=Depends(get_db)):
    _own_profile(conn, user["id"], profile_id)
    return [VersionSummary(**_summary(r)) for r in db.list_versions(conn, profile_id)]


@router.get("/resume-profiles/{profile_id}/versions/{version_no}", response_model=VersionOut)
def read_version(profile_id: int, version_no: int, user=Depends(get_current_user), conn=Depends(get_db)):
    _own_profile(conn, user["id"], profile_id)
    row = db.get_version(conn, profile_id, version_no)
    if not row:
        raise HTTPException(404, "Not found")
    return _version_out(row)


@router.post("/resume-profiles/{profile_id}/versions", response_model=VersionOut, status_code=201)
def new_version(profile_id: int, body: VersionCreate, request: Request, user=Depends(get_current_user), conn=Depends(get_db)):
    """An edit = a new DRAFT version (validated against the profile's original track). Nothing is mutated."""
    row = _own_profile(conn, user["id"], profile_id)
    blob, schema_version = _clean_profile(row["track_tag"], body.parsed_json, conn, request, user["id"])
    vno = db.add_version(conn, profile_id, blob, schema_version, None, json.dumps({"source": "manual_edit"}))
    return _version_out(db.get_version(conn, profile_id, vno))


@router.post("/resume-profiles/{profile_id}/versions/{version_no}/activate", response_model=VersionOut)
def activate(profile_id: int, version_no: int, user=Depends(get_current_user), conn=Depends(get_db)):
    """Confirm a draft, or explicitly restore an older version. The previously active one is kept as superseded."""
    _own_profile(conn, user["id"], profile_id)
    if not db.activate_version(conn, profile_id, version_no):
        raise HTTPException(404, "Not found")
    return _version_out(db.get_version(conn, profile_id, version_no))
