# /Users/anurag/Desktop/gita-ai-api/app/services/semantic_search.py

import os
import json
import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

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

def semantic_search(query, top_k=5):
    """Return metadata for the top_k semantically similar slokas."""
    q_emb = _MODEL.encode([query])
    sims = cosine_similarity(q_emb, _EMBEDDINGS)[0]
    top_idxs = sims.argsort()[::-1][:top_k]
    return [_META[idx] for idx in top_idxs]


def semantic_lookup_slokas(query, top_n=60):
    """Convenience helper returning (chapter, sloka) pairs."""
    hits = semantic_search(query, top_k=top_n)
    return [(h["chapter"], h["sloka"]) for h in hits]
