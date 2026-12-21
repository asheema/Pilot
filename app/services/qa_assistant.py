"""Evidence-grounded follow-up Q&A scoped to one saved project."""
from app.db import store
from app.services.llm import llm
from app.services.vector_store import index


def answer_question(session_id: str, question: str) -> str:
    session = store.get_session(session_id)
    if not session:
        return "I could not find this project. Upload a transcript or load a valid project ID."

    transcript = session.get("transcript") or ""
    profile = session.get("profile_json") or "{}"
    if not transcript.strip():
        return "This project does not have a saved transcript yet."

    try:
        hits = index.search(
            question,
            source_type="transcript",
            top_k=5,
            doc_id=session_id,
        )
    except Exception:
        hits = []

    excerpts = [item.get("text", "") for item in hits if item.get("text")]
    if not excerpts:
        # Safe fallback: the transcript belongs to this session and is the source of truth.
        excerpts = [transcript[:7000]]

    if not llm.available:
        return (
            "GROQ_API_KEY is not configured, so AI-generated answers are unavailable. "
            "Relevant source text from this project:\\n\\n" + "\\n\\n".join(excerpts[:3])
        )

    prompt = (
        "Answer the consultant's question using ONLY this project's saved client profile "
        "and transcript excerpts. Do not use other projects or outside knowledge. "
        "Never invent facts. If the evidence does not answer the question, say "
        "'This is not specified in the uploaded transcript.' Be concise and identify "
        "the supporting transcript detail.\\n\\n"
        f"CLIENT PROFILE JSON:\\n{profile}\\n\\n"
        f"TRANSCRIPT EXCERPTS:\\n{chr(10).join(excerpts)}\\n\\n"
        f"QUESTION:\\n{question}"
    )
    try:
        answer = llm.ask(
            "You are ProposalPilot, an evidence-grounded client discovery assistant.",
            prompt,
            temperature=0.1,
        )
        return answer or "This is not specified in the uploaded transcript."
    except Exception:
        return (
            "I could not generate an AI answer right now. Relevant source text:\\n\\n"
            + "\\n\\n".join(excerpts[:3])
        )
