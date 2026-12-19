import json

import pytest

from backend.services.job_matcher import (MATCH_BATCH_SIZE, MATCH_THRESHOLD, MatchError, build_match_input,
                                          match_job, qualifies, shortlist_jobs)


class ReplyLLM:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def generate_json(self, system, user):
        self.calls.append((system, user))
        return json.dumps(self.reply)


def resume(profile_id, track, parsed):
    return {"profile_id": profile_id, "version_no": 1, "track_tag": track, "anonymized_profile_json": json.dumps(parsed)}


def job(**overrides):
    base = {"track_tag": "ai_ml", "title": "Machine Learning Engineer", "company": "Example",
            "job_type": "fulltime", "listed_skills": ["Python", "PyTorch"],
            "description": "Build models with Python and PyTorch."}
    return {**base, **overrides}


def test_match_uses_cross_track_fact_with_source_and_schema_header():
    rows = [
        resume(1, "ai_ml", {"skills": {"languages": ["Python"]}}),
        resume(2, "cybersecurity", {"skills": {"security_tools": ["PyTorch"]}}),
    ]
    context = build_match_input(job(), rows)
    cross_track_fact = next(f for f in context.resumes[1].facts if f.text == "PyTorch")
    llm = ReplyLLM({"fit_score": 87, "evidence": [
        {"fact_id": cross_track_fact.fact_id, "job_requirement": "PyTorch", "match_type": "direct"}
    ]})

    result = match_job(job(), rows, llm)

    assert result.header.job_track == "ai_ml" and result.header.score_kind == "evidence_fit"
    assert result.fit_score == 87
    assert result.evidence[0].source_profile_id == 2
    assert result.evidence[0].source_track_tag == "cybersecurity"
    assert result.evidence[0].resume_evidence == "PyTorch"
    assert "Input JSON schema:" in llm.calls[0][1] and "Output JSON schema:" in llm.calls[0][1]
    assert "header" in llm.calls[0][1]
    assert "Do not infer skills, proficiency, years, leadership" in llm.calls[0][0]


def test_duplicate_evidence_prefers_primary_track():
    rows = [
        resume(1, "ai_ml", {"skills": {"ml_frameworks": ["PyTorch"]}}),
        resume(2, "cybersecurity", {"skills": {"security_tools": ["PyTorch"]}}),
    ]
    context = build_match_input(job(), rows)
    fact = next(f for f in context.resumes[1].facts if f.text == "PyTorch")
    llm = ReplyLLM({"fit_score": 80, "evidence": [
        {"fact_id": fact.fact_id, "job_requirement": "PyTorch", "match_type": "direct"}
    ]})

    with pytest.raises(MatchError, match="primary_track_preference_violation"):
        match_job(job(), rows, llm)


def test_unsupported_job_requirement_is_rejected():
    rows = [resume(1, "ai_ml", {"skills": {"languages": ["Python"]}})]
    fact = build_match_input(job(), rows).resumes[0].facts[0]
    llm = ReplyLLM({"fit_score": 90, "evidence": [
        {"fact_id": fact.fact_id, "job_requirement": "leadership", "match_type": "equivalent"}
    ]})

    with pytest.raises(MatchError, match="ungrounded_job_requirement"):
        match_job(job(), rows, llm)


def test_shortlist_is_bounded_and_prefers_jobs_with_resume_evidence():
    rows = [resume(1, "ai_ml", {"skills": {"ml_frameworks": ["PyTorch"]}})]
    jobs = [job(title=f"Role {i}", listed_skills=["Unrelated"], description="Unrelated task.") for i in range(MATCH_BATCH_SIZE + 1)]
    jobs.append(job(title="PyTorch Engineer"))

    selected = shortlist_jobs(jobs, rows)

    assert len(selected) == MATCH_BATCH_SIZE == 20
    assert selected[0]["title"] == "PyTorch Engineer"


def test_threshold_is_75_and_inclusive():
    assert MATCH_THRESHOLD == 75
    assert qualifies(75) and qualifies(100) and not qualifies(74) and not qualifies(0) and not qualifies(None)
