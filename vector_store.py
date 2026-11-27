"""Offline sentence vectors. No packages, model downloads, or network required.

  python vector_store.py build
  python vector_store.py search "airport shuttle taxi refund" --topic Logistics
  python vector_store.py query-vector "airport shuttle taxi refund"

Build writes vector_db/sentences.sqlite3, pgvector.sql, and manifest.json.
SQLite search is an exact cosine scan in Python, suitable for this small corpus.
Import pgvector.sql into PostgreSQL with pgvector installed for native search.
Hash vectors encode lexical overlap, not learned semantic similarity.
"""

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import struct
import tempfile
import unicodedata


ROOT = Path(__file__).resolve().parent
DIMENSIONS = 1024
ALGORITHM = "blake2b-signed-word-bigrams-l2-v1"
STOPWORDS = frozenset("a an the and or of to in on for with by at from is are was were be been being this that these those it its as into than then their they them each any all must may can will should has have had not only also".split())
ABBREVIATIONS = frozenset("mr mrs ms dr prof sr jr e.g i.e etc vs no fig".split())


def vectorize(text):
    """Stable signed feature hashing: words (1.0), adjacent bigrams (0.5)."""
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = re.sub(r"\bwi[\s-]+fi\b", "wifi", normalized)
    words = [word for word in re.findall(r"[^\W_]+", normalized) if word not in STOPWORDS]
    features = Counter(words)
    bigrams = Counter(f"{a}\x1f{b}" for a, b in zip(words, words[1:]))
    values = [0.0] * DIMENSIONS
    for weight, counts in ((1.0, features), (0.5, bigrams)):
        for feature, count in counts.items():
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            number = int.from_bytes(digest, "little")
            index = number % DIMENSIONS
            sign = -1 if number & (1 << 63) else 1
            values[index] += sign * weight * (1 + math.log(count))
    norm = math.sqrt(sum(value * value for value in values))
    if not norm:
        raise ValueError("Text contains no indexable lexical features")
    # Round to float32 once so SQL export and SQLite contain identical vectors.
    return list(struct.unpack(f"<{DIMENSIONS}f", struct.pack(f"<{DIMENSIONS}f", *(value / norm for value in values))))


def sentences(paragraph):
    """Yield sentence text and offsets into the whitespace-normalized paragraph.

    Rule-based English segmentation preserves decimals, common abbreviations,
    initials, and closing quotes. It does not require a language model.
    """
    start = 0
    for match in re.finditer(r'''[.!?]+['"\u2019\u201d)]*(?=\s+|$)''', paragraph):
        prefix = paragraph[start:match.end()].rstrip("\"'\u2019\u201d)")
        token_match = re.search(r"([\w.]+)\.$", prefix)
        token = token_match.group(1) if token_match else ""
        if match.end() < len(paragraph) and (
            token.casefold() in ABBREVIATIONS
            or re.fullmatch(r"[A-Z]", token)
            or re.fullmatch(r"(?:[A-Za-z]\.)+[A-Za-z]", token)
        ):
            continue
        end = match.end()
        if paragraph[start:end].strip():
            yield paragraph[start:end], start, end
        start = end
        while start < len(paragraph) and paragraph[start].isspace():
            start += 1
    if start < len(paragraph):
        yield paragraph[start:], start, len(paragraph)


def read_document(path, data_dir):
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    source = path.relative_to(data_dir).as_posix()
    document_id = hashlib.sha256(source.encode()).hexdigest()
    attributes = {}
    title = path.stem
    headings = {}
    paragraphs = []
    pending = []
    line_start = 0
    page = None

    def flush():
        if not pending:
            return
        paragraphs.append({
            "text": " ".join(pending), "line_start": line_start,
            "line_end": line_start + len(pending) - 1,
            "section_path": [headings[level] for level in sorted(headings) if level > 1],
            "page": page,
        })
        pending.clear()

    in_code = False
    for line_number, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if line.startswith("```") or line.startswith("~~~"):
            flush()
            in_code = not in_code
            continue
        if in_code:
            continue
        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        attribute = re.match(r"^\*\*([^*]+?):\*\*\s*(.*)$", line)
        if heading:
            flush()
            level, label = len(heading[1]), heading[2]
            headings = {key: value for key, value in headings.items() if key < level}
            headings[level] = label
            if level == 1:
                title = label
            if level == 2:
                found_page = re.match(r"Page\s+(\d+)\s+of\s+\d+", label)
                page = int(found_page[1]) if found_page else None
        elif attribute:
            flush()
            attributes[attribute[1].casefold().replace(" ", "_")] = attribute[2].strip()
        elif not line or line.startswith("<") or line.startswith("|") or re.fullmatch(r"[-*_]{3,}", line):
            flush()
        else:
            if not pending:
                line_start = line_number
            pending.append(re.sub(r"\s+", " ", line))
    flush()
    metadata = {
        "source_path": f"{data_dir.name}/{source}", "relative_path": source,
        "topic": attributes.get("topic", path.parent.name.replace("_", " ").title()),
        "document_title": title, "document_code": attributes.get("document_id"),
        "document_version": attributes.get("version"),
        "effective_date": attributes.get("effective_date"),
        "owner": attributes.get("owner"), "classification": attributes.get("classification"),
        "content_sha256": hashlib.sha256(raw).hexdigest(),
    }
    return document_id, metadata, paragraphs


