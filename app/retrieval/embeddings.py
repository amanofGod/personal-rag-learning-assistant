import hashlib
import math
import re

import httpx

from app.core.config import settings


class HashEmbeddingModel:
    """Small local embedding fallback that keeps the project runnable without API keys."""

    provider = "hash"
    model = "hash"

    def __init__(self, dimensions: int = 384) -> None:
        self.dimensions = dimensions

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for token in _tokens(text):
            digest = hashlib.md5(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(text) for text in texts]


class DashScopeEmbeddingModel:
    provider = "dashscope"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str = "text-embedding-v4",
        dimensions: int = 1024,
        client=None,
        batch_size: int = 10,
        timeout: float = 60.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.dimensions = dimensions
        self.client = client or httpx.Client(trust_env=False)
        self.batch_size = batch_size
        self.timeout = timeout

    def embed(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]
            if not batch:
                continue
            vectors.extend(self._embed_batch(batch))
        return vectors

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        response = self.client.post(
            f"{self.base_url}/embeddings",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            json={
                "model": self.model,
                "input": texts,
                "dimensions": self.dimensions,
                "encoding_format": "float",
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        data = sorted(payload.get("data", []), key=lambda item: item.get("index", 0))
        vectors = [item["embedding"] for item in data]
        if len(vectors) != len(texts):
            raise RuntimeError("embedding API 返回数量与输入数量不一致")
        return vectors


def create_embedding_model():
    provider = (settings.embedding_provider or "hash").lower()
    if provider == "dashscope":
        api_key = settings.embedding_api_key
        if not api_key:
            return HashEmbeddingModel(384)
        return DashScopeEmbeddingModel(
            api_key=api_key,
            base_url=settings.embedding_base_url,
            model=settings.embedding_model,
            dimensions=settings.embedding_dimensions,
        )
    return HashEmbeddingModel(settings.embedding_dimensions if settings.embedding_dimensions else 384)


def embedding_metadata(model) -> dict:
    return {
        "embedding_provider": getattr(model, "provider", "unknown"),
        "embedding_model": getattr(model, "model", "unknown"),
        "embedding_dimensions": getattr(model, "dimensions", None),
    }


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return sum(a * b for a, b in zip(left, right))


def _tokens(text: str) -> list[str]:
    lowered = text.lower()
    words = re.findall(r"[a-z0-9_]+", lowered)
    chinese_chars = re.findall(r"[\u4e00-\u9fff]", lowered)
    chinese_bigrams = [a + b for a, b in zip(chinese_chars, chinese_chars[1:])]
    mixed_terms = re.findall(r"[\u4e00-\u9fffA-Za-z0-9_]{2,}", lowered)
    return words + chinese_chars + chinese_bigrams + mixed_terms
