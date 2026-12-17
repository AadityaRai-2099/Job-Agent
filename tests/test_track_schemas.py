import copy

import pytest
from pydantic import ValidationError

from backend.resume_schemas import TRACKS, get_track
from samples import AI_ML, BY_TRACK, CYBER, FRONTEND, FULL_STACK


def test_registry_has_four_tracks_with_distinct_schemas():
    assert set(TRACKS) == {"ai_ml", "frontend_web", "full_stack", "cybersecurity"}
    assert len({t.schema for t in TRACKS.values()}) == 4


def test_unknown_track():
    with pytest.raises(KeyError):
        get_track("data_science")


@pytest.mark.parametrize("slug", list(BY_TRACK))
def test_valid_sample_per_track(slug):
    assert TRACKS[slug].schema.model_validate(BY_TRACK[slug])


@pytest.mark.parametrize("slug,sample", [("ai_ml", FRONTEND), ("frontend_web", AI_ML), ("full_stack", AI_ML), ("ai_ml", FULL_STACK), ("cybersecurity", AI_ML), ("ai_ml", CYBER), ("frontend_web", CYBER)])
def test_tracks_never_mix(slug, sample):
    with pytest.raises(ValidationError):
        TRACKS[slug].schema.model_validate(sample)


@pytest.mark.parametrize("field", ["name", "full_name", "email", "phone", "linkedin_url", "address", "github_url"])
def test_contact_fields_impossible_in_every_track(field):
    for slug, spec in TRACKS.items():
        bad = {**copy.deepcopy(BY_TRACK[slug]), field: "x"}
        with pytest.raises(ValidationError):
            spec.schema.model_validate(bad)


def test_contact_fields_rejected_when_nested():
    bad = copy.deepcopy(AI_ML)
    bad["experience"][0]["email"] = "x@y.com"
    with pytest.raises(ValidationError):
        TRACKS["ai_ml"].schema.model_validate(bad)


def test_size_limits_enforced():
    bad = copy.deepcopy(FULL_STACK)
    bad["skills"]["languages"] = ["x"] * 41
    with pytest.raises(ValidationError):
        TRACKS["full_stack"].schema.model_validate(bad)


def test_every_track_declares_extraction_config():
    for spec in TRACKS.values():
        assert spec.section_aliases["projects"] and spec.focus_keywords