def collect(data_dir):
    documents, chunks = [], []
    for path in sorted(data_dir.rglob("*.md")):
        document_id, metadata, paragraphs = read_document(path, data_dir)
        documents.append((document_id, metadata))
        document_sentence = 0
        for paragraph_index, paragraph in enumerate(paragraphs, 1):
            paragraph_id = f"{document_id}:p{paragraph_index}"
            for sentence_index, (text, start, end) in enumerate(sentences(paragraph["text"]), 1):
                document_sentence += 1
                sentence_id = f"{paragraph_id}:s{sentence_index}"
                detail = {
                    **metadata, "document_id": document_id, "paragraph_id": paragraph_id,
                    "paragraph_index": paragraph_index, "sentence_index": sentence_index,
                    "document_sentence_index": document_sentence,
                    "section_path": paragraph["section_path"], "page": paragraph["page"],
                    "line_start": paragraph["line_start"], "line_end": paragraph["line_end"],
                    "paragraph_text": paragraph["text"],
                    "sentence_start": start, "sentence_end": end,
                    "vector_algorithm": ALGORITHM, "dimensions": DIMENSIONS,
                }
                chunks.append((sentence_id, document_id, text, detail, vectorize(text)))
    if not documents or not chunks:
        raise ValueError(f"No Markdown prose sentences found in {data_dir}")
    return documents, chunks


def sql_literal(value):
    return "'" + value.replace("'", "''") + "'"


def vector_literal(vector):
    return "[" + ",".join(format(value, ".9g") for value in vector) + "]"


def export_postgres(path, documents, chunks):
    # Isolated application schema; repeat imports replace sentences for current documents.
    with path.open("w", encoding="utf-8", newline="\n") as output:
        output.write("-- Requires PostgreSQL with pgvector installed. Generated by vector_store.py.\n")
        output.write("BEGIN;\nCREATE EXTENSION IF NOT EXISTS vector;\n")
        output.write("CREATE SCHEMA IF NOT EXISTS harborlight_vectors;\n")
        output.write("CREATE TABLE IF NOT EXISTS harborlight_vectors.documents (id text PRIMARY KEY, metadata jsonb NOT NULL);\n")
        output.write(f"CREATE TABLE IF NOT EXISTS harborlight_vectors.sentences (id text PRIMARY KEY, document_id text NOT NULL REFERENCES harborlight_vectors.documents(id), sentence text NOT NULL, metadata jsonb NOT NULL, embedding vector({DIMENSIONS}) NOT NULL);\n")
        for document_id, metadata in documents:
            output.write(f"INSERT INTO harborlight_vectors.documents VALUES ({sql_literal(document_id)}, {sql_literal(json.dumps(metadata))}::jsonb) ON CONFLICT (id) DO UPDATE SET metadata = EXCLUDED.metadata;\n")
            output.write(f"DELETE FROM harborlight_vectors.sentences WHERE document_id = {sql_literal(document_id)};\n")
        for sentence_id, document_id, text, metadata, vector in chunks:
            values = ", ".join((sql_literal(sentence_id), sql_literal(document_id), sql_literal(text), sql_literal(json.dumps(metadata)) + "::jsonb", sql_literal(vector_literal(vector)) + "::vector"))
            output.write(f"INSERT INTO harborlight_vectors.sentences VALUES ({values});\n")
        output.write("CREATE INDEX IF NOT EXISTS sentence_topic_idx ON harborlight_vectors.sentences ((metadata->>'topic'));\n")
        output.write("CREATE INDEX IF NOT EXISTS sentence_document_idx ON harborlight_vectors.sentences (document_id);\n")
        output.write("CREATE INDEX IF NOT EXISTS sentence_metadata_idx ON harborlight_vectors.sentences USING gin (metadata);\nCOMMIT;\n")


