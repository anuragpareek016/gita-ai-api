import datetime
import os
import json
import glob
import time
import csv
import re
from collections import OrderedDict
from filelock import FileLock
from fastapi import APIRouter, HTTPException, Query

from ..services.ai import ask_gemini
from ..services.semantic_search import semantic_lookup_slokas
from .concepts import CONCEPT_MAP, CONCEPT_DEFINITIONS
from .must_include import MUST_INCLUDE_SLOKAS

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "slok")
TOTAL_SLOKAS = len(glob.glob(os.path.join(DATA_DIR, "bhagavadgita_chapter_*_slok_*.json")))
router = APIRouter(prefix="/shloka", tags=["Shloka"])

# Maximum number of slokas/commentaries to send to the AI service
# Can be overridden with the MAX_CONTEXT environment variable
MAX_CONTEXT = int(os.getenv("MAX_CONTEXT", "20"))


QUESTION_CACHE_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "question_cache.json"
)
ANSWER_CACHE_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "answer_cache.json"
)
QUESTION_CACHE_LOCK = os.path.join(
    os.path.dirname(__file__), "..", "data", "question_cache.json.lock"
)
ANSWER_CACHE_LOCK = os.path.join(
    os.path.dirname(__file__), "..", "data", "answer_cache.json.lock"
)

# --- HOTSPOT CACHE SETTINGS ---
HOTSPOT_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "hotspots.json")
HOTSPOT_LOCK = os.path.join(os.path.dirname(__file__), "..", "data", "hotspots.json.lock")
CACHE_SIZE = 1000

# --- NORMALIZATION SETTINGS ---
STOPWORDS = {
    "the", "is", "and", "or", "a", "an", "to", "of", "in", "on", "for",
    "with", "that", "this", "it", "as", "at", "by", "from"
}
TOKEN_RE = re.compile(r"[\w']+")

def tokenize(text):
    """Tokenize text, removing punctuation and stopwords."""
    return [w for w in TOKEN_RE.findall(text.lower()) if w and w not in STOPWORDS]

# --- HELPERS (old) ---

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

def normalize_question(q):
    return q.strip().lower()


def detect_language(text):
    for ch in text:
        if '\u0900' <= ch <= '\u097F':
            return "hi"
    return "en"

def extract_all_commentaries(data):
    """Return ALL commentaries for a sloka, in both Hindi and English."""
    result = []
    for key, value in data.items():
        if isinstance(value, dict):
            if value.get("et"):
                result.append({"author": value.get("author", key), "language": "en", "text": value["et"]})
            if value.get("ht"):
                result.append({"author": value.get("author", key), "language": "hi", "text": value["ht"]})
    return result

def aggregate_commentaries(data, lang="all"):
    commentaries = []
    for key, value in data.items():
        if isinstance(value, dict):
            if lang in ("all", "en") and value.get("et"):
                commentaries.append(f"{value.get('author', key)}: {value['et']}")
            if lang in ("all", "hi") and value.get("ht"):
                commentaries.append(f"{value.get('author', key)}: {value['ht']}")
    return "\n\n".join(commentaries)

def get_sloka_data(chapter, sloka):
    file_path = os.path.join(DATA_DIR, f"bhagavadgita_chapter_{chapter}_slok_{sloka}.json")
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        commentary_list = extract_all_commentaries(data)
        snippet = " | ".join([entry['text'][:80] for entry in commentary_list if entry['text']])
        return {
            "chapter": chapter,
            "sloka": sloka,
            "commentaries": commentary_list,
            "snippet": snippet
        }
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

# --- ADVANCED HOTSPOT CACHE SYSTEM ---

