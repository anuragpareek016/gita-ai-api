# /Users/anurag/Desktop/gita-ai-api/app/services/semantic_search.py

import os
import json
import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

MODEL_NAME = "all-MiniLM-L6-v2"
INDEX_PATH = os.path.join(os.path.dirname(__file__), "semantic_index.npy")
META_PATH = os.path.join(os.path.dirname(__file__), "semantic_meta.json")

def semantic_search(query, top_k=5):
    model = SentenceTransformer(MODEL_NAME)
    embeddings = np.load(INDEX_PATH)
    with open(META_PATH, "r", encoding="utf-8") as f:
        meta = json.load(f)
    q_emb = model.encode([query])
    sims = cosine_similarity(q_emb, embeddings)[0]
    top_idxs = sims.argsort()[::-1][:top_k]
    results = []
    for idx in top_idxs:
        results.append(meta[idx])
    return results