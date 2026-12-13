import json

import pytest

from radar import drafts, llm, score

ICP = {"seller": "s", "offer": ["o"], "target": "t", "exclude": ["x"]}


def sig(i, kind="recall", company="Acme"):
    return {"id": str(i), "kind": kind, "source": "FDA", "title": f"Acme recalls item {i} for listeria",
            "summary": "", "company": company, "url": f"u{i}", "date": "2026-12-09", "detail": {}}


def test_parse_array_accepts_fenced_json():
    assert score.parse_array('```json\n[{"fit": "high"}]\n```', 1) == [{"fit": "high"}]


def test_parse_array_rejects_wrong_length():
    with pytest.raises(score.ScoreError):
        score.parse_array('[{"fit": "high"}]', 2)


def test_bad_batch_is_split_and_only_the_bad_item_falls_back():
    calls = []

    def fake(system, prompt, **kw):
        calls.append(prompt)
        n = int(prompt.split(" ", 1)[0])
        if "item 3 " in prompt:
            return "not json"
        return json.dumps([{"fit": "high", "severity": 9, "reason": "r", "angle": "a"}] * n)

    scored, errors = score.score([sig(i) for i in range(1, 5)], ICP, complete=fake)
    by_id = {s["id"]: s for s in scored}
    assert by_id["3"]["scored_by"] == "rules"
    assert all(by_id[i]["scored_by"] == "model" for i in "124")
    assert len(errors) == 1 and errors[0].startswith("3:")


def test_missing_key_falls_back_to_rules_for_everything():
    def unavailable(*a, **kw):
        raise llm.LLMUnavailable("ANTHROPIC_API_KEY is not set")

    scored, errors = score.score([sig(1), sig(2, company="")], ICP, complete=unavailable)
    assert {s["scored_by"] for s in scored} == {"rules"}
    assert errors == ["ANTHROPIC_API_KEY is not set"]
    assert scored[0]["fit"] == "medium" and scored[1]["fit"] == "low"


def test_empty_draft_is_an_error_not_a_silent_skip():
    lead = {**sig(1), "reason": "r", "angle": "a"}
    with pytest.raises(drafts.DraftError):
        drafts.write(lead, None, ICP, complete=lambda *a, **kw: "Subject: hi\n\n")
