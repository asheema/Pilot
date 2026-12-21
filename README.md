# Multi-Agent Proposal Assistant

A Slack-first, multi-agent workflow that turns discovery-call transcripts into editable client proposals. It uses Python 3.11+, Slack Bolt/SDK (Socket Mode), FastAPI, Chroma semantic vector search, SQLite persistence, Groq chat completions through the OpenAI-compatible Python client, and `python-docx`.

## What it does

- Accepts `.txt` / `.md` discovery transcripts uploaded in a Slack channel.
- Extracts company, industry, problem, goals, budget, timeline, stakeholders, constraints, evidence, ambiguities and missing fields.
- Retrieves semantically similar proposal passages from a persistent Chroma collection, with metadata filtering by source and industry.
- Generates a proposal outline and content using separate Intake, Research and Writer agents.
- Runs an independent QA agent to flag missing discovery details and unsupported numerical/client-specific claims.
- Delivers a formatted DOCX to Slack with Approve / Request a change actions.
- Answers follow-up questions using evidence-grounded transcript retrieval to retrieve evidence from the saved transcript/profile.
- Revises one targeted section and preserves the remaining sections.
- Persists transcript, profile, proposal sections, messages, approvals and document metadata in SQLite. New uploads in the same Slack user/channel continue the existing session.

## Important: assessment data

The uploaded assessment document lists `client_transcript.txt` and ten `proposal_*.txt` reference files, but those source `.txt` files were **not included in the upload**; only `assessment.docx` was provided. I have not fabricated them. Put the actual supplied text files in `data/proposals/` (proposal examples) and upload the client transcript in Slack during the demo. The vector index ingests every `*.txt` file in `data/proposals/` on startup. The folder contains an instructional marker that is ignored.

## Architecture

```text
Slack file upload / FastAPI upload
            |
            v
      Intake Agent ---------> SQLite session + transcript
            |
            v
      Research Agent -------> Chroma semantic vector DB
            |                    (proposal chunks + transcript chunks)
            v
      Writer Agent ---------> sectioned proposal draft
            |
            v
      Proposal QA Agent ----> evidence / missing-info flags
            |
            v
  DOCX generation + Slack delivery
            |
     Human approval / revision
            |
   targeted section update only
```

### Agent responsibilities

1. **Intake Agent** — extracts only facts supported by the transcript, stores evidence snippets, and flags missing fields/ambiguities. It does not fill gaps with assumptions.
2. **Research Agent** — embeds the query and retrieves meaning-related proposal chunks from Chroma. Results include source filename, industry, chunk index and distance. Metadata filtering narrows by document type and industry; broad semantic fallback is used if the industry filter has no matches.
3. **Writer Agent** — first reasons about a client-specific outline, then drafts sections from verified intake facts and retrieved examples. Reference proposals guide structure/style, not client facts. Missing budget/timeline remain explicitly unconfirmed.
4. **Proposal QA Agent (added)** — independently checks missing information and unsupported numbers/claims. QA notes are included in the DOCX as an internal-review page, so they must be resolved before external sharing.

The follow-up assistant uses session-scoped transcript retrieval. Its tools are `search_client_transcript` (semantic transcript retrieval) and `get_saved_client_profile` (structured state retrieval).

## Run locally

### 1. Requirements

- Python 3.11+
- Slack workspace with permission to install a bot
- Groq API key
- Slack bot token (`xoxb-...`) and app-level token (`xapp-...`) with Socket Mode enabled

### 2. Install

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set values in `.env`:

```dotenv
GROQ_API_KEY=...
GROQ_MODEL=openai/gpt-oss-120b
SLACK_BOT_TOKEN=xoxb-...
SLACK_APP_TOKEN=xapp-...
SLACK_SIGNING_SECRET=...
```

The first Chroma startup downloads the `all-MiniLM-L6-v2` sentence-transformer model. Ensure outbound network access on first run. The model then runs locally for embeddings.

### 3. Configure Slack

Create a Slack app, enable **Socket Mode**, create an app-level token with `connections:write`, and install the bot. Add bot token scopes:

- `chat:write`
- `files:read`
- `files:write`
- `app_mentions:read`
- `channels:history` (for public-channel message events)
- `groups:history` (if using private channels)
- `im:history` (if using DMs)

