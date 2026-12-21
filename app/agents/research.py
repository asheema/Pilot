from app.services.vector_store import index
from app.services.llm import llm

class ResearchAgent:
    name='Research Agent'
    def run(self,profile,transcript):
        query=' '.join(x for x in [profile.industry,profile.problem,' '.join(profile.goals),transcript[:1200]] if x)
        hits=index.search(query,source_type='proposal',industry=profile.industry)
        # The agent returns traceable snippets and metadata; it does not copy whole proposals.
        return hits
