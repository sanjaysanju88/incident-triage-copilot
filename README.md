[Model evaluation on 30 synthetic incidents](docs/MODEL_REVIEW.md) · Gemini matched 10 labels and Llama matched 5 with BM25 and no history or query expansion. Keep human review mandatory.

**Updated build** · [Start here for access setup, verification and evaluation results](docs/OPERATIONS.md).
The API requires a personal token. Rebuild the vector index after updating runbooks.
Fresh retrieval measurements on 30 synthetic incidents put the correct runbook first in 12 hybrid searches and 10 BM25 searches. See the operator guide for tradeoffs. The original experiment results below predate these changes.

﻿![CI](https://github.com/sanjaysanju88/incident-triage-copilot/actions/workflows/ci.yml/badge.svg)

# Incident Triage Copilot

A human-in-the-loop incident triage system built with LangGraph, three custom MCP servers, hybrid RAG
(BM25 + vector) and local models through Ollama. It reads an alert, gathers evidence, retrieves runbooks,
suggests a root cause, and **never creates a ticket without a human decision**.

The main finding, which shaped the design: on my 30-incident benchmark, a small local model used as a
"judge" over retrieved runbooks was **less accurate than simply trusting the retrieval ranking**.
A small cloud model (`gemini-3.5-flash-lite`) did better, but on the dev set it only matched the ranking
(33% against 30%). It was ahead on the 10-incident held-out split (40% against 20%), which is too small to be
sure. So retrieval ranks, the model explains, code copies the fix steps, and a human approves every action.

All data is synthetic. Treat every number below as a rough baseline, not a general claim.

## How it works

```mermaid
flowchart LR
    A[Alert] --> B[gather: alert, metrics, logs via MCP]
    B --> C[retrieve: hybrid search over runbooks via MCP, plus an LLM query rewrite]
    C --> D[analyze: model compares 5 candidates, answer validated]
    D -->|low confidence, one retry| C
    D --> E[plan ticket: fix steps copied from the runbook file]
    E --> F{{human approval}}
    F -->|approve, edit or pick another runbook| G[create ticket via MCP]
    F -->|reject| H[no ticket]
```

- **MCP servers** (`src/mcp_servers`): `logs` (alert, metrics, log search), `kb` (runbook search and read),
  `tickets` (past incidents, create ticket). Read tools never expose the evaluation labels.
- **Graph** (`src/agents/graph.py`): the process is fixed in code (gather, retrieve, analyze). The model makes one
  judgment call. Fix steps are copied from the runbook file by code, never written by the model.
- **Approval gate** (`src/agents/approval.py`): a LangGraph `interrupt` with a SQLite checkpointer. A paused incident
  survives a restart. The ticket tool is only reachable behind the gate and refuses duplicates.
- **API and UI** (`src/api`, `src/ui`): FastAPI endpoints and a Streamlit review screen. The reviewer sees the evidence,
  can pick any of the five candidate runbooks, edit the title, approve or reject.

## Results

Synthetic benchmark: 25 runbooks, 30 incidents, one correct runbook per incident. One incident is 3.3 points.
Everything is generated into [`docs/RESULTS.md`](docs/RESULTS.md) by `scripts/make_results_table.py`.

| Method | Correct |
|---|---|
| First retrieved runbook, no model | **11 of 30 (37%)** |
| Right runbook in the top 3 | 15 of 30 (50%) |
| Right runbook among the 5 candidates (ceiling for any judge) | 19 of 30 (63%) |
| llama3.2 as judge, past incidents visible | 4 of 30 (13%) |
| llama3.2 as judge, past incidents hidden | 7 of 30 (23%) |
| gemini-3.5-flash-lite as judge, past incidents hidden (local embeddings) | 9 of 30 (30%) |
| gemini-3.5-flash-lite as judge, past incidents visible (Gemini embeddings) | 10 of 30 (33%) |

- The judge was right 21% of the time when the correct runbook was shown (chance with 5 options is 20%).
  With past incidents hidden it was 37% (`llama3.2`) and 47% (`gemini-3.5-flash-lite`).
- The model's own confidence was not informative: "medium" was right 4 of 25 times, "low" 0 of 5.
  For `gemini-3.5-flash-lite` (past incidents visible) "high" was right 9 of 24 times and "medium" 1 of 6.
- Gemini chose two generic runbooks, `db_connection_pool_exhausted` and `high_api_latency`, in 16 of its 20
  wrong answers. In the 10 incidents where the right runbook was not among the candidates it never answered
  "none of these"; it guessed, usually with "high" confidence. This is the next thing to fix.
- With Gemini embeddings the retrieval baseline moves (first retrieved: 9 of 30 against 11 of 30 with local
  embeddings), so judge rows are only fully comparable when they share the same embeddings.
- llama3.2 needs about 44 s and 200 output tokens per incident (`gemini-3.5-flash-lite` averages 29 s with local Ollama embeddings). `llama3.1:8b` (first 10 incidents, an earlier
  prompt version) took 142 s per incident and got 1 of 10 right, where retrieval alone got 3 of 10.
- A reviewer choosing among the 5 candidates has the right runbook available 63% of the time, which is why the
  review screen shows all five.

## What failed, and what I changed

1. **Hidden reasoning tokens.** `qwen3:4b` ignored `reasoning=False` on long prompts and wrote about 5,000 tokens
   per call: roughly 15 minutes per incident. Token counting exposed it. Switching to a model without a thinking
   mode brought it to about 44 seconds.
2. **A free-roaming agent skipped required steps** and wrote fixes from memory. I moved the process into graph
   structure and left only one judgment to the model.
3. **Constrained JSON output returned placeholder text** on long prompts ("Specific log lines that support the
   hypothesis"). I switched to labelled plain text with validation and one corrective re-ask.
4. **Evidence grounding.** Quoted evidence must appear in the real logs, otherwise confidence drops to low and
   the graph retries. This caught fabricated evidence.
5. **The model blended fix steps from two runbooks.** Code now copies the Fix section of the chosen runbook.
6. **My synthetic data gave every incident the same latency symptom,** which pulled the judge toward the generic
   `high_api_latency` runbook. Removing the shared metrics from the prompt helped only a little.
7. **Some labels are weak.** INC-002's logs say "pool exhausted" while its label is a config regression. The
   incidents were generated by a small model and only partly reviewed.
8. **Library drift.** `mcp` 2.x renamed `FastMCP`, and Python 3.14 broke a dependency build. The code supports
   both `mcp` versions and the project pins Python 3.12.

## Guardrails

- Approval is required before any write, and any reply other than an explicit approval counts as a rejection.
- Duplicate tickets are refused. Tool inputs are validated and give readable errors.
- The model's answer must name a real candidate runbook, compare at least two, and quote real log lines.
- Step limits, a read-only tool set for investigation, and no evaluation labels exposed through tools.
- Scripted-model tests cover the graph, the approval gate (including restart and resume), and the API.

Run `uv run pytest tests` (47 tests, no Ollama needed). CI runs them on every push. The evals are not part of CI because they need Ollama and take about 20 minutes.

## Observability

Every run is traced automatically via LangSmith (native LangChain/LangGraph integration, no extra
instrumentation code — just environment variables). Traces show per-node latency, every MCP tool call,
token usage, and the resolved human-approval decision.

![LangSmith overview](docs/langsmith-overview.png)
![LangGraph trace: approval gate and ticket filing](docs/langsmith-trace.png)

### Held-out check

To guard against overfitting to the same 30 incidents used throughout development, I set aside 10 of
them (INC-003, 005, 007, 009, 011, 013, 015, 018, 022, 027) and only ran this check once, at the end.

| | Full dev set (30) | Held-out subset (10) |
|---|---|---|
| Judge accuracy (top-1) | 23% | 30% |
| Accuracy when right runbook shown | 37% | 43% |
| First retrieved runbook (no model) | 37% | 40% |

`gemini-3.5-flash-lite` (past incidents visible, Gemini embeddings) on the same split:

| | Full dev set (30) | Held-out subset (10) |
|---|---|---|
| Judge accuracy (top-1) | 33% | 40% |
| Accuracy when right runbook shown | 50% | 57% |
| First retrieved runbook (no model) | 30% | 20% |

The held-out numbers are close to the dev numbers (within noise for a 10-incident sample), which is
some evidence the earlier tuning wasn't simply overfitting to the dev set — though with this few
incidents, that's a weak check, not a strong one.

## Limitations

- 30 synthetic incidents total (`data/incidents`): small, with some weak labels. 22 of the 25 runbooks were
  generated by a small model and not reviewed; some overlap heavily. 10 of the 30 were set aside as an unseen
  held-out split and evaluated only once (see "Held-out check" above).
- Small/lite models only (`llama3.2` and `gemini-3.5-flash-lite`). A larger reasoning model has not been tested, so "model too small" and "data too ambiguous" are not separated.
- Reviewers use personal tokens. Admins can reset incidents and prune completed checkpoints.
- Local concurrent approval and investigation tests use SQLite. Validate PostgreSQL under your deployment workload.

## Run it

Requires Python 3.12, [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).

```bash
ollama pull llama3.2
ollama pull nomic-embed-text
uv sync
uv run python -m src.rag.ingest                       # build the runbook index
uv run uvicorn src.api.main:app --port 8000           # terminal 1
uv run streamlit run src/ui/app.py                    # terminal 2
```

Put `OLLAMA_MODEL=llama3.2` and `EMBED_MODEL=nomic-embed-text` in a `.env` file.
The data is already included. Regenerating it can overwrite curated sections. The original commands were `python scripts/generate_data.py runbooks` and `... incidents`.

Docker Compose, local Kubernetes and a free Azure Container Apps deployment (with CI/CD from GitHub Actions)
are covered in [`DEPLOY.md`](DEPLOY.md).

Reproduce the evals:

```bash
uv run python -m evals.run_retrieval_eval          # dev set (30 incidents)
uv run python -m evals.run_retrieval_eval heldout  # unseen held-out split (10 incidents from the same dev set)
uv run python -m evals.run_graph_eval              # add "nopast", "heldout", or "fresh" as needed
uv run python scripts/make_results_table.py
```

## Layout

```
src/mcp_servers/   logs, tickets, knowledge-base MCP servers
src/rag/           ingestion, hybrid retrieval, query rewrite
src/agents/        graph, approval gate, state, MCP tool loader
src/api/           FastAPI service
src/ui/            Streamlit review screen
evals/             retrieval and workflow evals, saved results
scripts/           data generation, results table, demos
```



