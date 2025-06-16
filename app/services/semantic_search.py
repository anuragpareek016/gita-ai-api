# /Users/anurag/Desktop/gita-ai-api/app/services/semantic_search.py

import os
import json
import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

MODEL_NAME = "all-MiniLM-L6-v2"
INDEX_PATH = os.path.join(os.path.dirname(__file__), "semantic_index.npy")
META_PATH = os.path.join(os.path.dirname(__file__), "semantic_meta.json")

# Load model and embeddings once to avoid expensive reloads per request
_model = SentenceTransformer(MODEL_NAME)
_embeddings = np.load(INDEX_PATH)
with open(META_PATH, "r", encoding="utf-8") as _f:
    _meta = json.load(_f)

def semantic_search(query, top_k=5):
    q_emb = _model.encode([query])
    sims = cosine_similarity(q_emb, _embeddings)[0]
    top_idxs = sims.argsort()[::-1][:top_k]
    return [_meta[idx] for idx in top_idxs]
