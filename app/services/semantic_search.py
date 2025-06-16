# /Users/anurag/Desktop/gita-ai-api/app/services/semantic_search.py

import os
import json
import numpy as np
from sentence_transformers import SentenceTransformer

MODEL_NAME = "all-MiniLM-L6-v2"
INDEX_PATH = os.path.join(os.path.dirname(__file__), "semantic_index.npy")
META_PATH = os.path.join(os.path.dirname(__file__), "semantic_meta.json")

# Load model and index once at module import time so subsequent calls are fast
with open(META_PATH, "r", encoding="utf-8") as _f:
    _META = json.load(_f)

try:
    _MODEL = SentenceTransformer(MODEL_NAME, local_files_only=True)
    _EMBEDDINGS = np.load(INDEX_PATH, mmap_mode="r")
except Exception:
    from sklearn.feature_extraction.text import TfidfVectorizer

    _TFIDF = TfidfVectorizer().fit([m["snippet"] for m in _META])

    class _TFIDFModel:
        def encode(self, texts):
            return _TFIDF.transform(texts).toarray()

    _MODEL = _TFIDFModel()
    _EMBEDDINGS = _MODEL.encode([m["snippet"] for m in _META])

# Normalize embeddings at load time for fast dot-product similarity
_EMBEDDINGS_NORM = _EMBEDDINGS / (np.linalg.norm(_EMBEDDINGS, axis=1, keepdims=True) + 1e-9)

def semantic_search(query, top_k=5):
    """Return metadata for the top_k semantically similar slokas."""
    q_emb = _MODEL.encode([query])[0]
    q_emb = q_emb / (np.linalg.norm(q_emb) + 1e-9)
    sims = np.dot(_EMBEDDINGS_NORM, q_emb)
    top_idxs = sims.argsort()[::-1][:top_k]
    return [_META[idx] for idx in top_idxs]


def semantic_lookup_slokas(query, top_n=60):
    """Convenience helper returning (chapter, sloka) pairs."""
    hits = semantic_search(query, top_k=top_n)
    return [(h["chapter"], h["sloka"]) for h in hits]
