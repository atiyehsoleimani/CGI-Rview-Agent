"""Learned Ollama paragraph embeddings, with an explicitly labelled offline fallback."""

from contextlib import closing
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import tempfile
from urllib.request import Request, urlopen

from vector_store import ROOT, collect, search


def cosine(a, b):
    if len(a) != len(b) or not a:
        raise ValueError("Embedding dimensions differ or are empty")
    denominator = math.sqrt(sum(x*x for x in a) * sum(x*x for x in b))
    if not denominator or not math.isfinite(denominator):
        raise ValueError("Embedding has zero or non-finite norm")
    return sum(x*y for x, y in zip(a, b)) / denominator


class OllamaEmbedder:
    def __init__(self, base_url=None, model=None):
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/")
        self.model = model or os.getenv("EMBEDDING_MODEL", "embeddinggemma")
        self.identity = f"{self.base_url}/{self.model}"

    def __call__(self, texts):
        request = Request(
            f"{self.base_url}/api/embed",
            data=json.dumps({"model": self.model, "input": texts, "truncate": False}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=120) as response:
            vectors = json.load(response)["embeddings"]
        if len(vectors) != len(texts):
            raise ValueError("Embedding server returned an incomplete batch")
        for vector in vectors:
            cosine(vector, vector)
        return vectors


class KnowledgeSearch:
    def __init__(self, root=ROOT, embedder=None):
        self.root = Path(root)
        self.embedder = embedder or OllamaEmbedder()
        self._rows = None
        self._failure = None

    def _load(self):
        documents, chunks = collect(self.root / "data")
        fingerprint = hashlib.sha256(json.dumps([
            self.embedder.identity,
            [(key, meta["content_sha256"]) for key, meta in documents],
            "paragraph-v1",
        ], sort_keys=True).encode()).hexdigest()
        database = self.root / "vector_db" / "semantic.sqlite3"
        if database.exists():
            with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                if db.execute("SELECT fingerprint FROM config").fetchone()[0] == fingerprint:
                    self._rows = [(key, json.loads(meta), json.loads(vector)) for key, meta, vector in db.execute("SELECT id, metadata, embedding FROM passages")]
                    return
        paragraphs = {}
        for _, _, _, metadata, _ in chunks:
            paragraphs.setdefault(metadata["paragraph_id"], metadata)
        items = list(paragraphs.items())
        vectors = []
        for start in range(0, len(items), 24):
            vectors.extend(self.embedder([meta["paragraph_text"] for _, meta in items[start:start+24]]))
        dimensions = {len(v) for v in vectors}
        if len(vectors) != len(items) or len(dimensions) != 1:
            raise ValueError("Inconsistent paragraph embedding batch")
        self._rows = [(key, meta, vector) for (key, meta), vector in zip(items, vectors)]
        database.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".semantic-", dir=database.parent) as temporary:
            staged = Path(temporary) / database.name
            with closing(sqlite3.connect(staged)) as db, db:
                db.execute("CREATE TABLE config (fingerprint TEXT)")
                db.execute("INSERT INTO config VALUES (?)", (fingerprint,))
                db.execute("CREATE TABLE passages (id TEXT PRIMARY KEY, metadata TEXT, embedding TEXT)")
                db.executemany("INSERT INTO passages VALUES (?, ?, ?)", [(key, json.dumps(meta), json.dumps(vector)) for key, meta, vector in self._rows])
            os.replace(staged, database)

    def __call__(self, review_text, offline=False, limit=4, topic=None):
        warnings = []
        mode = "semantic"
        if not offline and not self._failure:
            try:
                if self._rows is None:
                    self._load()
                query = self.embedder([review_text])[0]
                ranked = sorted(((cosine(query, vector), key, meta) for key, meta, vector in self._rows), reverse=True, key=lambda item: item[0])
                matches = [(score, key, meta, meta["paragraph_text"]) for score, key, meta in ranked if score >= 0.25][:limit]
            except Exception as exc:
                self._failure = type(exc).__name__
        if offline or self._failure:
            mode = "lexical_fallback"
            warnings.append("Semantic search unavailable: " + ("offline demo selected." if offline else f"{self._failure}. Start Ollama and pull the embedding model; retry analysis."))
            matches = []
            try:
                candidates = search(self.root / "vector_db" / "sentences.sqlite3", review_text, topic=topic, limit=30)
                seen = set()
                for hit in candidates:
                    meta = hit["metadata"]
                    source = self.root / meta["source_path"]
                    if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest() != meta["content_sha256"]:
                        warnings.append("A handbook changed; rebuild the lexical index with python vector_store.py build.")
                        continue
                    if hit["score"] < 0.08 or meta["paragraph_id"] in seen:
                        continue
                    seen.add(meta["paragraph_id"])
                    matches.append((hit["score"], hit["id"], meta, hit["sentence"]))
                    if len(matches) >= limit:
                        break
            except (OSError, ValueError, sqlite3.Error) as exc:
                warnings.append(f"Knowledge index unavailable ({type(exc).__name__}); rebuild with python vector_store.py build.")
        sources = []
        for number, (score, key, meta, sentence) in enumerate(matches, 1):
            sources.append({
                "source_id": f"K{number}", "kind": "handbook", "item_id": key,
                "label": f"{meta['topic']} handbook, page {meta['page']} - {' / '.join(meta['section_path'][1:])}",
                "path": meta["source_path"], "page": meta["page"],
                "line_start": meta["line_start"], "line_end": meta["line_end"],
                "document_code": meta["document_code"], "score": round(score, 4),
                "retrieval_mode": mode, "excerpt": meta["paragraph_text"], "matched_text": sentence,
            })
        return {"mode": mode, "sources": sources, "warnings": list(dict.fromkeys(warnings))}
