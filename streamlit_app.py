import io
import json
import os
import sys
from pathlib import Path

import streamlit as st

# Read deployment secrets before importing modules that create DB/LLM clients.
SECRET_KEYS = (
    "GROQ_API_KEY", "GROQ_MODEL", "DATABASE_PATH", "CHROMA_PATH",
    "PROPOSAL_SEED_DIR", "OUTPUT_DIR", "SLACK_BOT_TOKEN",
    "SLACK_APP_TOKEN", "SLACK_SIGNING_SECRET",
)
for key in SECRET_KEYS:
    try:
        value = st.secrets.get(key)
        if value is not None:
            os.environ[key] = str(value)
    except Exception:
        pass

BASE = Path(__file__).resolve().parent
if not (BASE / "app" / "__init__.py").exists():
    nested = BASE / "proposal_agent"
    if (nested / "app" / "__init__.py").exists():
        BASE = nested
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

os.environ.setdefault("DATABASE_PATH", str(BASE / "storage" / "proposals.db"))
os.environ.setdefault("CHROMA_PATH", str(BASE / "storage" / "chroma"))
os.environ.setdefault("PROPOSAL_SEED_DIR", str(BASE / "data" / "proposals"))
os.environ.setdefault("OUTPUT_DIR", str(BASE / "storage" / "generated"))
for folder in ("storage", "data/proposals"):
    (BASE / folder).mkdir(parents=True, exist_ok=True)

st.set_page_config(
    page_title="ProposalPilot | Agentic Proposal Studio",
    page_icon="✦",
    layout="wide",
)


@st.cache_resource(show_spinner="Loading ProposalPilot agents and search index…")
def load_system():
    from app.orchestrator import orchestrator
    from app.db import store
    from app.services.vector_store import index
    from app.services.docx import docx_service
    from app.services.llm import llm
    return orchestrator, store, index, docx_service, llm


def extract_document(upload):
    raw = upload.getvalue()
    filename = upload.name.lower()
    if filename.endswith((".txt", ".md")):
        return raw.decode("utf-8-sig", errors="replace")
    if filename.endswith(".docx"):
        from docx import Document
        doc = Document(io.BytesIO(raw))
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text.strip() for cell in row.cells))
        return "\n".join(parts)
    if filename.endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    raise ValueError("Supported formats: TXT, MD, DOCX and text-based PDF.")


def make_doc(session_id, sections, issues, store, docx_service):
    session = store.get_session(session_id) or {}
    path = docx_service.build(
        session_id,
        session.get("client_name") or "Client to confirm",
        sections,
        issues,
    )
    store.update(session_id, latest_docx=path)
    return path


def render_qa(session_id):
    from app.services.qa_assistant import answer_question

    st.subheader("Ask me anything about this client")
    st.caption("Answers are restricted to this project's transcript and saved client profile.")
    question = st.text_input(
        "Your question",
        placeholder="What are the client's main requirements?",
        key=f"question_{session_id}",
    )
    if st.button("Ask", key=f"ask_{session_id}", disabled=not question.strip()):
        with st.spinner("Searching this project's transcript…"):
            answer = answer_question(session_id, question.strip())
        try:
            from app.db import store as message_store
            message_store.add_message(session_id, "user", question.strip())
            message_store.add_message(session_id, "assistant", answer)
        except Exception:
            pass
        st.markdown("**Answer**")
        st.write(answer)