def build(data_dir, output_dir):
    documents, chunks = collect(data_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "algorithm": ALGORITHM, "dimensions": DIMENSIONS, "dtype": "float32",
        "normalization": "L2", "metric": "cosine", "chunking": "one prose sentence",
        "sentence_splitter": "rule-based-english-v1", "document_count": len(documents),
        "sentence_count": len(chunks), "topics": dict(sorted(Counter(row[3]["topic"] for row in chunks).items())),
        "documents": [{**metadata, "id": identifier, "sentence_count": sum(row[1] == identifier for row in chunks)} for identifier, metadata in documents],
        "limitations": ["Lexical hashing is not semantic embedding; collisions and paraphrase misses are possible.", "Sentence segmentation is rule based, not a general language parser.", "Headings, document attributes, HTML, fenced code, and tables are not sentence vectors.", "SQLite search uses an exact scan; no native vector extension or approximate index.", "PostgreSQL export has not been executed here. Reimport refreshes current documents but does not remove documents deleted from the source folder."],
    }
    # Stage before replacing outputs, preserving the previous database on build failure.
    with tempfile.TemporaryDirectory(prefix=".build-", dir=output_dir) as staging:
        stage = Path(staging)
        with closing(sqlite3.connect(stage / "sentences.sqlite3")) as db, db:
            db.executescript("""
                PRAGMA foreign_keys=ON;
                CREATE TABLE documents (id TEXT PRIMARY KEY, metadata TEXT NOT NULL);
                CREATE TABLE sentences (
                    id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id),
                    sentence TEXT NOT NULL, topic TEXT NOT NULL, metadata TEXT NOT NULL,
                    embedding BLOB NOT NULL CHECK(length(embedding) = 4096));
                CREATE TABLE store_config (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE INDEX sentence_topic_idx ON sentences(topic);
                CREATE INDEX sentence_document_idx ON sentences(document_id);
            """)
            db.executemany("INSERT INTO documents VALUES (?, ?)", [(key, json.dumps(meta)) for key, meta in documents])
            db.executemany("INSERT INTO sentences VALUES (?, ?, ?, ?, ?, ?)", [
                (key, doc, text, meta["topic"], json.dumps(meta), struct.pack(f"<{DIMENSIONS}f", *vector))
                for key, doc, text, meta, vector in chunks
            ])
            db.executemany("INSERT INTO store_config VALUES (?, ?)", [(key, json.dumps(value)) for key, value in manifest.items()])
        export_postgres(stage / "pgvector.sql", documents, chunks)
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        for name in ("sentences.sqlite3", "pgvector.sql", "manifest.json"):
            os.replace(stage / name, output_dir / name)
    return manifest


def search(database, query, topic=None, limit=5):
    if limit < 1:
        raise ValueError("Limit must be positive")
    query_vector = vectorize(query)
    query_norm = math.sqrt(sum(value * value for value in query_vector))
    results = []
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        config = {key: json.loads(value) for key, value in db.execute("SELECT key, value FROM store_config")}
        if config["algorithm"] != ALGORITHM or config["dimensions"] != DIMENSIONS:
            raise ValueError("Database vector configuration differs from this query encoder; rebuild required")
        sql = "SELECT id, sentence, metadata, embedding FROM sentences"
        args = ()
        if topic:
            sql += " WHERE topic = ? COLLATE NOCASE"
            args = (topic,)
        for key, text, metadata, blob in db.execute(sql, args):
            vector = struct.unpack(f"<{DIMENSIONS}f", blob)
            norm = math.sqrt(sum(value * value for value in vector))
            score = sum(a * b for a, b in zip(query_vector, vector)) / (query_norm * norm)
            results.append({"id": key, "score": max(-1.0, min(1.0, score)), "sentence": text, "metadata": json.loads(metadata)})
    return sorted(results, key=lambda row: (-row["score"], row["id"]))[:limit]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    builder = commands.add_parser("build", help="Rebuild offline SQLite store and pgvector SQL export")
    builder.add_argument("--data", type=Path, default=ROOT / "data")
    builder.add_argument("--output", type=Path, default=ROOT / "vector_db")
    finder = commands.add_parser("search", help="Exact cosine search using the same hash encoder")
    finder.add_argument("query")
    finder.add_argument("--database", type=Path, default=ROOT / "vector_db" / "sentences.sqlite3")
    finder.add_argument("--topic")
    finder.add_argument("--limit", type=int, default=5)
    encoder = commands.add_parser("query-vector", help="Emit a vector literal for pgvector cosine search")
    encoder.add_argument("query")
    args = parser.parse_args()
    if args.command == "build":
        result = build(args.data.resolve(), args.output.resolve())
        print(json.dumps({key: result[key] for key in ("document_count", "sentence_count", "topics", "dimensions")}, indent=2))
    elif args.command == "search":
        print(json.dumps(search(args.database, args.query, args.topic, args.limit), indent=2, ensure_ascii=False))
    else:
        print(vector_literal(vectorize(args.query)))


if __name__ == "__main__":
    main()
