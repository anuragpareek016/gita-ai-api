import os
import json
import glob
import re
from collections import defaultdict

# Define paths
DATA_DIR = os.path.join("app", "data", "slok")
OUTPUT_PATH = os.path.join("app", "data", "inverted_index.json")

# Use the same tokenizer as your main app for consistency
STOPWORDS = {
    "the", "is", "and", "or", "a", "an", "to", "of", "in", "on", "for",
    "with", "that", "this", "it", "as", "at", "by", "from"
}
TOKEN_RE = re.compile(r"[\w']+")


def tokenize(text):
    """Tokenize text, removing punctuation and stopwords."""
    return set(w for w in TOKEN_RE.findall(text.lower()) if w and w not in STOPWORDS)


def get_all_strings_from_nested_dict(data):
    """
    A robust recursive function to find and yield all string values
    from any nested dictionary or list. This is the correct logic.
    """
    if isinstance(data, dict):
        for key, value in data.items():
            yield from get_all_strings_from_nested_dict(value)
    elif isinstance(data, list):
        for item in data:
            yield from get_all_strings_from_nested_dict(item)
    elif isinstance(data, str):
        yield data


def create_inverted_index():
    """
    Reads all shloka files, correctly extracts ALL text from nested
    structures, and builds the definitive inverted index.
    """
    print("Starting final index creation with robust text extraction...")
    inverted_index = defaultdict(list)

    shloka_files = glob.glob(os.path.join(DATA_DIR, "bhagavadgita_chapter_*_slok_*.json"))

    if not shloka_files:
        print(f"Error: No shloka files found in {DATA_DIR}. Please check the path.")
        return

    print(f"Found {len(shloka_files)} shloka files to index.")

    for file_path in shloka_files:
        try:
            base_name = os.path.basename(file_path).replace(".json", "")
            parts = base_name.split('_')
            chapter = int(parts[2])
            sloka = int(parts[4])

            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Use the robust recursive generator to get all text
            all_text_parts = get_all_strings_from_nested_dict(data)
            full_text = " ".join(all_text_parts)

            tokens = tokenize(full_text)
            for token in tokens:
                shloka_ref = [chapter, sloka]
                if shloka_ref not in inverted_index[token]:
                    inverted_index[token].append(shloka_ref)

        except Exception as e:
            print(f"An error occurred while processing file {file_path}: {e}")

    print(f"Index creation complete. Saving final index to {OUTPUT_PATH}...")
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(inverted_index, f, ensure_ascii=False, indent=2)

    print("Inverted index has been successfully and correctly rebuilt.")


if __name__ == "__main__":
    create_inverted_index()