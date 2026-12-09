# shloka.py
import datetime
import os
import json
import glob
import time
import csv
import re
import random
from collections import OrderedDict
from filelock import FileLock
from fastapi import APIRouter, HTTPException, Query, Depends, Header # Added Header and Depends
from typing import Optional, List

# Local application imports
from ..services.ai import ask_gemini, ask_gemini_no_context
from ..services.semantic_search import semantic_lookup_slokas
from .must_include import MUST_INCLUDE_SLOKAS
# Import your new Firebase Admin utils and API key auth
from ..services.firebase_admin_utils import api_key_auth # Corrected import path for firebase_admin_utils

# --- Load all necessary data once at startup ---
INVERTED_INDEX_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "inverted_index.json")
CONCEPT_MAP_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "concept_map.json")
CONCEPT_DEFS_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "concept_definitions.json")

try:
    with open(INVERTED_INDEX_PATH, "r", encoding="utf-8") as f:
        INVERTED_INDEX = json.load(f)
    print("Successfully loaded the inverted index.")
except FileNotFoundError:
    INVERTED_INDEX = {}
    print("Warning: inverted_index.json not found. Keyword search will be disabled.")

try:
    with open(CONCEPT_MAP_PATH, "r", encoding="utf-8") as f:
        CONCEPT_MAP = json.load(f)
    print("Successfully loaded concept_map.json.")
except FileNotFoundError:
    CONCEPT_MAP = {}
    print("Warning: concept_map.json not found.")

try:
    with open(CONCEPT_DEFS_PATH, "r", encoding="utf-8") as f:
        CONCEPT_DEFINITIONS = json.load(f)
    print("Successfully loaded concept_definitions.json.")
except FileNotFoundError:
    CONCEPT_DEFINITIONS = {}
    print("Warning: concept_definitions.json not found.")

# --- Global Configurations & Paths ---
DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "slok")
CHAPTER_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "chapter")
router = APIRouter(prefix="/shloka", tags=["Shloka"])
MAX_CONTEXT = int(os.getenv("MAX_CONTEXT", "20"))
QUESTION_CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "question_cache.json")
ANSWER_CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "answer_cache.json")
QUESTION_CACHE_LOCK = os.path.join(os.path.dirname(__file__), "..", "data", "question_cache.json.lock")
ANSWER_CACHE_LOCK = os.path.join(os.path.dirname(__file__), "..", "data", "answer_cache.json.lock")
HOTSPOT_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "hotspots.json")
HOTSPOT_LOCK = os.path.join(os.path.dirname(__file__), "..", "data", "hotspots.json.lock")
CACHE_SIZE = 1000

# --- Text Processing Utilities ---
STOPWORDS = {
    "the", "is", "and", "or", "a", "an", "to", "of", "in", "on", "for",
    "with", "that", "this", "it", "as", "at", "by", "from", "tell", "me",
    "what", "about", "meaning", "can", "you", "please", "why"
}
TOKEN_RE = re.compile(r"[\w']+")


def tokenize(text):
    return [w for w in TOKEN_RE.findall(text.lower()) if w and w not in STOPWORDS]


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


# --- Reliable Cache Handling Functions (keep them as is) ---
def load_question_cache():
    try:
        with FileLock(QUESTION_CACHE_LOCK, timeout=3):
            if os.path.exists(QUESTION_CACHE_PATH):
                with open(QUESTION_CACHE_PATH, "r", encoding="utf-8") as f:
                    return json.load(f)
    except Exception as e:
        print(f"Question cache load error: {e}")
    return {}


def save_question_cache(cache):
    try:
        with FileLock(QUESTION_CACHE_LOCK, timeout=3):
            with open(QUESTION_CACHE_PATH, "w", encoding="utf-8") as f:
                json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Question cache save error: {e}")


