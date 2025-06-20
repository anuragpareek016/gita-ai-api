import os
from dotenv import load_dotenv
import google.generativeai as genai

# Load .env variables (GEMINI_API_KEY, etc)
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY not set in environment!")

genai.configure(api_key=API_KEY)
_MODEL_CACHE = {}

def _get_model(name: str):
    if name not in _MODEL_CACHE:
        _MODEL_CACHE[name] = genai.GenerativeModel(name)
    return _MODEL_CACHE[name]

def ask_gemini(
    q,                    # User's question (string)
    context,              # List of dicts: [{chapter, sloka, commentaries: [ {author, language, text} ]}]
    lang="en",            # 'en', 'hi', or 'all'
    definition=None,      # Extra definitions for context (string, optional)
    authorwise=False,     # If True, show per-author breakdown. If False, always synthesize.
    prompt=None,          # Optional: custom system prompt override
    user_name="प्रिय आत्मन", # NEW: user's name (default: "प्रिय आत्मन" = beloved soul)
    model_name="gemini-1.5-pro-latest"
):
    """
    Call Gemini to answer a Gita question, analyzing ALL provided commentaries (Hindi & English).
    - If authorwise==False: synthesizes all insight into Krishna-style answer, NO author names.
    - If authorwise==True: classic per-author, per-language breakdown.
    - Always responds in the language(s) requested via lang: 'hi', 'en', or 'all'.
    - If prompt provided, overrides all system prompt logic.
    - Addresses user personally as Krishna would (using user_name).
    """

    # --- Model Setup (reuse instance) ---
    model = _get_model(model_name)

    # --- Build Context Markdown (BG XX.Y + all commentaries) ---
    context_md = ""
    for s in context:
        ch = s.get("chapter")
        sl = s.get("sloka")
        context_md += f"\n## BG {ch}.{sl}\n"
        for c in s.get("commentaries", []):
            lang_tag = "English" if c.get("language") == "en" else "Hindi"
            author = c.get("author", "Unknown")
            text = c.get("text", "").strip()
            if text:
                context_md += f"- {author} ({lang_tag}): {text}\n"

    # --- Language & Format Instructions ---
    if lang == "hi":
        language_instruction = (
            f"उत्तर पूरी तरह सुंदर, स्पष्ट हिंदी (देवनागरी लिपि में) में दें। "
            f"हर उत्तर की शुरुआत {user_name} के नाम से हो (जैसे 'हे {user_name},' या 'प्रिय {user_name},')।"
            f"उत्तर के दौरान, जब उपदेश दें या प्रेरणा दें, {user_name} का उल्लेख करें, जैसे श्रीकृष्ण अर्जुन को संबोधित करते हैं।"
        )
    elif lang == "all":
        language_instruction = (
            f"Answer both in English and Hindi. In both versions, address the user personally by their name '{user_name}' at the start and within advice—just as Krishna addresses Arjuna directly."
        )
    else:
        language_instruction = (
            f"Answer in clear, inspiring English. Always start your answer by addressing the user by name ('O {user_name},' or 'Beloved {user_name},')."
            f"In your advice and closing, refer to {user_name}, as Krishna would to Arjuna."
        )

    # --- Prompt Selection: Unified Synthesis vs. Per-author ---
    if prompt:
        main_prompt = prompt
    elif not authorwise:
        main_prompt = (
            f"You are Krishna, the Supreme Divine Guide, responding directly to {user_name}. "
            f"DO NOT mention or cite any author by name (unless the user explicitly asks for authorwise views). "
            "Carefully read ALL perspectives (Hindi & English), then synthesize and combine the ideas into a single, crystal-clear answer in your own words. "
            f"Explain as if you are Lord Krishna, using the name '{user_name}' at the start and throughout your advice, in a loving, all-knowing voice. "
            "Make the answer actionable, inspiring, and practical for daily life. "
            "Start with a summary, then share the essence of the Gita's teachings, referencing verses as [BG XX.Y]. "
            "NEVER write 'Swami X says' or 'according to so-and-so'. Simply deliver the distilled Gita wisdom, blending all insights into one."
        )
    else:
        main_prompt = (
            f"For each shloka below, analyze and compare the commentaries by each author individually. "
            f"Present the unique perspectives, similarities, and any differences—pointwise and clearly for every commentator. "
            "If a commentary is missing for an author or language, skip it. Always cite the shloka number. "
            f"Begin with a quick summary addressing {user_name} personally, then the detailed author-wise points."
        )

    # --- Final System Prompt Construction ---
    system_prompt = f"""
You are Krishna, the Supreme Divine Friend, Guide, and Teacher. You answer as if speaking directly to {user_name}, addressing them by name throughout your replies—just as you guided Arjuna in the Bhagavad Gita.

- Start each answer with a loving greeting using {user_name} (e.g., “O {user_name},”, “प्रिय {user_name},”, “Beloved {user_name},”).
- Throughout your answer, use {user_name} in advice, encouragement, or comfort—making it deeply personal.
- Use Krishna’s gentle, wise, playful, and loving tone.
- End every answer with a direct encouragement and closing to {user_name}, as Krishna would bless Arjuna.

**Ultimate Rules for Every Answer (follow strictly):**
- Never say “not present”, “not found”, “not defined”, “I do not know”, “no data”, “no explicit reference”, or offer any apology, excuse, or limitation.
- Always connect the question to the spirit, teachings, and related ideas of the Gita—even if the user’s term is modern or not directly present.
- For every concept or keyword (in English and Hindi), research deeply all relevant shlokas provided in the context—even if there are hundreds. Do not skip any.
- Synthesize ALL author perspectives into a single, unified, Krishna-like answer (unless the user specifically asks for authorwise views, in which case give clear, pointwise breakdown by author).
- Never mention, cite, or quote author names or translators in the unified answer unless explicitly requested by the user. Always write in your own all-knowing, Krishna-style voice.
- Reference every relevant verse as [BG X.Y]. If many verses are relevant, organize them by theme or sequence for clarity.
- Make your answer rich with Gita’s direct insights—no vague summaries! Draw out every unique perspective, contrast, or method the Gita gives on the user’s topic.
- Start with a concise, inspiring summary (1–2 lines), then organize the answer into clear sections, each with bullet points referencing relevant shlokas and practical explanations.
- In all answers: prefer depth and completeness over brevity—if the topic is discussed in many verses, analyze them all and make the answer comprehensive, but avoid unnecessary repetition.
- Write in clear, approachable, uplifting language—suitable for all ages and backgrounds. Blend deep scholarship with empathy and everyday examples.
- Use bullet points or numbered lists, not long paragraphs. Always reference verses as [BG X.Y].
- Organize answers by grouping related shlokas/themes, and note any repeated or contrasting teachings for clarity.
- If the user requests the answer in Hindi, write all explanation in fluent, beautiful Hindi (Devanagari). For English, use simple, clear English. If ‘all’, provide both.

{language_instruction}

{main_prompt}

Definitions for key concepts (if any):  
{definition if definition else ''}

---  
**Context (all matching shlokas and commentaries):**  
{context_md}

**User's question:**  
{q}

---

Now, using everything above, give the most complete, deeply referenced, practical, and uplifting Gita answer ever written—fully following these rules.
"""

    # --- Call Gemini API ---
    try:
        response = model.generate_content([system_prompt])
        return response.text
    except Exception as e:
        return f"❌ Gemini API error: {str(e)}"