Subscribe to bot events `file_shared` and `message.channels`, `message.groups`, `message.im`. Enable interactivity for button actions. Invite the bot to the target channel. Socket Mode carries events without a public request URL.

### 4. Add proposal seed data

Copy the assessment's actual `proposal_*.txt` examples into `data/proposals/`. The service ingests them into Chroma at startup. The index is persistent under `storage/chroma`; SQLite is under `storage/proposals.db`.

### 5. Start

```bash
python run.py
```

FastAPI is available at `http://localhost:8000`; API docs at `/docs`. Slack Socket Mode runs in a background thread. Health check: `GET /health`.

## Demo flow

1. Invite the bot to a Slack channel.
2. Upload `client_transcript.txt` as a `.txt` file.
3. The bot creates/continues the user's channel session, extracts the profile, retrieves reference chunks, drafts sections, runs QA, and uploads the DOCX.
4. Review the DOCX and QA flags. Click **Approve draft** or send a targeted request such as `Make the Proposed Solution section more detailed`.
5. Ask a fact question such as `What did the client say about their deadline?`. The assistant searches the persisted transcript and answers only from evidence.
6. Return later in the same channel and continue. Uploading another transcript adds it to that session's transcript history.

## Local API

- `POST /sessions?user_id=demo&channel_id=local`
- `POST /upload/{session_id}` — multipart `.txt` / `.md`
- `POST /ask` — JSON `{ "session_id": "...", "question": "..." }`
- `POST /revise` — JSON `{ "session_id": "...", "instruction": "..." }`
- `GET /sessions/{session_id}`
- `GET /health`

## Configuration and safety notes

- Max transcript upload size: 10 MB; only UTF-8 `.txt` / `.md` is accepted.
- The LLM API key is never embedded in source code.
- SQLite stores session state locally; Chroma stores embeddings and source metadata locally.
- The QA page is an internal review aid, not a guarantee of factual correctness. A consultant must review and approve before sending externally.
- For production deployment, replace local SQLite with managed PostgreSQL, add workspace/user authorization, encrypted secrets and storage, retention/deletion controls, structured logs, rate limits, malware scanning, retries/queueing, monitoring, and automated evaluation.
- Without `GROQ_API_KEY`, the service can start and use the semantic index, but AI drafting/revision is limited; configure the key for the intended full workflow.

## Tests

```bash
pytest -q
```

The tests cover conservative intake fallback, section-level revision mapping assumptions and document output. Integration testing requires the configured OpenAI and Slack credentials plus the assessment seed files.


## Deploy the Streamlit demo

A Streamlit frontend is included at the repository root as `streamlit_app.py`.

1. Push all project files to a GitHub repository. Keep `streamlit_app.py` at the repository root.
2. Visit https://share.streamlit.io/ and select **Create app**.
3. Choose the repository, branch, and `streamlit_app.py` as the main file.
4. Under **App settings → Secrets**, add:

```toml
GROQ_API_KEY = "your-groq-api-key"
GROQ_MODEL = "openai/gpt-oss-120b"
```

5. Deploy. Streamlit will assign a public `*.streamlit.app` URL.

Upload the assessment's `proposal_*.txt` reference files in the Knowledge base area and click **Index proposal examples**. The uploaded assessment contained the instructions document only, not those seed text files.

### Deployment limitations and security

- The UI supports transcript upload, four-agent generation, profile/evidence review, semantic retrieval trace, transcript Q&A, targeted revisions and DOCX download.
- The original Slack Bolt bot and FastAPI backend are retained. Slack Socket Mode must run as a separate always-on worker with Slack credentials; Streamlit Community Cloud is the public demo UI, not a persistent worker host.
- This demo currently stores SQLite and Chroma data on local app storage. Streamlit Community Cloud storage is not guaranteed durable across rebuilds/redeployments. For reliable production persistence, use managed PostgreSQL and persistent/hosted vector storage.
- The first startup downloads the sentence-transformer embedding model and can take several minutes.
- Never commit `.env`, API keys, Slack tokens, or signing secrets. Configure secrets in Streamlit settings.
- Validate the full workflow with your credentials and actual seed data before submitting. No public URL is created until you deploy the GitHub repository through Streamlit Community Cloud.
