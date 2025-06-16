# /Users/anurag/Desktop/gita-ai-api/app/services/semantic_index.py

import os
import json
import glob
import numpy as np
from sentence_transformers import SentenceTransformer

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "slok")
INDEX_PATH = os.path.join(os.path.dirname(__file__), "semantic_index.npy")
META_PATH = os.path.join(os.path.dirname(__file__), "semantic_meta.json")
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MODEL_NAME = "all-MiniLM-L6-v2"

def build_semantic_index():
    model = SentenceTransformer(MODEL_NAME)
    files = sorted(glob.glob(os.path.join(DATA_DIR, "bhagavadgita_chapter_*_slok_*.json")))
    texts = []
    meta = []
    for file_path in files:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        # Combine all fields for maximum context
        snippet = " ".join(str(v) if isinstance(v, str) else " ".join(str(x) for x in v.values()) if isinstance(v, dict) else str(v) for v in data.values())
        texts.append(snippet[:300])
        parts = os.path.basename(file_path).replace(".json", "").split("_")
        rel_path = os.path.relpath(file_path, ROOT_DIR)
        meta.append({
            "chapter": int(parts[2]),
            "sloka": int(parts[4]),
            "path": rel_path,
            "snippet": snippet[:300],
        })
    print(f"Embedding {len(texts)} shlokas with {MODEL_NAME}...")
    embeddings = model.encode(texts, show_progress_bar=True)
    np.save(INDEX_PATH, embeddings)
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print("Semantic index built!")

if __name__ == "__main__":
    build_semantic_index()