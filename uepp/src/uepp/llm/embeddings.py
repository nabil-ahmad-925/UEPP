"""Embedding model is an open item. Nothing is chosen by default."""
import hashlib
import math
import re
from typing import Protocol

from uepp.core.errors import ConfigError

HASH_DEV = "hash-dev"


class Embedder(Protocol):
    """The real code is in HashEmbedder or LangChainEmbedder, below (chosen by build_embedder)."""

    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashEmbedder:
    """Deterministic bag-of-words hashing for tests and local runs. Not a semantic model."""

    name = HASH_DEV

    def __init__(self, size: int = 128):
        self.size = size

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = [0.0] * self.size
            for token in re.findall(r"[a-z0-9]+", text.lower()) or ["empty"]:
                vector[int(hashlib.md5(token.encode()).hexdigest(), 16) % self.size] += 1.0
            norm = math.sqrt(sum(v * v for v in vector))
            vectors.append([v / norm for v in vector])
        return vectors


class LangChainEmbedder:
    def __init__(self, name: str, batch_size: int = 100):
        from langchain.embeddings import init_embeddings

        self.name, self.batch_size = name, batch_size
        self.model = init_embeddings(name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            out += self.model.embed_documents(texts[i : i + self.batch_size])
        return out


class UnconfiguredEmbedder:
    name = "unconfigured"

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise ConfigError("No embedding model chosen. Set UEPP_EMBEDDING_MODEL (open item in the brief).")


def build_embedder(model: str | None) -> Embedder:
    if not model:
        return UnconfiguredEmbedder()
    return HashEmbedder() if model == HASH_DEV else LangChainEmbedder(model)
