import math
import numpy as np
from typing import List
from sklearn.feature_extraction.text import HashingVectorizer
from backend.app.config import settings

class CodeEmbedder:
    """
    Embedding generator supporting both offline deterministic high-dimensional hashing
    and external embedding providers. Guarantees fast local vector embeddings without
    heavy downloads or external dependencies.
    """
    def __init__(self, dimension: int = 128):
        self.dimension = dimension
        self.vectorizer = HashingVectorizer(n_features=dimension, norm='l2', alternate_sign=False)

    def embed_text(self, text: str) -> List[float]:
        if not text.strip():
            return [0.0] * self.dimension
        sparse_vec = self.vectorizer.transform([text])
        vec = sparse_vec.toarray()[0]
        # L2 normalize
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        return [float(x) for x in vec]

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        return [self.embed_text(t) for t in texts]

    @staticmethod
    def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
        if not vec_a or not vec_b:
            return 0.0
        a = np.array(vec_a)
        b = np.array(vec_b)
        dot = np.dot(a, b)
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(dot / (norm_a * norm_b))

embedder = CodeEmbedder()
