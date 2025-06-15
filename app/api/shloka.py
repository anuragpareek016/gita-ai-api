import os
import json
import random
import glob

from fastapi import APIRouter, HTTPException

from ..services.ai import ask_gemini
from .concepts import CONCEPT_MAP, CONCEPT_DEFINITIONS
from .must_include import MUST_INCLUDE_SLOKAS

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "slok")
router = APIRouter(prefix="/shloka", tags=["Shloka"])

def flatten_to_text(value):
    if isinstance(value, str):
        return value
    elif isinstance(value, dict):
        return " ".join(flatten_to_text(v) for v in value.values())
    elif isinstance(value, list):
        return " ".join(flatten_to_text(v) for v in value)
    elif isinstance(value, int) or isinstance(value, float):
        return str(value)
    else:
        return ""

def get_sloka_data(chapter, sloka):
    file_path = os.path.join(DATA_DIR, f"bhagavadgita_chapter_{chapter}_slok_{sloka}.json")
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        snippet = " ".join(flatten_to_text(v) for v in data.values())[:300]
        return {
            "chapter": chapter,
            "sloka": sloka,
            "snippet": snippet
        }
    return None

def get_concepts_in_query(q, concept_map):
    """
    Find all concept keys from CONCEPT_MAP present in the query (key or any synonym).
    """
    q_lower = q.lower()
    found = set()
    for k, syns in concept_map.items():
        if k in q_lower or any(s in q_lower for s in syns):
            found.add(k)
    return found

def collect_synonyms_for_concepts(concepts, concept_map):
    """
    Collect all synonyms for detected concepts (plus keys).
    """
    all_words = set()
    for key in concepts:
        all_words.add(key)
        all_words.update(concept_map.get(key, []))
    return all_words

def search_verses_for_keywords(all_words, data_dir):
    """
    Find all verses with any synonym present (case-insensitive).
    """
    results = []
    files = glob.glob(os.path.join(data_dir, "bhagavadgita_chapter_*_slok_*.json"))
    for file_path in files:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        combined = " ".join(str(v).lower() for v in data.values())
        if any(word.lower() in combined for word in all_words):
            parts = os.path.basename(file_path).replace(".json", "").split("_")
            chapter = int(parts[2])
            sloka = int(parts[4])
            results.append({
                "chapter": chapter,
                "sloka": sloka,
                "snippet": combined[:300],
            })
    return results

def add_gold_slokas(concepts, must_include_slokas, get_sloka_data_func, already_in=None):
    """
    Ensure must-include (gold) slokas are present (avoiding duplicates).
    """
    already_in = already_in or set()
    result = []
    for key in concepts:
        for ch, sl in must_include_slokas.get(key, []):
            if (ch, sl) not in already_in:
                item = get_sloka_data_func(ch, sl)
                if item:
                    result.append(item)
                    already_in.add((ch, sl))
    return result

@router.get("/chapter/{chapter}")
def get_all_shlokas_in_chapter(chapter: int):
    """
    Get all shlokas and commentaries for a specific chapter.
    """
    pattern = os.path.join(DATA_DIR, f"bhagavadgita_chapter_{chapter}_slok_*.json")
    file_list = sorted(glob.glob(pattern))
    if not file_list:
        raise HTTPException(status_code=404, detail="No shlokas found for this chapter")
    shlokas = []
    for file_path in file_list:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        slok_num = int(file_path.split("_slok_")[-1].replace(".json", ""))
        shlokas.append({
            "sloka": slok_num,
            "data": data
        })
    return {
        "chapter": chapter,
        "shlokas": shlokas
    }

@router.get("/{chapter}/{sloka}")
def get_shloka(chapter: int, sloka: int):
    """
    Get all commentaries for a specific shloka by chapter and slok number.
    """
    file_name = f"bhagavadgita_chapter_{chapter}_slok_{sloka}.json"
    file_path = os.path.join(DATA_DIR, file_name)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Shloka not found")
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {
        "chapter": chapter,
        "sloka": sloka,
        "data": data
    }

@router.get("/search/")
def search_shlokas(q: str):
    """
    Smart search: Matches all shlokas that include *any* synonym of user’s query (from CONCEPT_MAP).
    """
    def get_all_synonyms(query):
        query_lower = query.lower()
        found = set()
        for key, syns in CONCEPT_MAP.items():
            if key in query_lower or any(syn in query_lower for syn in syns):
                found.update(syns)
        found.update(query_lower.split())
        return found

    results = []
    synonyms = get_all_synonyms(q)
    files = glob.glob(os.path.join(DATA_DIR, "bhagavadgita_chapter_*_slok_*.json"))
    for file_path in files:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        combined = " ".join(flatten_to_text(v) for v in data.values()).lower()
        if any(word in combined for word in synonyms):
            parts = os.path.basename(file_path).replace(".json", "").split("_")
            chapter = int(parts[2])
            sloka = int(parts[4])
            results.append({
                "chapter": chapter,
                "sloka": sloka,
                "match": combined[:500],
            })
    return {
        "query": q,
        "synonyms_used": list(synonyms),
        "count": len(results),
        "results": results
    }

@router.get("/ask/")
def ask_gita(q: str, lang: str = "en"):
    # Find which concepts are present in the query
    concepts = get_concepts_in_query(q, CONCEPT_MAP)
    # Collect all synonyms for keyword match
    all_words = set()
    for c in concepts:
        all_words.update(CONCEPT_MAP.get(c, []))
    all_words.update(q.lower().split())
    # Find matching verses by keyword
    keyword_matches = search_verses_for_keywords(all_words, DATA_DIR)
    already_in = {(k['chapter'], k['sloka']) for k in keyword_matches}
    # Add must-include gold shlokas
    gold_context = add_gold_slokas(concepts, MUST_INCLUDE_SLOKAS, get_sloka_data, already_in)
    all_context = gold_context + [
        k for k in keyword_matches if (k['chapter'], k['sloka']) not in {(g['chapter'], g['sloka']) for g in gold_context}
    ]
    top_context = all_context[:50]
    # Gather definitions for all present concepts
    definitions = []
    for c in concepts:
        if c in CONCEPT_DEFINITIONS:
            definitions.append(f"**{c.capitalize()}**: {CONCEPT_DEFINITIONS[c]}")
    definition_text = "\n".join(definitions)
    answer = ask_gemini(q, top_context, lang=lang, definition=definition_text)
    return {
        "question": q,
        "concepts_detected": list(concepts),
        "definitions_used": definitions,
        "context_used": top_context,
        "answer": answer
    }


