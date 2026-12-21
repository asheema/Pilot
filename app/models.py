from pydantic import BaseModel, Field
from typing import Optional, Literal

class ClientProfile(BaseModel):
    company_name: Optional[str] = None
    industry: Optional[str] = None
    problem: Optional[str] = None
    goals: list[str] = Field(default_factory=list)
    budget: Optional[str] = None
    timeline: Optional[str] = None
    stakeholders: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    evidence: dict[str, list[str]] = Field(default_factory=dict)

class AgentState(BaseModel):
    session_id: str
    transcript: str
    profile: ClientProfile = Field(default_factory=ClientProfile)
    retrieved_context: list[dict] = Field(default_factory=list)
    outline: list[str] = Field(default_factory=list)
    sections: dict[str, str] = Field(default_factory=dict)
    qa_issues: list[str] = Field(default_factory=list)
    status: Literal['intake','needs_clarification','draft','awaiting_approval','approved','error'] = 'intake'
