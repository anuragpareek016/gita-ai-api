import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.api.shloka import HOTSPOT_LOCK, HOTSPOT_PATH, search_shlokas
from app.services.semantic_search import semantic_lookup_slokas


def clean_hotspot():
    if os.path.exists(HOTSPOT_PATH):
        os.remove(HOTSPOT_PATH)
    if os.path.exists(HOTSPOT_LOCK):
        os.remove(HOTSPOT_LOCK)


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

