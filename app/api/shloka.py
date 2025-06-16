import os
import json
import glob
from fastapi import APIRouter, HTTPException, Query

from ..services.ai import ask_gemini
from .concepts import CONCEPT_MAP, CONCEPT_DEFINITIONS
from .must_include import MUST_INCLUDE_SLOKAS

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "slok")
router = APIRouter(prefix="/shloka", tags=["Shloka"])


# --- HELPERS ---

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

def search_verses_for_keywords(all_words, data_dir):
    """
    Find all verses where *any* commentary (Hindi or English) contains a keyword.
    Return ALL commentaries for those shlokas (for Gemini to synthesize).
    """
    results = []
    files = glob.glob(os.path.join(data_dir, "bhagavadgita_chapter_*_slok_*.json"))
    for file_path in files:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        found = False
        # Search *all* commentaries for *any* keyword (regardless of language)
        for value in data.values():
            if isinstance(value, dict):
                for field in ("et", "ht"):
                    text = value.get(field, "")
                    if text and any(word.lower() in text.lower() for word in all_words):
                        found = True
        if found:
            parts = os.path.basename(file_path).replace(".json", "").split("_")
            chapter = int(parts[2])
            sloka = int(parts[4])
            commentary_list = extract_all_commentaries(data)
            snippet = " | ".join([entry['text'][:80] for entry in commentary_list if entry['text']])
            results.append({
                "chapter": chapter,
                "sloka": sloka,
                "commentaries": commentary_list,
                "snippet": snippet
            })
    return results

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
def get_shloka(chapter: int, sloka: int, lang: str = Query("all", description="Preferred language: 'hi', 'en', or 'all'")):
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
    Smart search: Finds all shlokas that include *any* synonym of user’s query (from CONCEPT_MAP).
    Uses both Hindi and English commentaries for matching!
    """
    def get_all_synonyms(query):
        query_lower = query.lower()
        found = set()
        for key, syns in CONCEPT_MAP.items():
            if key in query_lower or any(syn in query_lower for syn in syns):
                found.update(syns)
        found.update(query_lower.split())
        return found

    synonyms = get_all_synonyms(q)
    results = search_verses_for_keywords(synonyms, DATA_DIR)
    return {
        "query": q,
        "synonyms_used": list(synonyms),
        "count": len(results),
        "results": results
    }

@router.get("/ask/")
def ask_gita(
    q: str,
    lang: str = Query("auto", description="Preferred language: 'hi', 'en', or 'all' (default: auto-detect)"),
    authorwise: bool = Query(
        False, description="If True, show per-author breakdown. If False, synthesize as Krishna-like Madhav (default)."
    ),
):
    """
    Ask any life/Gita question and get an AI-powered answer using ALL Gita commentaries.
    - Synthesized Krishna-style (default), or per-author if requested.
    - ALWAYS uses both Hindi and English commentaries for deepest insight.
    - Gemini replies only in the requested language.
    """
    # 1. Detect language
    if lang == "auto":
        lang = detect_language(q)
    if lang not in ("hi", "en", "all"):
        lang = "all"

    # 2. Concept & synonym detection
    concepts = get_concepts_in_query(q, CONCEPT_MAP)
    all_words = collect_synonyms_for_concepts(concepts, CONCEPT_MAP)
    all_words.update(q.lower().split())

    # 3. Search context (ALL commentaries, not lang-filtered)
    keyword_matches = search_verses_for_keywords(all_words, DATA_DIR)
    already_in = {(k['chapter'], k['sloka']) for k in keyword_matches}
    gold_context = add_gold_slokas(concepts, MUST_INCLUDE_SLOKAS, already_in)

    # 4. Merge, trim for Gemini's token budget
    all_context = gold_context + [
        k for k in keyword_matches if (k['chapter'], k['sloka']) not in {(g['chapter'], g['sloka']) for g in gold_context}
    ]
    # MAX_SLOKAS = 100
    # top_context = all_context[:MAX_SLOKAS]  # Adjust as needed for Gemini context limit
    top_context = all_context

    # 5. Concept definitions
    definitions = [
        f"**{c.capitalize()}**: {CONCEPT_DEFINITIONS[c]}"
        for c in concepts if c in CONCEPT_DEFINITIONS
    ]
    definition_text = "\n".join(definitions)

    # 6. Custom prompt logic
    if authorwise:
        custom_prompt = (
            "For each shloka below, analyze and compare the commentary by each author individually. "
            "Present the key points for every commentator separately, pointwise and clearly. "
            "If a commentary is missing for an author, skip it. "
            "Answer in the requested language(s): Hindi, English, or both, as appropriate."
        )
    else:
        # THE KEY LINE: Synthesize ALL commentaries, regardless of language, but reply only in requested lang
        lang_instruction = {
            "hi": "सभी हिन्दी और अंग्रेजी टीकाओं के सार को समझकर उत्तर पूरी तरह हिंदी (देवनागरी लिपि) में दो। लेखक का नाम मत लो, सिर्फ एकीकृत, सहज और प्रेरणादायक उत्तर दो।",
            "en": "Carefully read and synthesize ALL Hindi and English commentaries below into ONE answer, ONLY in English. Do NOT mention author names. Give a unified, practical, Krishna-style response.",
            "all": "Present the answer in both English and Hindi, in separate sections."
        }[lang]
        custom_prompt = (
            f"{lang_instruction} "
            "Make the answer actionable, inspiring, and practical for daily life. "
            "Begin with a summary, then present the essence of the Gita's teaching, referencing relevant verses, and end with encouragement."
        )

    # 7. Call Gemini
    answer = ask_gemini(
        q=q,
        context=top_context,
        lang=lang,
        definition=definition_text,
        authorwise=authorwise,
        prompt=custom_prompt
    )

    return {
        "question": q,
        "lang_detected": lang,
        "concepts_detected": list(concepts),
        "definitions_used": definitions,
        # "context_used": top_context,
        "answer": answer
    }