import json,re
from app.models import ClientProfile
from app.services.llm import llm

class IntakeAgent:
    name='Intake Agent'
    def run(self,transcript:str)->ClientProfile:
        if llm.available:
            raw=llm.ask('You are a careful discovery-call analyst. Extract only facts explicitly supported by the transcript. Never infer a budget, deadline, stakeholder, company, or commitment. Use null for unknown scalar fields and empty arrays for unknown lists. Include short verbatim evidence snippets for every populated field. Return JSON matching keys: company_name, industry, problem, goals, budget, timeline, stakeholders, constraints, ambiguities, evidence.',transcript,json_mode=True)
            try:
                data=json.loads(raw or '{}')
                known=['company_name','industry','problem','goals','budget','timeline','stakeholders']
                data['missing_fields']=[x for x in known if not data.get(x)]
                return ClientProfile.model_validate(data)
            except Exception: pass
        # Conservative fallback: identify obvious labels, otherwise explicitly mark unknown.
        def labelled(pattern):
            m=re.search(pattern,transcript,re.I|re.M); return m.group(1).strip() if m else None
        p=ClientProfile(company_name=labelled(r'(?:company|client)\s*[:\-]\s*(.+)'),industry=labelled(r'industry\s*[:\-]\s*(.+)'),problem=labelled(r'(?:problem|challenge)\s*[:\-]\s*(.+)'),budget=labelled(r'budget\s*[:\-]\s*(.+)'),timeline=labelled(r'(?:timeline|deadline)\s*[:\-]\s*(.+)'))
        p.missing_fields=[k for k in ['company_name','industry','problem','goals','budget','timeline','stakeholders'] if not getattr(p,k)]
        return p