def load_hotspots():
    """Loads cache with stats and LRU from disk. Handles corruption gracefully."""
    try:
        with FileLock(HOTSPOT_LOCK, timeout=3):
            if os.path.exists(HOTSPOT_PATH):
                with open(HOTSPOT_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                cache_items = data.get("cache", [])
                # Reconstruct OrderedDict in saved order (LRU order)
                cache = OrderedDict(cache_items)
                stats = data.get("stats", {})
                return cache, stats
    except Exception as e:
        print(f"Cache load error: {e}")
    return OrderedDict(), {}

def save_hotspots(cache, stats):
    """Saves cache and stats to disk, keeping only CACHE_SIZE most recent entries."""
    try:
        with FileLock(HOTSPOT_LOCK, timeout=3):
            # Trim oldest entries if cache size exceeds limit
            while len(cache) > CACHE_SIZE:
                cache.popitem(last=False)
            with open(HOTSPOT_PATH, "w", encoding="utf-8") as f:
                json.dump({"cache": list(cache.items()), "stats": stats}, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Cache save error: {e}")

def keyword_to_cache_key(words):
    # Normalize: lower-case, strip spaces, sort and join (for consistent key)
    return "|".join(sorted(set(w.strip().lower() for w in words if w.strip())))

def add_stat(stats, key, hit):
    stat = stats.setdefault(key, {"hits": 0, "misses": 0})
    if hit:
        stat["hits"] += 1
    else:
        stat["misses"] += 1

def merge_sloka_lists(*lists):
    """Union of (chapter, sloka) pairs from all input lists."""
    out = set()
    for lst in lists:
        for tup in lst:
            out.add(tuple(tup))
    return list(out)

def search_all_slokas_for_keywords(keywords):
    """
    Slow path: Searches all shloka files for any of the given keywords (case-insensitive).
    Returns list of (chapter, sloka) tuples for matches.
    """
    results = set()
    for fname in glob.glob(os.path.join(DATA_DIR, "bhagavadgita_chapter_*_slok_*.json")):
        with open(fname, "r", encoding="utf-8") as f:
            data = json.load(f)
        for value in data.values():
            if isinstance(value, dict):
                for field in ("et", "ht"):
                    text = value.get(field, "")
                    if text and any(word in text.lower() for word in keywords):
                        # Extract chapter, sloka from filename
                        parts = os.path.basename(fname).replace(".json", "").split("_")
                        try:
                            ch, sl = int(parts[2]), int(parts[4])
                            results.add((ch, sl))
                        except Exception:
                            continue
    return list(results)

def fast_or_slow_lookup_shlokas(keywords):
    """
    Keyword lookup with caching:
    - Tries cache first for each keyword; if not found, searches all slokas and caches the result.
    - Returns combined list of (chapter, sloka) tuples for all keywords, plus hit/miss counts.
    """
    cache, stats = load_hotspots()
    keys = [keyword_to_cache_key([w]) for w in keywords]
    result_sets = {}
    hit_keys = []
    miss_keys = []
    # Determine which keys are cached vs missing
    for k in keys:
        if k in cache:
            hit_keys.append(k)
        else:
            miss_keys.append(k)
    # Retrieve cached results for hits
    for k in hit_keys:
        cache.move_to_end(k)  # update LRU order
        add_stat(stats, k, True)
        result_sets[k] = cache[k]
    # Perform slow search for any missing keys in one pass
    if miss_keys:
        for k in miss_keys:
            result_sets[k] = []
        # Search each sloka file once, checking all missing keywords
        for fname in sorted(glob.glob(os.path.join(DATA_DIR, "bhagavadgita_chapter_*_slok_*.json"))):
            with open(fname, "r", encoding="utf-8") as f:
                data = json.load(f)
            text_content = ""
            # Flatten content of the sloka (English + Hindi text) for keyword matching
            for value in data.values():
                if isinstance(value, dict):
                    et = value.get("et", "")
                    ht = value.get("ht", "")
                    if et:
                        text_content += " " + et.lower()
                    if ht:
                        text_content += " " + ht.lower()
                elif isinstance(value, str):
                    text_content += " " + value.lower()
            for k in miss_keys:
                if k in text_content:
                    parts = os.path.basename(fname).replace(".json", "").split("_")
                    try:
                        ch, sl = int(parts[2]), int(parts[4])
                        result_sets[k].append((ch, sl))
                    except Exception:
                        continue
        # Cache and record stats for misses
        for k in miss_keys:
            # Remove duplicates and sort by tuple for consistency (order not guaranteed)
            unique_pairs = list({tuple(x) for x in result_sets[k]})
            result_sets[k] = unique_pairs
            cache[k] = result_sets[k]
            add_stat(stats, k, False)
            cache.move_to_end(k)
    # Combine results from all keywords (union)
    combined_set = merge_sloka_lists(*result_sets.values())
    combined = combined_set
    # Persist updated cache and stats
    save_hotspots(cache, stats)
    # Logging: cache hits/misses and performance
    try:
        hit_count = len(hit_keys)
        miss_count = len(miss_keys)
        matched_count = len(combined)
        skipped_count = TOTAL_SLOKAS - matched_count
        hit_list_str = ", ".join(hit_keys) if hit_keys else "None"
        miss_list_str = ", ".join(miss_keys) if miss_keys else "None"
        print(f"[CACHE] Hits for {hit_count} keywords: {hit_list_str}; Misses for {miss_count} keywords: {miss_list_str}")
        if miss_count:
            print(f"[CACHE] Scanned {TOTAL_SLOKAS} sloka files for missing keywords.")
        else:
            print("[CACHE] No file scanning needed (all keywords served from cache).")
        print(f"[CACHE] {matched_count} slokas matched, {skipped_count} slokas skipped.")
    except Exception as e:
        print(f"[CACHE] Logging error: {e}")
    return combined, len(hit_keys), len(miss_keys)

def log_api_usage(question, user_name, keywords, cache_used, cached_sloka_count, elapsed_sec):
    log_path = os.path.join(os.path.dirname(__file__), "..", "data", "api_usage.log")
    log_exists = os.path.exists(log_path)
    with open(log_path, "a", encoding="utf-8", newline='') as logfile:
        writer = csv.writer(logfile)
        if not log_exists:
            writer.writerow([
                "timestamp", "user", "question", "keywords", "cache_used",
                "cached_sloka_count", "elapsed_sec"
            ])
        writer.writerow([
            datetime.datetime.now().isoformat(), user_name, question,
            "|".join(keywords), cache_used, cached_sloka_count, elapsed_sec
        ])

def add_gold_slokas(concepts, must_include_slokas, already_in=None):
    already_in = already_in or set()
    result = []
    for key in concepts:
        for ch, sl in must_include_slokas.get(key, []):
            if (ch, sl) not in already_in:
                file_path = os.path.join(DATA_DIR, f"bhagavadgita_chapter_{ch}_slok_{sl}.json")
                if os.path.exists(file_path):
                    with open(file_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    commentary_list = extract_all_commentaries(data)
                    snippet = " | ".join([entry['text'][:80] for entry in commentary_list if entry['text']])
                    result.append({
                        "chapter": ch,
                        "sloka": sl,
                        "commentaries": commentary_list,
                        "snippet": snippet
                    })
                    already_in.add((ch, sl))
    return result

# --- ROUTES ---

@router.get("/chapter/{chapter}")
def get_all_shlokas_in_chapter(chapter: int):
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
def get_shloka(
    chapter: int,
    sloka: int,
    lang: str = Query("all", description="Preferred language: 'hi', 'en', or 'all'")
):
    """
    Get all commentaries and data for a specific shloka by chapter and sloka number.
    """
    file_name = f"bhagavadgita_chapter_{chapter}_slok_{sloka}.json"
    file_path = os.path.join(DATA_DIR, file_name)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Shloka not found")
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    commentary_text = aggregate_commentaries(data, lang=lang)
    all_commentaries = extract_all_commentaries(data)
    return {
        "chapter": chapter,
        "sloka": sloka,
        "commentaries": commentary_text,
        "all_commentaries": all_commentaries,
        "all_data": data
    }

@router.get("/search/")
def search_shlokas(q: str):
    """
    Smart search: Finds all shlokas that include *any* synonym of the user’s query (English or Hindi).
    Uses persistent hotspot cache for fast repeated lookups.
    """
    start_time = time.time()
    def get_all_synonyms(query):
        query_lower = query.lower()
        found = set()
        for key, syns in CONCEPT_MAP.items():
            if key in query_lower or any(s in query_lower for s in syns):
                found.add(key)
                found.update(syns)
        for w in tokenize(query_lower):
            found.add(w)
        return found

    synonyms = get_all_synonyms(q)
    refs, hit_count, miss_count = fast_or_slow_lookup_shlokas(synonyms)
    results = []
    for ch, sl in refs:
        data = get_sloka_data(ch, sl)
        if data:
            results.append(data)
    elapsed_sec = round(time.time() - start_time, 3)
    used_cache = True if hit_count > 0 else False
    try:
        log_api_usage(question=q, user_name="SEARCH_API", keywords=list(synonyms), cache_used=used_cache, cached_sloka_count=len(results), elapsed_sec=elapsed_sec)
    except Exception as e:
        print(f"Usage log error (search): {e}")
    print(f"[SEARCH] Query '{q}' completed in {elapsed_sec} seconds. Found {len(results)} slokas.")
    return {
        "query": q,
        "synonyms_used": list(synonyms),
        "count": len(results),
        "used_cache": used_cache,
        "elapsed_sec": elapsed_sec,
        "results": results
    }

@router.get("/ask/")
def ask_gita(
    q: str,
    lang: str = Query("auto", description="Preferred language: 'hi', 'en', or 'all' (default: auto-detect)"),
    authorwise: bool = Query(
        False,
        description="If True, show per-author breakdown. If False, synthesize as Krishna-like Madhav (default)."
    ),
    user_name: str = Query("प्रिय आत्मन", description="User's name for personalized Krishna-style answer")
):
    """
    Ask any life/Gita question and get an AI-powered answer using ALL relevant Gita commentaries.
    Over time, this endpoint will optimize and trim the shloka set it uses for each unique question.
    """
    start_time = time.time()

    # 1. Detect language
    if lang == "auto":
        lang = detect_language(q)
    if lang not in ("hi", "en", "all"):
        lang = "all"

    # 2. Concept & synonym detection
    concepts = get_concepts_in_query(q, CONCEPT_MAP)
    all_words = collect_synonyms_for_concepts(concepts, CONCEPT_MAP)
    for w in tokenize(q):
        all_words.add(w)

    # 3. Smart, evolving cache per question
    normalized_q = normalize_question(q)
    question_cache = load_question_cache()
    now = datetime.datetime.now().isoformat()

    # --- Use the evolving shortlist if available ---
    if normalized_q in question_cache:
        sloka_stats = question_cache[normalized_q]
        # Keep only the top N most 'hit' and most recently used slokas
        sloka_stats_sorted = sorted(
            sloka_stats,
            key=lambda s: (-s['hits'], s.get('last_used', '')),
            reverse=False
        )
        shortlist = sloka_stats_sorted[:max(20, min(len(sloka_stats_sorted), 60))]
        shloka_refs = [(s['chapter'], s['sloka']) for s in shortlist]
        used_question_cache = True
    else:
        # First run: use semantic search to gather candidate slokas
        shloka_refs = semantic_lookup_slokas(q)
        if len(shloka_refs) < 20:
            fallback_refs, _, _ = fast_or_slow_lookup_shlokas(all_words)
            for ref in fallback_refs:
                if ref not in shloka_refs:
                    shloka_refs.append(ref)
        question_cache[normalized_q] = [
            {"chapter": ch, "sloka": sl, "hits": 1, "last_used": now}
            for ch, sl in shloka_refs
        ]
        save_question_cache(question_cache)
        used_question_cache = False

    # 4. Build the answer context as before
    keyword_matches = []
    for ch, sl in shloka_refs:
        data = get_sloka_data(ch, sl)
        if data:
            keyword_matches.append(data)
    already_in = {(k['chapter'], k['sloka']) for k in keyword_matches}
    gold_context = add_gold_slokas(concepts, MUST_INCLUDE_SLOKAS, already_in)
    all_context = gold_context + [
        k for k in keyword_matches
        if (k['chapter'], k['sloka']) not in {(g['chapter'], g['sloka']) for g in gold_context}
    ]
    top_context = all_context[:MAX_CONTEXT]  # You control the token window

    # 5. Update stats after every answer: bump hits/last_used for returned slokas
    if normalized_q in question_cache:
        found_ids = {(c["chapter"], c["sloka"]) for c in top_context}
        for sloka in question_cache[normalized_q]:
            if (sloka["chapter"], sloka["sloka"]) in found_ids:
                sloka["hits"] += 1
                sloka["last_used"] = now

        # === SMART PRUNING STEP ===
        # 1. Remove slokas with very low hits (less than or equal to 1)
        question_cache[normalized_q] = [
            sloka for sloka in question_cache[normalized_q] if sloka["hits"] > 1
        ]

        # 2. Always keep top 60 by hits/recentness (can get smaller over time)
        question_cache[normalized_q] = sorted(
            question_cache[normalized_q],
            key=lambda s: (-s['hits'], s.get('last_used', ''))
        )[:60]

        save_question_cache(question_cache)

    # 6. Concept definitions for context (if any)
    definitions = [
        f"**{c.capitalize()}**: {CONCEPT_DEFINITIONS[c]}"
        for c in concepts if c in CONCEPT_DEFINITIONS
    ]
    definition_text = "\n".join(definitions)

    # 7. Invoke AI service (Gemini) for answer synthesis (with answer cache)
    answer_cache = load_answer_cache()
    if normalized_q in answer_cache:
        answer = answer_cache[normalized_q]
    else:
        answer = ask_gemini(
            q=q,
            context=top_context,
            lang=lang,
            definition=definition_text,
            authorwise=authorwise,
            user_name=user_name,
        )
        answer_cache[normalized_q] = answer
        save_answer_cache(answer_cache)

    elapsed_sec = round(time.time() - start_time, 3)
    # --- LOG USAGE ---
    try:
        log_api_usage(
            question=q,
            user_name=user_name,
            keywords=list(all_words),
            cache_used=used_question_cache,
            cached_sloka_count=len(top_context),
            elapsed_sec=elapsed_sec
        )
    except Exception as e:
        print(f"Usage log error (ask): {e}")
    print(f"[ASK] Processed question '{q}' in {elapsed_sec} seconds (lang: {lang}, cache_used: {used_question_cache}, slokas_matched: {len(top_context)})")
    return {
        "question": q,
        "lang_detected": lang,
        "concepts_detected": list(concepts),
        "definitions_used": definitions,
        "used_cache": used_question_cache,
        "cached_sloka_count": len(top_context),
        "elapsed_sec": elapsed_sec,
        "answer": answer
    }

# --- DEV: Hotspot cache stats route (optional) ---
@router.get("/hotspot_stats/")
def get_hotspot_stats():
    _, stats = load_hotspots()
    return sorted(stats.items(), key=lambda x: x[1]["hits"], reverse=True)
