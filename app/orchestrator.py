import json
from app.agents.intake import IntakeAgent
from app.agents.research import ResearchAgent
from app.agents.writer import WriterAgent
from app.agents.quality import QualityAgent
from app.db import store
from app.services.vector_store import index

intake=IntakeAgent(); research=ResearchAgent(); writer=WriterAgent(); qa=QualityAgent()

class ProposalOrchestrator:
    def process(self,session_id,transcript):
        # Persist transcript first so a crash never loses the source of truth.
        old=store.get_session(session_id)
        combined=(old.get('transcript','')+'\n\n'+transcript).strip() if old else transcript
        store.update(session_id,transcript=combined,status='intake')
        index.add_text(session_id,combined,'transcript','unknown',f'transcript_{session_id}.txt')
        profile=intake.run(combined)
        hits=research.run(profile,combined)
        outline=writer.create_outline(profile,hits)
        sections=writer.write(profile,combined,hits,outline)
        issues=qa.run(sections,profile,combined,hits)
        store.update(session_id,profile_json=profile.model_dump_json(),sections_json=json.dumps(sections),status='awaiting_approval',client_name=profile.company_name or 'Client to confirm')
        return {'profile':profile,'context':hits,'outline':outline,'sections':sections,'qa_issues':issues,'status':'awaiting_approval'}
    def revise(self,session_id,instruction):
        s=store.get_session(session_id)
        if not s: raise ValueError('Session not found')
        profile=__import__('app.models',fromlist=['ClientProfile']).ClientProfile.model_validate_json(s['profile_json'])
        sections=json.loads(s['sections_json'] or '{}')
        if not sections: raise ValueError('No proposal draft exists yet')
        if not __import__('app.services.llm',fromlist=['llm']).llm.available: raise RuntimeError('GROQ_API_KEY is required for AI revisions')
        # Resolve a target section with a small classification call; edit exactly one section.
        from app.services.llm import llm
        names=list(sections)
        target=llm.ask('Choose exactly one section title from the supplied list that best matches the requested change. Return only the exact title. If unclear, choose the closest section.',json.dumps({'sections':names,'request':instruction}))
        target=(target or '').strip().strip('"')
        if target not in sections: raise ValueError('Could not map that request to one proposal section. Mention the section name explicitly.')
        hits=research.run(profile,s['transcript'])
        sections[target]=writer.revise_section(target,sections[target],instruction,profile,s['transcript'],hits)
        issues=qa.run(sections,profile,s['transcript'],hits)
        store.update(session_id,sections_json=json.dumps(sections),status='awaiting_approval')
        return {'sections':sections,'changed_section':target,'qa_issues':issues}

orchestrator=ProposalOrchestrator()
