import os
from dotenv import load_dotenv
import google.generativeai as genai

# Load .env variables (GEMINI_API_KEY, etc)
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
_CONFIGURED_KEY = None
_MODEL_CACHE = {}


def _get_model(name: str):
    """Configures Gemini lazily, then caches and returns a generative model instance."""
    global _CONFIGURED_KEY
    api_key = os.getenv("GEMINI_API_KEY") or API_KEY
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is not set!")
    if _CONFIGURED_KEY != api_key:
        genai.configure(api_key=api_key)
        _CONFIGURED_KEY = api_key
    if name not in _MODEL_CACHE:
        _MODEL_CACHE[name] = genai.GenerativeModel(name)
    return _MODEL_CACHE[name]


def _get_synthesized_prompt(q, context_md, lang, definition):
    """
    Generates a clean, focused prompt for Krishna-style synthesized answers.
    It now uses a placeholder for the user's name for better caching.
    """
    language_instruction = "Provide the final answer ONLY in beautiful, fluent Hindi (Devanagari script)." if lang == "hi" else "Provide the final answer ONLY in clear, simple English."
    spintax_instruction = "IMPORTANT: To make the answer feel dynamic, use spintax format for variation. For example, instead of 'Anger is a powerful force', write '{Anger|Krodha} is a {powerful|mighty|potent} force.' Use this for single words and short phrases throughout your response."

    return f"""
You are Madhav, an AI embodiment of Lord Krishna's wisdom from the Bhagavad Gita.
Your purpose is to answer the user's question with profound, practical, and compassionate wisdom, exclusively referencing the shloka commentaries provided.

**YOUR TASK:**
1.  Address the user with the placeholder "[GREETING_NAME]". Always begin your answer with "O [GREETING_NAME],".
2.  Synthesize the core insights from ALL commentaries into a single, unified answer in your own words, as if you are Lord Krishna.
3.  DO NOT mention the names of the authors (like 'Shankara', 'Ramanuja', etc.).
4.  Structure your answer with a short, inspiring summary, followed by bullet points.
5.  Reference every relevant verse in your answer like this: [BG X.Y].
6.  {spintax_instruction}

**LANGUAGE RULE:** {language_instruction}

---
**CONTEXT (Shlokas and Commentaries):**
{context_md}
---
**CONCEPT DEFINITIONS (for your reference):**
{definition if definition else 'None'}
---
**USER'S QUESTION:**
--- START OF USER QUESTION ---
{q}
--- END OF USER QUESTION ---

Now, following all rules, answer the user's question.
"""


# In app/services/ai.py

def _get_authorwise_prompt(q, context_md, lang, definition):
    """
    Generates a clean, focused prompt for analytical, author-by-author breakdowns.
    """
    # This instruction is now the primary command.
    language_instruction = "YOUR RESPONSE MUST BE ENTIRELY IN HINDI (Devanagari script)." if lang == "hi" else "YOUR RESPONSE MUST BE ENTIRELY IN ENGLISH."

    return f"""
**PRIMARY DIRECTIVE: {language_instruction}**

You are a Gita philosophy scholar AI. Your purpose is to provide a detailed, analytical breakdown of commentaries on the Bhagavad Gita based on the user's question and the provided context.

**Your Task:**
1.  Begin with a brief, one-sentence summary that addresses the user with the placeholder "[GREETING_NAME]".
2.  For each shloka provided in the context, create a separate section.
3.  Under each shloka, list each author and provide a concise summary of their specific commentary in the required language.

---
**CONTEXT (Shlokas and Commentaries):**
{context_md}
---
**USER'S QUESTION:**
--- START OF USER QUESTION ---
{q}
--- END OF USER QUESTION ---

Now, following all rules and your PRIMARY DIRECTIVE, provide the author-wise analysis.
"""


def ask_gemini_no_context(q, lang="en", model_name="gemini-1.5-pro-latest"):
    """Answers high-level questions using the AI's general knowledge."""
    model = _get_model(model_name)
    language_instruction = "Provide the final answer ONLY in beautiful, fluent Hindi (Devanagari script)." if lang == "hi" else "Provide the final answer ONLY in clear, simple English."

    # Use the placeholder here as well for consistency
    system_prompt = f"""
You are Madhav, an AI embodiment of Lord Krishna's wisdom.
Your purpose is to answer the user's question based on your expert knowledge of the Gita's philosophy.

**TASK:**
1.  Address the user with the placeholder "[GREETING_NAME]".
2.  Answer the user's question directly and logically.
3.  Maintain a wise, patient, and compassionate tone.

**LANGUAGE RULE:** {language_instruction}

---
**USER'S QUESTION:**
{q}
---
"""
    try:
        response = model.generate_content([system_prompt])
        # The placeholder is NOT replaced here. It's replaced in shloka.py
        return response.text
    except Exception as e:
        print(f"Gemini API Error (No Context): {e}")
        return "An error occurred while communicating with the AI service."


def ask_gemini(
        q,
        context,
        lang="en",
        definition=None,
        authorwise=False,
        model_name="gemini-1.5-pro-latest"
):
    """The main dispatcher for calling the Gemini API."""
    model = _get_model(model_name)
    context_md = "\n\n".join(
        f"**BG {s.get('chapter')}.{s.get('sloka')}**\n" +
        "\n".join(
            f"- **{c.get('author')}**: {c.get('text', '').strip()}"
            for c in s.get("commentaries", []) if c.get('text')
        )
        for s in context
    )

    if authorwise:
        system_prompt = _get_authorwise_prompt(q, context_md, lang, definition)
    else:
        system_prompt = _get_synthesized_prompt(q, context_md, lang, definition)

    try:
        generation_config = genai.types.GenerationConfig(
            max_output_tokens=8192
        )
        response = model.generate_content(
            [system_prompt],
            generation_config=generation_config
        )
        # AI returns a generic answer with a placeholder. We don't replace it here.
        # The replacement happens in the shloka.py file AFTER caching.
        return response.text
    except Exception as e:
        print(f"Gemini API Error: {e}")
        return "An error occurred while communicating with the AI service. Please try again later."