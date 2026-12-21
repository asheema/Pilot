"""Callable retrieval tools for integrations; all transcript search is session-scoped."""
import json
from app.services.vector_store import index
from app.db import store


def search_client_transcript(session_id: str, question: str) -> str:
    if not store.get_session(session_id):
        return "[]"
    hits = index.search(
        question, source_type="transcript", top_k=4, doc_id=session_id
    )
    return json.dumps([
        {"excerpt": hit.get("text", ""), "distance": hit.get("distance")}
        for hit in hits
    ])


def get_saved_client_profile(session_id: str) -> str:
    session = store.get_session(session_id)
    return session.get("profile_json", "{}") if session else "{}"


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "search_client_transcript",
            "description": "Search only this project's transcript for evidence relevant to the question.",
            "parameters": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string"},
                    "question": {"type": "string"},
                },
                "required": ["session_id", "question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_saved_client_profile",
            "description": "Retrieve this project's saved client profile.",
            "parameters": {
                "type": "object",
                "properties": {"session_id": {"type": "string"}},
                "required": ["session_id"],
            },
        },
    },
]
TOOL_IMPL = {
    "search_client_transcript": search_client_transcript,
    "get_saved_client_profile": get_saved_client_profile,
}
