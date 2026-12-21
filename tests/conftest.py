"""Keep lightweight unit tests runnable when optional provider SDKs are absent."""
import sys
import types

try:
    from openai import OpenAI  # noqa: F401
except (ImportError, AttributeError):
    openai_stub = types.ModuleType("openai")

    class OpenAI:  # pragma: no cover - only used in minimal test environments
        def __init__(self, *args, **kwargs):
            raise RuntimeError("OpenAI SDK is not installed in this test environment")

    openai_stub.OpenAI = OpenAI
    sys.modules["openai"] = openai_stub

# Minimal in-memory Chroma substitute for tests when Chroma is not installed.
try:
    import chromadb  # noqa: F401
except ImportError:
    chromadb_stub = types.ModuleType("chromadb")
    utils_stub = types.ModuleType("chromadb.utils")
    embedding_stub = types.ModuleType("chromadb.utils.embedding_functions")

    class _Collection:
        def __init__(self):
            self.rows = {}

        def upsert(self, ids, documents, metadatas):
            for ident, document, metadata in zip(ids, documents, metadatas):
                self.rows[ident] = (document, metadata)

        def query(self, query_texts, n_results=5, where=None):
            query = (query_texts[0] or "").lower()
            rows = []
            for document, metadata in self.rows.values():
                if where:
                    clauses = where.get("$and", [where])
                    matched = True
                    for clause in clauses:
                        for key, expected in clause.items():
                            if isinstance(expected, dict):
                                expected = expected.get("$eq")
                            if metadata.get(key) != expected:
                                matched = False
                    if not matched:
                        continue
                score = 0 if query and query in document.lower() else 1
                rows.append((score, document, metadata))
            rows.sort(key=lambda item: item[0])
            rows = rows[:n_results]
            return {
                "documents": [[row[1] for row in rows]],
                "metadatas": [[row[2] for row in rows]],
                "distances": [[float(row[0]) for row in rows]],
            }

    class _PersistentClient:
        _collection = _Collection()

        def __init__(self, *args, **kwargs):
            pass

        def get_or_create_collection(self, *args, **kwargs):
            return self._collection

    class SentenceTransformerEmbeddingFunction:
        def __init__(self, *args, **kwargs):
            pass

    chromadb_stub.PersistentClient = _PersistentClient
    embedding_stub.SentenceTransformerEmbeddingFunction = SentenceTransformerEmbeddingFunction
    sys.modules["chromadb"] = chromadb_stub
    sys.modules["chromadb.utils"] = utils_stub
    sys.modules["chromadb.utils.embedding_functions"] = embedding_stub