def main():
    st.markdown(
        """
        <style>
        .block-container{padding-top:1.7rem;max-width:1280px}
        .hero{padding:1.4rem 1.6rem;border-radius:16px;
        background:linear-gradient(115deg,#10243b,#17608a);color:white;margin-bottom:1rem}
        .hero h1{color:white;margin:0;font-size:2.15rem}
        .hero p{color:#d8eafa;margin:.35rem 0 0}
        </style>
        <div class="hero"><h1>✦ ProposalPilot</h1>
        <p>Agentic proposal automation · Semantic research · Evidence-aware drafting</p></div>
        """,
        unsafe_allow_html=True,
    )

    try:
        orchestrator, store, index, docx_service, llm = load_system()
    except Exception as exc:
        st.error("ProposalPilot could not load its services. Check the deployment logs and requirements.")
        st.exception(exc)
        st.stop()

    with st.sidebar:
        st.title("Workspace")
        st.caption("Consultant AI proposal workbench")
        st.markdown("**Agent pipeline**")
        st.markdown("1. Intake — client facts and evidence")
        st.markdown("2. Research — semantic proposal retrieval")
        st.markdown("3. Writer — tailored proposal drafting")
        st.markdown("4. QA — missing facts and unsupported claims")
        st.divider()
        st.subheader("Resume a project")
        resume_id = st.text_input("Project / session ID", placeholder="Paste a saved project ID")
        if st.button("Load project", use_container_width=True):
            if resume_id.strip() and store.get_session(resume_id.strip()):
                st.session_state["proposal_session_id"] = resume_id.strip()
                st.rerun()
            else:
                st.error("No project was found with that ID.")

    if not llm.available:
        st.warning(
            "AI features need GROQ_API_KEY. Add it in Streamlit → App settings → Secrets. "
            "Without the key, conservative fallback drafting and transcript excerpt retrieval are available."
        )

    sid = st.session_state.get("proposal_session_id")
    session = store.get_session(sid) if sid else None

    if not session:
        st.info("Start by uploading a discovery-call transcript.")
        st.subheader("1 · Discovery transcript")
        transcript_file = st.file_uploader(
            "Upload transcript", type=["txt", "md", "docx", "pdf"], key="transcript_upload"
        )
        if transcript_file is not None:
            try:
                transcript = extract_document(transcript_file)
                if not transcript.strip():
                    st.error("No readable text was found in this file.")
                else:
                    with st.expander("Preview uploaded transcript"):
                        st.text(transcript[:12000])
                    if st.button("Run four-agent workflow", type="primary", use_container_width=True):
                        try:
                            with st.status("Running the agent workflow…", expanded=True) as status:
                                new_sid = store.create_session("streamlit_user", "streamlit")
                                st.write("Intake Agent · extracting client facts")
                                result = orchestrator.process(new_sid, transcript)
                                st.write(f"Research Agent · retrieved {len(result.get('context', []))} reference passages")
                                st.write("Writer Agent · drafting proposal sections")
                                st.write("QA Agent · checking missing and unsupported details")
                                path = make_doc(
                                    new_sid, result["sections"], result["qa_issues"], store, docx_service
                                )
                                st.session_state["proposal_session_id"] = new_sid
                                st.session_state["last_result"] = result
                                st.session_state["last_docx_path"] = path
                                status.update(label="Proposal draft created", state="complete")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"The workflow could not complete: {exc}")
                            st.exception(exc)
            except Exception as exc:
                st.error(f"Could not read the uploaded file: {exc}")

        st.divider()
        st.subheader("2 · Proposal knowledge base")
        seed_files = st.file_uploader(
            "Upload past proposal examples", type=["txt", "md"],
            accept_multiple_files=True, key="seed_uploads"
        )
        if seed_files and st.button("Index proposal examples"):
            try:
                total = 0
                for file in seed_files:
                    text = file.getvalue().decode("utf-8-sig", errors="replace")
                    if text.strip():
                        industry = Path(file.name).stem.replace("proposal_", "").replace("_", " ").title()
                        total += index.add_text(
                            Path(file.name).stem, text, "proposal", industry, file.name
                        )
                st.success(f"Indexed {total} text chunks from {len(seed_files)} file(s).")
            except Exception as exc:
                st.error(f"Indexing failed: {exc}")
        return

    # Always reload persisted data; never rely only on transient Streamlit session state.
    session = store.get_session(sid) or {}
    st.caption(f"Project ID: `{sid}` · Last updated: {session.get('updated_at', 'unknown')}")
    if st.button("＋ Start a new project"):
        for key in ("proposal_session_id", "last_result", "last_docx_path"):
            st.session_state.pop(key, None)
        st.rerun()

    from app.models import ClientProfile
    try:
        profile_json = session.get("profile_json") or "{}"
        profile = ClientProfile.model_validate_json(profile_json) if profile_json != "{}" else ClientProfile()
    except Exception:
        profile = ClientProfile()
    sections = json.loads(session.get("sections_json") or "{}")
    if not sections:
        st.warning("This project has a transcript but no proposal draft yet.")
        render_qa(sid)
        return

    # Rebuild the research view from persistent Chroma data when a browser session is refreshed.
    result_cache = st.session_state.get("last_result", {})
    research_hits = result_cache.get("context")
    if research_hits is None:
        try:
            research_hits = index.search(
                " ".join([profile.industry or "", profile.problem or "", session.get("transcript", "")[:1000]]),
                source_type="proposal",
                industry=profile.industry,
            )
        except Exception:
            research_hits = []

    proposal_tab, facts_tab, research_tab, history_tab = st.tabs(
        ["Proposal studio", "Client intelligence", "Research trail", "Project history"]
    )

    with proposal_tab:
        left, right = st.columns([1.6, 1])
        with left:
            st.subheader("Proposal draft")
            for title, body in sections.items():
                with st.expander(title, expanded=title.lower() in ("executive summary", "proposed solution")):
                    st.write(body)
        with right:
            st.subheader("QA review")
            qa_issues = result_cache.get("qa_issues")
            if qa_issues is None:
                qa_issues = []
                if profile.missing_fields:
                    qa_issues.append("Missing client information: " + ", ".join(profile.missing_fields))
                qa_issues.extend("Ambiguity: " + str(x) for x in profile.ambiguities)
            if qa_issues:
                for issue in qa_issues:
                    st.warning(issue)
            else:
                st.info("No stored QA flags. Review the source transcript before sharing externally.")
            st.subheader("Export")
            doc_path = st.session_state.get("last_docx_path") or session.get("latest_docx")
            if doc_path and Path(doc_path).is_file():
                st.download_button(
                    "Download proposal (DOCX)", Path(doc_path).read_bytes(),
                    file_name=f"proposal_{sid[:8]}.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    type="primary", use_container_width=True,
                )
            if st.button("Regenerate DOCX", use_container_width=True):
                try:
                    path = make_doc(sid, sections, qa_issues, store, docx_service)
                    st.session_state["last_docx_path"] = path
                    st.success("DOCX regenerated.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not create DOCX: {exc}")

        st.divider()
        st.subheader("Revise one proposal section")
        instruction = st.text_area(
            "Requested change",
            placeholder="Make the Proposed Solution section more detailed, using only confirmed client information…",
            key=f"revision_{sid}",
        )
        if st.button("Revise proposal", type="primary", disabled=not instruction.strip()):
            try:
                with st.spinner("Writer Agent revising and QA Agent checking…"):
                    revised = orchestrator.revise(sid, instruction.strip())
                    path = make_doc(
                        sid, revised["sections"], revised["qa_issues"], store, docx_service
                    )
                    st.session_state["last_result"] = {
                        "sections": revised["sections"], "qa_issues": revised["qa_issues"],
                        "context": research_hits,
                    }
                    st.session_state["last_docx_path"] = path
                st.success(f"Updated section: {revised['changed_section']}")
                st.rerun()
            except Exception as exc:
                st.error(f"Revision failed: {exc}")

        st.divider()
        render_qa(sid)

    with facts_tab:
        st.subheader("Client intelligence")
        st.caption("Extracted facts are based on the uploaded discovery transcript.")
        fact_rows = [
            ("Company", profile.company_name),
            ("Industry", profile.industry),
            ("Problem / challenge", profile.problem),
            ("Budget", profile.budget),
            ("Timeline", profile.timeline),
            ("Goals", ", ".join(profile.goals) if profile.goals else None),
            ("Stakeholders", ", ".join(profile.stakeholders) if profile.stakeholders else None),
            ("Constraints", ", ".join(profile.constraints) if profile.constraints else None),
        ]
        for start in range(0, len(fact_rows), 2):
            cols = st.columns(2)
            for col, (label, value) in zip(cols, fact_rows[start:start + 2]):
                with col:
                    st.markdown(f"**{label}**")
                    st.write(value or "Not identified in transcript")
        if profile.missing_fields:
            st.warning("Information to confirm: " + ", ".join(profile.missing_fields))
        if profile.ambiguities:
            st.warning("Ambiguities requiring review")
            for item in profile.ambiguities:
                st.write(f"• {item}")
        st.subheader("Evidence from the transcript")
        if profile.evidence:
            for field, snippets in profile.evidence.items():
                if snippets:
                    with st.expander(field.replace("_", " ").title()):
                        for snippet in snippets:
                            st.write(f"“{snippet}”")
        else:
            st.info("The intake agent did not return separate evidence snippets. Use the transcript below to verify extracted facts.")
        with st.expander("Open source transcript"):
            st.text(session.get("transcript") or "No transcript stored.")

    with research_tab:
        st.subheader("Research trail")
        st.caption("Semantic matches from the proposal knowledge base. Reference material is not treated as evidence of client facts.")
        if research_hits:
            for number, hit in enumerate(research_hits, 1):
                metadata = hit.get("metadata") or {}
                st.markdown(
                    f"**{number}. {metadata.get('filename', 'Reference document')}** · "
                    f"{metadata.get('industry', 'Unknown industry')} · "
                    f"distance `{hit.get('distance', 0):.3f}`"
                )
                st.write(hit.get("text", ""))
                st.divider()
        else:
            st.info("No proposal reference passages were retrieved. Upload and index TXT/MD examples before starting a project to populate this trail.")

    with history_tab:
        st.subheader("Project history")
        st.markdown("**Project details**")
        st.json({
            "session_id": sid,
            "status": session.get("status"),
            "created_at": session.get("created_at"),
            "updated_at": session.get("updated_at"),
            "transcript_characters": len(session.get("transcript") or ""),
            "proposal_sections": len(sections),
            "latest_docx": session.get("latest_docx"),
        })
        with st.expander("Transcript"):
            st.text(session.get("transcript") or "")
        try:
            history = store.history(sid)
        except Exception:
            history = []
        st.markdown("**Conversation history**")
        if history:
            for item in history:
                st.markdown(f"**{item.get('role', 'message').title()}**")
                st.write(item.get("content", ""))
        else:
            st.info("No saved Q&A or chat messages for this project yet.")
        with st.expander("Proposal sections as saved"):
            st.json(sections)


if __name__ == "__main__":
    main()
