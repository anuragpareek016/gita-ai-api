import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.api.shloka import (
    HOTSPOT_LOCK,
    HOTSPOT_PATH,
    ANSWER_CACHE_PATH,
    ANSWER_CACHE_LOCK,
    search_shlokas,
    ask_gita,
)
from app.services.semantic_search import semantic_lookup_slokas


def clean_hotspot():
    if os.path.exists(HOTSPOT_PATH):
        os.remove(HOTSPOT_PATH)
    if os.path.exists(HOTSPOT_LOCK):
        os.remove(HOTSPOT_LOCK)


def clean_answer_cache():
    if os.path.exists(ANSWER_CACHE_PATH):
        os.remove(ANSWER_CACHE_PATH)
    if os.path.exists(ANSWER_CACHE_LOCK):
        os.remove(ANSWER_CACHE_LOCK)


def test_search_cache_reused_same_query():
    clean_hotspot()
    resp1 = search_shlokas("anger duty")
    assert resp1["used_cache"] is False
    resp2 = search_shlokas("anger duty")
    assert resp2["used_cache"] is True


def test_search_cache_normalizes_query():
    clean_hotspot()
    search_shlokas("anger duty")
    resp = search_shlokas("Anger, duty!")
    assert resp["used_cache"] is True


def test_semantic_lookup_returns_pairs():
    results = semantic_lookup_slokas("duty", top_n=5)
    assert isinstance(results, list)
    assert results
    assert isinstance(results[0], tuple)


def test_answer_cache_reused(monkeypatch):
    clean_answer_cache()

    call_count = {"n": 0}

    def fake_gemini(**kwargs):
        call_count["n"] += 1
        return f"result {call_count['n']}"

    monkeypatch.setattr("app.api.shloka.ask_gemini", fake_gemini)
    monkeypatch.setattr("app.api.shloka.semantic_lookup_slokas", lambda q: [(1, 1)])
    monkeypatch.setattr("app.api.shloka.get_sloka_data", lambda ch, sl: {"chapter": ch, "sloka": sl, "commentaries": [], "snippet": ""})

    resp1 = ask_gita("What is duty?")
    assert resp1["answer"] == "result 1"

    resp2 = ask_gita("What is duty?")
    assert resp2["answer"] == "result 1"
    assert call_count["n"] == 1

