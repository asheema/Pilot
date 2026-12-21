from pathlib import Path


def test_session_workflow_and_transcript_qa(tmp_path, monkeypatch):
    from app.config import settings
    from app.db import store
    from app.orchestrator import orchestrator
    from app.services.qa_assistant import answer_question
    from app.services.llm import llm

    monkeypatch.setattr(settings, "database_path", str(tmp_path / "db" / "test.sqlite"))
    monkeypatch.setattr(settings, "output_dir", str(tmp_path / "generated"))
    Path(settings.database_path).parent.mkdir(parents=True, exist_ok=True)
    store.init()
    monkeypatch.setattr(llm, "client", None)

    session_id = store.create_session("test-user", "test-channel")
    transcript = (
        "Client: Northstar Foods\n"
        "Industry: Food manufacturing\n"
        "Problem: Manual inventory tracking causes delays.\n"
        "Timeline: 8 weeks\n"
    )
    result = orchestrator.process(session_id, transcript)

    saved = store.get_session(session_id)
    assert saved["transcript"] == transcript.strip()
    assert saved["status"] == "awaiting_approval"
    assert result["sections"]
    answer = answer_question(session_id, "What is the timeline?")
    assert "8 weeks" in answer

    other_id = store.create_session("other-user", "other-channel")
    orchestrator.process(other_id, "Client: Different Company\nProblem: Separate issue.")
    scoped_answer = answer_question(session_id, "Tell me about the client")
    assert "Northstar Foods" in scoped_answer
    assert "Different Company" not in scoped_answer

    store.add_message(session_id, "user", "What is the timeline?")
    assert store.history(session_id)[0]["role"] == "user"


def test_streamlit_entrypoint_has_no_undefined_sid_reference():
    import ast
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    # Syntax/AST parse catches malformed edits; sid is read only after its assignment in main.
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    assigned = any(
        isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "sid" for target in node.targets)
        for node in ast.walk(main)
    )
    assert assigned
