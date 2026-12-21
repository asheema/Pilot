from app.agents.intake import IntakeAgent
from app.services.docx import docx_service
from pathlib import Path

def test_intake_does_not_guess_missing_fields(monkeypatch):
    from app.services import llm as llm_module
    monkeypatch.setattr(llm_module.llm,'client',None)
    profile=IntakeAgent().run('We discussed improving operations.')
    assert profile.budget is None
    assert 'budget' in profile.missing_fields
    assert 'timeline' in profile.missing_fields

def test_docx_created(tmp_path,monkeypatch):
    from app import config
    monkeypatch.setattr(config.settings,'output_dir',str(tmp_path))
    path=docx_service.build('12345678-abcd','Example Co',{'Cover':'Proposal','Executive Summary':'Summary'},['Confirm budget'])
    assert Path(path).exists()
    assert Path(path).stat().st_size>0
