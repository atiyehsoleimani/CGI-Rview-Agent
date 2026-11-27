# Hotel review resolution agent

`app.py` runs one `ReviewAgent` using the existing Ollama deployment
(`qwen3.5:4b` by default). Before generating recommendations, the agent always
executes exactly two read-only tools:

1. **`search_knowledge`** embeds the review and compares it with handbook
   paragraph embeddings using cosine similarity. Paragraphs retain document,
   page, section, line and source-path metadata from the existing sentence
   extraction pipeline. Learned embeddings are stored in
   `vector_db/semantic.sqlite3`; the original sentence database is preserved.
2. **`find_erp_evidence`** identifies relevant ERP tables and retrieves records
   through guest/date/room booking matches and foreign keys. It includes
   applicable maintenance, asset, procurement and inventory context. Booking
   ambiguity and the distinction between direct records and broader context
   are exposed in the result.

The model extends the recommended actions with the retrieved policies and
records. Each action must reference supplied source IDs, for example `K1`
or `ERP:billing_charges:18`. These IDs are left out of the recommended action
text; the application lists them under **Cited knowledge and ERP records**
with the handbook page or ERP table/row and the actual excerpt or record. Jira
descriptions and JSON exports include the source details and limitations.
Citation validation checks that sources exist and both tools are represented
when both return evidence. It cannot prove that every model interpretation is
correct; review recommendations before operational action.

All supplied hotel policies and ERP records are **fictional demo data**.
ERP statuses represent a generated snapshot, not a verified state at the time
of a review. Guest names and overlapping stays can be ambiguous. Procurement
category matches do not establish which part is blocking a repair.

## Run locally in PowerShell

From this repository directory:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3.5:4b
ollama pull embeddinggemma
```

Ollama must be installed and running. If its desktop application is not
already serving requests, run `ollama serve` in another terminal. Then start:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The first semantic analysis builds the paragraph index. It is reused across
reviews and restarts, and rebuilt when handbook contents, embedding model or
endpoint change. Updating model weights under the same model name requires
deleting `vector_db/semantic.sqlite3` to rebuild the index.

Optional configuration (set before starting Streamlit):

```powershell
$env:OLLAMA_BASE_URL = "http://localhost:11434"
$env:CHAT_MODEL = "qwen3.5:4b"
$env:EMBEDDING_MODEL = "embeddinggemma"
```

Use the review input panel for an individual review. Supply guest name and
review date to find booking-specific ERP evidence. Without those identifiers,
the tool returns only applicable shared context. The existing CSV analysis,
charts and Jira workflow remain available.

The **offline evidence demo** skips Ollama and shows quoted handbook guidance
and ERP verification steps. If Ollama, its embedding model or AI output is
unavailable, the application reports the failure and uses an explicitly
labelled lexical/extractive fallback. Lexical hashing is not semantic search.
After restoring Ollama, click **Re-run Analysis** to retry. Degraded results
are not reused from the disk cache in live mode. Cache keys include source
contents, review context and model configuration, so old uncited triage entries
do not override grounded results.

To rebuild the original offline sentence index after editing handbooks:

```powershell
python vector_store.py build
```

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest test_vector_store test_review_agent test_app -v
```

Tests cover all 100 reviews' ERP guest/date isolation, ambiguous bookings,
unknown guests, citation rejection, missing tools, fallback behaviour, semantic
index reuse and source invalidation. A local HTTP fixture exercises Ollama's
`/api/embed` request/response shape using controlled vectors. A second HTTP
fixture exercises OpenAI client serialization of both tool outputs. The
Streamlit test checks review analysis, custom input and citations in a demo
Jira payload without sending an external ticket. Those vectors
test application behaviour, not the quality of an actual embedding model.
Real embedding quality and generated recommendations still require an Ollama
smoke test with the installed models.

API references: [Ollama embeddings](https://docs.ollama.com/capabilities/embeddings)
and [OpenAI-compatible Ollama endpoints](https://docs.ollama.com/api/openai-compatibility).
