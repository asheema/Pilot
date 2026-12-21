# Architecture and Engineering Decisions

## Goal

Build a Slack-based assistant that converts discovery transcripts into client-specific proposal DOCX files, supports grounded follow-up questions and targeted revisions, and preserves state between sessions.

## Architecture

The workflow is split into four agents rather than a single prompt. Intake extracts a typed client profile and evidence. Research retrieves semantically similar passages from a persistent Chroma collection. Writer reasons about a client-specific outline and drafts each section. An independent QA agent flags missing information and claims/numbers that may not be supported. This separation makes failures easier to isolate and gives the consultant visible review points.

Slack Bolt with Socket Mode was selected because the assessment requires a Slack bot (not a webhook). FastAPI exposes a local API for testing and integration. SQLite was selected for a low-friction local assessment setup; Chroma persists embeddings independently. `python-docx` creates the deliverable. OpenAI is used for language reasoning and function calling; `all-MiniLM-L6-v2` supplies local semantic embeddings, avoiding an embedding API dependency for every retrieval.

## Retrieval and state

Proposal files are chunked by paragraph with a configurable character window and overlap. Each chunk stores `source_type`, `industry`, filename, document ID and chunk number. Research queries Chroma using semantic embeddings and metadata filters, then falls back to proposal-wide semantic retrieval if an exact industry filter returns no results. Transcript chunks are indexed separately and used by follow-up tools, so the system has two distinct RAG sources. IDs are deterministic and upserted, making startup ingestion repeatable.

SQLite stores session identity, transcript, structured profile, section content, latest DOCX path, messages, approvals and document metadata. Session continuity is keyed by Slack user and channel. A subsequent upload appends to the saved transcript instead of creating an unrelated session.

## Reliability and human control

The intake agent leaves unknown fields empty and records them as missing. The writer is instructed not to invent budget, deadlines, metrics or commitments. The QA agent runs after drafting and adds internal review notes to the DOCX. The Slack approval button records a human decision. Revision requests are mapped to one existing section; only that section is regenerated and the other section values are retained.

## Additional technique

An independent evidence-audit agent is included beyond the three required agents. It checks the proposal against the transcript and flags suspicious numeric commitments and unsupported claims. The follow-up assistant also uses actual LLM function calling to invoke transcript search and profile lookup tools, rather than relying on the model's conversational memory.

## Trade-offs and unfinished production work

The assessment upload contained only the four-page assessment DOCX; the listed transcript and proposal `.txt` seed files were not attached. Therefore no seed content was invented. The project is ready to ingest those files when supplied, but retrieval quality cannot be evaluated against the employer's actual examples until then.

SQLite and local Chroma are appropriate for a reproducible assessment demo, not concurrent multi-tenant production. Production hardening should add PostgreSQL, authorization checks, encryption, retention policies, queue-backed processing, retry/idempotency controls, observability, automated RAG/proposal evaluation, and a formal approval policy. QA flags are advisory and human review remains mandatory. Slack permissions and workspace installation must be configured by the evaluator.
