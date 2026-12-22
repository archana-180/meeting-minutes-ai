from datetime import date

from action_extraction.deadlines import parse_deadline
from action_extraction.extractor import extract_action_items, rule_based as action_rules
from ai_engine.chunking import build_chunks
from ai_engine.jsonutil import as_list, extract_json
from ai_engine.utils import dedupe, fmt_ts, grounded, parse_ts
from decision_extraction.extractor import extract_decisions, rule_based as decision_rules

UTTS = [
    {"start": 0, "end": 5, "speaker_name": "Priya", "text": "We decided to launch the beta on the first of March."},
    {"start": 6, "end": 12, "speaker_name": "Ravi", "text": "I'll send the revised budget by Friday. The weather is nice."},
]


class FakeLLM:
    """Stands in for the model ONLY in unit tests, to test parsing/normalisation logic."""
    def __init__(self, reply): self.reply = reply
    def ask_json(self, system, user, retries=1):
        return as_list(extract_json(self.reply))


def test_json_extraction_variants():
    assert extract_json('```json\n[{"a": 1}]\n```') == [{"a": 1}]
    assert extract_json('Sure! Here: [{"a": 1}] hope it helps') == [{"a": 1}]
    assert extract_json('[{"a": 1}, {"b": 2') == [{"a": 1}]
    assert extract_json("no json here") is None
    assert as_list({"decisions": [1, 2]}) == [1, 2]


def test_timestamps():
    assert fmt_ts(3725) == "01:02:05"
    assert parse_ts("00:01:30") == 90 and parse_ts("[01:30]") == 90 and parse_ts("nonsense") is None


def test_deadlines():
    base = date(2025, 3, 3)  # a Monday
    assert parse_deadline("by Friday", base) == date(2025, 3, 7)
    assert parse_deadline("tomorrow", base) == date(2025, 3, 4)
    assert parse_deadline("end of the month", base) == date(2025, 3, 31)
    assert parse_deadline("end of the week", base) == date(2025, 3, 7)
    assert parse_deadline("null", base) is None and parse_deadline(None, base) is None


def test_rule_based_fallbacks():
    chunk = build_chunks(UTTS)[0]
    d = decision_rules(chunk)
    assert len(d) == 1 and "beta" in d[0]["text"]
    a = action_rules(chunk, date(2025, 3, 3))
    assert len(a) == 1 and a[0]["assignee"] == "Ravi" and a[0]["deadline"] == date(2025, 3, 7)


def test_llm_output_is_normalised_and_hallucinations_dropped():
    chunks = build_chunks(UTTS)
    reply = ('[{"decision": "Launch the beta on the first of March", "speaker": "Priya", "time": "00:00:02"},'
             ' {"decision": "Acquire a competitor company for ten million", "speaker": "Ravi", "time": "00:00:07"}]')
    out = extract_decisions(FakeLLM(reply), chunks)
    assert [d["text"] for d in out] == ["Launch the beta on the first of March"]

    reply = '[{"task": "Send the revised budget", "assignee": "Ravi", "deadline": "by Friday", "time": "00:00:08"}]'
    acts = extract_action_items(FakeLLM(reply), chunks, date(2025, 3, 3))
    assert acts[0]["assignee"] == "Ravi" and acts[0]["deadline"] == date(2025, 3, 7)


def test_unparseable_llm_output_falls_back_to_rules():
    out = extract_decisions(FakeLLM("I could not do it"), build_chunks(UTTS))
    assert len(out) == 1


def test_dedupe_and_grounded():
    items = [{"text": "Launch beta in March"}, {"text": "launch beta in march."}, {"text": "Hire two engineers"}]
    assert len(dedupe(items, "text")) == 2
    assert grounded("launch the beta", "we will launch the beta soon") and not grounded("sell the company", "hello there")


def test_chunking_keeps_order_and_limits_size():
    utts = [{"start": i, "end": i + 1, "speaker_name": "A", "text": "word " * 40} for i in range(10)]
    chunks = build_chunks(utts, max_words=100)
    assert len(chunks) == 5 and chunks[1]["start_sec"] == 2