def load_answer_cache():
    try:
        with FileLock(ANSWER_CACHE_LOCK, timeout=3):
            if os.path.exists(ANSWER_CACHE_PATH):
                with open(ANSWER_CACHE_PATH, "r", encoding="utf-8") as f:
                    return json.load(f)
    except Exception as e:
        print(f"Answer cache load error: {e}")
    return {}


def save_answer_cache(cache):
    try:
        with FileLock(ANSWER_CACHE_LOCK, timeout=3):
            with open(ANSWER_CACHE_PATH, "w", encoding="utf-8") as f:
                json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Answer cache save error: {e}")


def load_hotspots():
    try:
        with FileLock(HOTSPOT_LOCK, timeout=3):
            if os.path.exists(HOTSPOT_PATH):
                with open(HOTSPOT_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                cache_items = data.get("cache", [])
                cache = OrderedDict(cache_items)
                stats = data.get("stats", {})
                return cache, stats
    except Exception as e:
        print(f"Cache load error: {e}")
    return OrderedDict(), {}


def save_hotspots(cache, stats):
    try:
        with FileLock(HOTSPOT_LOCK, timeout=3):
            while len(cache) > CACHE_SIZE:
                cache.popitem(last=False)
            with open(HOTSPOT_PATH, "w", encoding="utf-8") as f:
                json.dump({"cache": list(cache.items()), "stats": stats}, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Cache save error: {e}")


# --- Cost-Saving and User Experience Functions ---
def normalize_question(q: str, lang: str, authorwise: bool) -> str:
    """Creates a comprehensive, order-independent cache key."""
    words = TOKEN_RE.findall(q.lower())
    keywords = sorted([word for word in words if word and word not in STOPWORDS])
    key_parts = ["|".join(keywords), f"lang={lang}", f"authorwise={str(authorwise).lower()}"]
    return "|".join(key_parts)


def spin_text(text):
    """Parses spintax to create dynamic, non-repetitive answers."""
    pattern = re.compile(r'{([^{}]*)}')
    while True:
        match = pattern.search(text)
        if not match:
            break
        options = match.group(1).split('|')
        choice = random.choice(options)
        text = text[:match.start()] + choice + text[match.end():]
    return text


# --- Data Extraction and Processing Helpers ---
def detect_language(text):
    for ch in text:
        if '\u0900' <= ch <= '\u097F':
            return "hi"
    return "en"


def extract_all_commentaries(data):
    """Correctly extracts all commentaries from a shloka data object."""
    result = []
    author_keys = [
        "tej",
        "siva",
        "purohit",
        "chinmay",
        "san",
        "adi",
        "gambir",
        "madhav",
        "anand",
        "rams",
        "raman",
        "abhinav",
        "sankar",
        "jaya",
        "vallabh",
        "ms",
        "srid",
        "dhan",
        "venkat",
        "puru",
        "neel",
        "prabhu"
    ]
    for key, value in data.items():
        if key in author_keys and isinstance(value, dict):
            author_name = value.get("author", key.title())
            if value.get("et"):
                result.append({"author_key": key, "author": author_name, "type": "et", "text": value["et"]})
            if value.get("ht"):
                result.append({"author_key": key, "author": author_name, "type": "ht", "text": value["ht"]})
            if value.get("ec"):  # NEW: Extract English Commentary Content
                result.append({"author_key": key, "author": author_name, "type": "ec", "text": value["ec"]})
            if value.get("hc"):  # NEW: Extract Hindi Commentary Content
                result.append({"author_key": key, "author": author_name, "type": "hc", "text": value["hc"]})
            if value.get("sc"):  # NEW: Extract Sanskrit Commentary
                result.append({"author_key": key, "author": author_name, "type": "sc", "text": value["sc"]})
    return result


def get_sloka_data(chapter, sloka):
    file_path = os.path.join(DATA_DIR, f"bhagavadgita_chapter_{chapter}_slok_{sloka}.json")
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


# NEW: Function to get chapter data
def get_chapter_data(chapter: int):
    file_path = os.path.join(CHAPTER_DATA_DIR, f"bhagavadgita_chapter_{chapter}.json")
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def get_concepts_in_query(q, concept_map):
    q_lower = q.lower()
    found = set()
    for k, syns in concept_map.items():
        if k in q_lower or any(s in q_lower for s in syns):
            found.add(k)
    return found


def collect_synonyms_for_concepts(concepts, concept_map):
    all_words = set()
    for key in concepts:
        all_words.add(key)
        all_words.update(concept_map.get(key, []))
    return all_words


def fast_keyword_lookup(keywords):
    """Performs a fast lookup using the pre-computed inverted index."""
    found_shlokas = set()
    normalized_keywords = {k.lower() for k in keywords}
    for keyword in normalized_keywords:
        if keyword in INVERTED_INDEX:
            for shloka_ref in INVERTED_INDEX[keyword]:
                found_shlokas.add(tuple(shloka_ref))
    return list(found_shlokas)


def log_api_usage(question, user_name, keywords, cache_used, cached_sloka_count, elapsed_sec):
    log_path = os.path.join(os.path.dirname(__file__), "..", "data", "api_usage.log")
    log_exists = os.path.exists(log_path)
    with open(log_path, "a", encoding="utf-8", newline='') as logfile:
        writer = csv.writer(logfile)
        if not log_exists:
            writer.writerow(
                ["timestamp", "user", "question", "keywords", "cache_used", "cached_sloka_count", "elapsed_sec"])
        writer.writerow([datetime.datetime.now().isoformat(), user_name, question, "|".join(keywords), cache_used,
                         cached_sloka_count, elapsed_sec])


def add_gold_slokas(concepts, must_include_slokas, already_in=None):
    already_in = already_in or set()
    result = []
    for key in concepts:
        for ch, sl in must_include_slokas.get(key, []):
            if (ch, sl) not in already_in:
                data = get_sloka_data(ch, sl)
                if data:
                    all_comms = extract_all_commentaries(data)
                    result.append({"chapter": ch, "sloka": sl, "commentaries": all_comms,
                                   "snippet": " | ".join([c["text"][:80] for c in all_comms if c.get("text")])})
                    already_in.add((ch, sl))
    return result


# =================================================================================
# --- API ROUTES (with API Key Authentication) ---
# =================================================================================

# All API endpoints will now use the api_key_auth dependency
# FastAPI will automatically call this dependency before the endpoint function executes.
# If authentication or rate limiting fails, HTTPException will be raised.

@router.get("/chapter/{chapter}")
def get_all_shlokas_in_chapter(chapter: int,
                                authors: Optional[str] = Query(None, description="Comma-separated author keys to filter commentaries"),
                                auth_data: dict = Depends(api_key_auth)): # Dependency added
    pattern = os.path.join(DATA_DIR, f"bhagavadgita_chapter_{chapter}_slok_*.json")
    file_list = sorted(glob.glob(pattern))
    if not file_list:
        raise HTTPException(status_code=404, detail="No shlokas found for this chapter")

    shlokas_response = []
    requested_authors = {author.strip().lower() for author in authors.split(',')} if authors else None

    for file_path in file_list:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        try:
            slok_num_str = os.path.basename(file_path).split('_slok_')[-1].split('.')[0]
            slok_num = int(slok_num_str)

            all_commentaries = extract_all_commentaries(data)

            if requested_authors:
                filtered_commentaries = [
                    comm for comm in all_commentaries
                    if comm["author_key"] in requested_authors
                ]
            else:
                filtered_commentaries = all_commentaries

            clean_shloka = {
                "verse": slok_num,
                "text": data.get("slok"),
                "transliteration": data.get("transliteration"),
                "commentaries": filtered_commentaries
            }
            shlokas_response.append(clean_shloka)

        except (ValueError, IndexError):
            print(f"Warning: Could not parse shloka number from filename {file_path}")
            continue

    return {"chapter": chapter, "shlokas": shlokas_response}


@router.get("/chapter/{chapter}/description")
def get_chapter_description(chapter: int,
                            lang: str = Query("en", description="Language for the summary (en/hi)"),
                            auth_data: dict = Depends(api_key_auth)): # Dependency added
    chapter_data = get_chapter_data(chapter)
    if not chapter_data:
        raise HTTPException(status_code=404, detail=f"Chapter {chapter} data not found.")

    summary = chapter_data.get("summary", {})
    description = summary.get(lang)

    if not description:
        raise HTTPException(status_code=404, detail=f"Description for chapter {chapter} in language '{lang}' not found.")

    return {
        "chapter_number": chapter,
        "name": chapter_data.get("name"),
        "translation": chapter_data.get("translation"),
        "transliteration": chapter_data.get("transliteration"),
        "verses_count": chapter_data.get("verses_count"),
        "meaning": chapter_data.get("meaning", {}).get(lang),
        "description": description
    }


@router.get("/{chapter}/{verse}")
def get_shloka(chapter: int, verse: int,
               authors: Optional[str] = Query(None, description="Comma-separated author keys (e.g., sankar,ramanuj)"),
               auth_data: dict = Depends(api_key_auth)): # Dependency added
    data = get_sloka_data(chapter, verse)
    if not data:
        raise HTTPException(status_code=404, detail="Shloka not found")

    all_commentaries = extract_all_commentaries(data)

    if authors:
        requested_authors = {author.strip().lower() for author in authors.split(',')}
        filtered_commentaries = [comm for comm in all_commentaries if
                                 comm["author_key"] in requested_authors]
    else:
        filtered_commentaries = all_commentaries

    return {
        "chapter": chapter,
        "verse": verse,
        "sloka": data.get("slok"),
        "transliteration": data.get("transliteration"),
        "commentaries": filtered_commentaries
    }


@router.get("/search/")
def search_shlokas(q: str, auth_data: dict = Depends(api_key_auth)): # Dependency added
    start_time = time.time()
    synonyms = collect_synonyms_for_concepts(get_concepts_in_query(q, CONCEPT_MAP), CONCEPT_MAP)
    for w in tokenize(q):
        synonyms.add(w)

    refs = fast_keyword_lookup(synonyms)

    results = []
    for ch, sl in sorted(refs):
        data = get_sloka_data(ch, sl)
        if data:
            clean_result = {
                "chapter": ch,
                "sloka_number": sl,
                "text": data.get("slok"),
                "transliteration": data.get("transliteration"),
                "commentaries": extract_all_commentaries(data)
            }
            results.append(clean_result)

    user_id_from_auth = auth_data.get("user_id", "unknown_user") # Get user ID from auth_data
    elapsed_sec = round(time.time() - start_time, 3)
    log_api_usage(question=q, user_name=user_id_from_auth, keywords=list(synonyms), cache_used=True,
                  cached_sloka_count=len(results), elapsed_sec=elapsed_sec)

    print(f"[SEARCH] Query '{q}' completed in {elapsed_sec} seconds for user {user_id_from_auth}.")
    return {"query": q, "synonyms_used": list(synonyms), "count": len(results), "elapsed_sec": elapsed_sec,
            "results": results}


@router.get("/ask/")
def ask_gita(q: str = Query(..., description="User's question"),
             lang: str = Query("auto", description="Response language"),
             authorwise: bool = Query(False, description="Author-wise breakdown"),
             user_name: str = Query("प्रिय आत्मन", description="User's name"),
             auth_data: dict = Depends(api_key_auth)): # Dependency added
    start_time = time.time()
    if lang == "auto":
        lang = detect_language(q)
    if lang not in ("hi", "en", "all"):
        lang = "en"

    normalized_q = normalize_question(q, lang, authorwise)

    answer_cache = load_answer_cache()
    if normalized_q in answer_cache:
        print(f"[ASK] Answer cache HIT for key: '{normalized_q}'")
        generic_answer = answer_cache[normalized_q]
        spun_answer = spin_text(generic_answer)
        final_answer = spun_answer.replace("[GREETING_NAME]", user_name)
        user_id_from_auth = auth_data.get("user_id", user_name) # Get user ID from auth_data
        log_api_usage(question=q, user_name=user_id_from_auth, keywords=[], cache_used=True,
                      cached_sloka_count=0, elapsed_sec=round(time.time() - start_time, 3))
        return {"question": q, "lang_detected": lang, "used_cache": True, "answer": final_answer,
                "elapsed_sec": round(time.time() - start_time, 3)}

    print(f"[ASK] Answer cache MISS for key: '{normalized_q}'")

    shloka_refs = semantic_lookup_slokas(q)

    if not shloka_refs:
        print(f"[ASK] No relevant shlokas found for '{q}'. Switching to no-context mode.")
        generic_answer = ask_gemini_no_context(q=q, lang=lang)
        final_answer = generic_answer.replace("[GREETING_NAME]", user_name)
        answer_cache[normalized_q] = generic_answer
        save_answer_cache(answer_cache)
        user_id_from_auth = auth_data.get("user_id", user_name) # Get user ID from auth_data
        log_api_usage(question=q, user_name=user_id_from_auth, keywords=[], cache_used=False,
                      cached_sloka_count=0, elapsed_sec=round(time.time() - start_time, 3))
        return {"question": q, "lang_detected": lang, "answer": final_answer, "used_cache": False,
                "elapsed_sec": round(time.time() - start_time, 3)}

    print(f"[ASK] Found {len(shloka_refs)} relevant shlokas. Proceeding with context-based answer.")

    concepts = get_concepts_in_query(q, CONCEPT_MAP)
    all_words = collect_synonyms_for_concepts(concepts, CONCEPT_MAP)
    for w in tokenize(q):
        all_words.add(w)

    question_cache = load_question_cache()
    now = datetime.datetime.now().isoformat()

    context_shlokas = []
    for ch, sl in shloka_refs:
        data = get_sloka_data(ch, sl)
        if data:
            context_shlokas.append({"chapter": ch, "sloka": sl, "commentaries": extract_all_commentaries(data)})

    already_in = {(k['chapter'], k['sloka']) for k in context_shlokas}
    gold_context = add_gold_slokas(concepts, MUST_INCLUDE_SLOKAS, already_in)
    all_context = gold_context + [k for k in context_shlokas if
                                  (k['chapter'], k['sloka']) not in {(g['chapter'], g['sloka']) for g in gold_context}]
    top_context = all_context[:MAX_CONTEXT]

    definitions = [f"**{c.capitalize()}**: {CONCEPT_DEFINITIONS.get(c, 'No definition available.')}" for c in concepts]
    definition_text = "\n".join(definitions)

    generic_answer = ask_gemini(q=q, context=top_context, lang=lang, definition=definition_text, authorwise=authorwise)
    answer_cache[normalized_q] = generic_answer
    save_answer_cache(answer_cache)
    final_answer = generic_answer.replace("[GREETING_NAME]", user_name)

    elapsed_sec = round(time.time() - start_time, 3)
    user_id_from_auth = auth_data.get("user_id", user_name) # Get user ID from auth_data
    log_api_usage(question=q, user_name=user_id_from_auth, keywords=list(all_words), cache_used=False,
                  cached_sloka_count=len(top_context), elapsed_sec=elapsed_sec)

    print(f"[ASK] Processed question '{q}' in {elapsed_sec} seconds (context-based) for user {user_id_from_auth}.")
    return {"question": q, "lang_detected": lang, "concepts_detected": list(concepts), "definitions_used": definitions,
            "used_cache": False, "cached_sloka_count": len(top_context), "elapsed_sec": elapsed_sec,
            "answer": final_answer}