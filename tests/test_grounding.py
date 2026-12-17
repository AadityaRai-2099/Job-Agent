from backend.services.grounding import ground_profile

SRC = "Trained a PyTorch image classifier, F1 score of 0.91. Skills: Python, JavaScript, Node.js. Intern at Acme Labs, May 2026."


def g(profile):
    return ground_profile(profile, SRC)


def test_grounded_tags_kept_and_ungrounded_dropped_with_paths():
    out, dropped = g({"skills": {"languages": ["Python", "Java", "Node.js"]}})
    assert out["skills"]["languages"] == ["Python", "Node.js"]
    assert dropped == ["skills.languages[1]"]  # "Java" must not match inside "JavaScript"


def test_metrics_and_bullets_reject_invented_numbers():
    out, dropped = g({"projects": [{"name": "Acme Labs", "metrics": ["F1 0.91", "F1 0.99"],
                                    "bullets": ["Trained a PyTorch image classifier", "Trained a PyTorch classifier that cut latency 40%"]}]})
    p = out["projects"][0]
    assert p["metrics"] == ["F1 0.91"] and p["bullets"] == ["Trained a PyTorch image classifier"]
    assert len(dropped) == 2


def test_entry_dropped_when_identity_field_ungrounded():
    out, dropped = g({"experience": [{"role": "Intern", "organization": "Acme Labs"},
                                     {"role": "Intern", "organization": "Globex Corp"}]})
    assert len(out["experience"]) == 1 and out["experience"][0]["organization"] == "Acme Labs"
    assert dropped == ["experience[1] (ungrounded organization)"]


def test_invented_summary_and_periods_removed():
    out, dropped = g({"summary": "Seasoned architect leading global platform teams", "experience": [
        {"role": "Intern", "organization": "Acme Labs", "start": "May 2026", "end": "Dec 2031"}]})
    assert "summary" not in out and out["experience"][0]["start"] == "May 2026" and "end" not in out["experience"][0]
    assert "summary" in dropped
