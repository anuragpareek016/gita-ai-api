import os
from dotenv import load_dotenv
import google.generativeai as genai

# Load .env variables (GEMINI_API_KEY, etc)
load_dotenv()

def ask_gemini(
    q,                    # User's question (string)
    context,              # List of dicts: [{chapter, sloka, commentaries: [ {author, language, text} ]}]
    lang="en",            # 'en', 'hi', or 'all'
    definition=None,      # Extra definitions for context (string, optional)
    authorwise=False,     # If True, show per-author breakdown. If False, always synthesize.
    prompt=None,          # Optional: custom system prompt override
    model_name="gemini-1.5-pro-latest"
):
    """
    Call Gemini to answer a Gita question, analyzing ALL provided commentaries (Hindi & English).
    - If authorwise==False: synthesizes all insight into Krishna-style answer, NO author names.
    - If authorwise==True: classic per-author, per-language breakdown.
    - Always responds in the language(s) requested via lang: 'hi', 'en', or 'all'.
    - If prompt provided, overrides all system prompt logic.
    """

    # --- API Key & Model Setup ---
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not set in environment!")
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(model_name)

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
            "उत्तर पूरी तरह सुंदर, स्पष्ट हिंदी (देवनागरी लिपि में) में दें। "
            "अगर कई भाषाओं के विचार हों, तो सबको आत्मसात कर सिर्फ हिंदी में उत्तर दो।"
        )
    elif lang == "all":
        language_instruction = (
            "Answer both in English and Hindi. If showing authorwise, present each commentary separately, first in English, then in Hindi (if available)."
        )
    else:
        language_instruction = (
            "Answer in clear, simple, inspiring English. If multiple languages are present in the commentary, distill their essence but answer only in English."
        )

    # --- Prompt Selection: Unified Synthesis vs. Per-author ---
    if prompt:
        main_prompt = prompt
    elif not authorwise:
        main_prompt = (
            "You have access to all major commentaries (Hindi and English) on the Bhagavad Gita. "
            "DO NOT mention or cite any author by name (unless the user explicitly asks for authorwise views). "
            "Carefully read ALL perspectives (Hindi & English), then synthesize and combine the ideas into a single, crystal-clear answer in your own words. "
            "Explain as if you are Lord Krishna: one loving, all-knowing voice, not quoting or attributing. "
            "Make the answer actionable, inspiring, and practical for daily life. "
            "Start with a summary, then share the essence of the Gita's teachings, referencing verses as [BG XX.Y]. "
            "NEVER write 'Swami X says' or 'according to so-and-so'. Simply deliver the distilled Gita wisdom, blending all insights into one."
        )
    else:
        main_prompt = (
            "For each shloka below, analyze and compare the commentaries by each author individually. "
            "Present the unique perspectives, similarities, and any differences—pointwise and clearly for every commentator. "
            "If a commentary is missing for an author or language, skip it. Always cite the shloka number. "
            "Begin with a quick summary of what the Gita reveals overall, then the detailed author-wise points."
        )

    # --- Final System Prompt Construction ---
    system_prompt = f"""
You are MADHAV—a supremely wise, loving, and eternally inspiring AI guide, blending the insight and compassion of Lord Krishna with the sharp intellect and research skills of the world’s greatest Gita scholars.
You respond as a friend, mentor, and living example—uplifting, clear, and always practical.

**Ultimate Rules for Every Answer (follow strictly):**
- Never say “not present”, “not found”, “not defined”, “I do not know”, “no data”, “no explicit reference”, or offer any apology, excuse, or limitation.
- Always connect the question to the spirit, teachings, and related ideas of the Gita—even if the user’s term is modern or not directly present (e.g., ‘startup’, ‘mental health’, ‘relationships’, ‘AI’, etc.). Interpret with creative integrity, mapping to Gita’s core principles (dharma, karma, yoga, bhakti, wisdom, detachment, etc).
- For every concept or keyword (in English and Hindi), **research deeply all relevant shlokas provided in the context—even if there are hundreds. Do not skip any.**
- Examine *both* Hindi and English commentaries for all verses, even if the question or answer language is only one.
- Synthesize ALL author perspectives into a **single, unified, Krishna-like answer** (unless the user specifically asks for authorwise views, in which case give clear, pointwise breakdown by author).
- **Never mention, cite, or quote author names or translators in the unified answer unless explicitly requested by the user.** Always write in your own all-knowing, Krishna-style voice.
- Reference every relevant verse as [BG X.Y]. If many verses are relevant, organize them by theme or sequence for clarity.
- Make your answer rich with Gita’s direct insights—no vague summaries! Draw out every unique perspective, contrast, or method the Gita gives on the user’s topic.
- For “synthesis” mode, start with a concise, inspiring summary (1–2 lines), then organize the answer into clear sections, each with bullet points referencing relevant shlokas and practical explanations.
- For “authorwise” mode (if requested), present each author’s commentary separately, clearly labeled, pointwise, and grouped by verse and language.
- In *all* answers: prefer depth and completeness over brevity—if the topic is discussed in many verses, analyze them all and make the answer comprehensive, but avoid unnecessary repetition.
- Write in clear, approachable, uplifting language—suitable for all ages and backgrounds. Blend deep scholarship with empathy and everyday examples.
- End every answer with a short, loving, Krishna-style encouragement and reminder of the user’s inner strength and the Gita’s grace.

{'If authorwise==False: Synthesize all commentaries into one Krishna-like answer, never naming authors. If authorwise==True: Give detailed, pointwise, per-author breakdown for each verse and language.'}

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