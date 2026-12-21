from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel
from pathlib import Path
import shutil, uuid, json
from app.config import settings
from app.db import store
from app.orchestrator import orchestrator
from app.services.docx import docx_service
from app.services.vector_store import index
from app.services.qa_assistant import answer_question

app=FastAPI(title='Multi-Agent Proposal Assistant',version='1.0.0',description='Slack-first multi-agent proposal automation with semantic RAG and persistent sessions.')

@app.on_event('startup')
def startup():
    # Idempotent: persistent Chroma IDs are upserted, so restarts do not duplicate seed chunks.
    index.ingest_directory(settings.proposal_seed_dir)

@app.get('/health')
def health(): return {'status':'ok','vector_collection':'proposal_knowledge','seed_directory':settings.proposal_seed_dir}

class ReviseRequest(BaseModel): session_id:str; instruction:str
class AskRequest(BaseModel): session_id:str; question:str

@app.post('/sessions')
def create_session(user_id:str='local-demo',channel_id:str='local'):
    sid=store.create_session(user_id,channel_id); return {'session_id':sid}

@app.post('/upload/{session_id}')
async def upload_transcript(session_id:str,file:UploadFile=File(...)):
    if not file.filename.lower().endswith(('.txt','.md')): raise HTTPException(400,'Upload a .txt or .md transcript.')
    raw=await file.read()
    if len(raw)>10*1024*1024: raise HTTPException(413,'Transcript exceeds 10 MB limit.')
    try: text=raw.decode('utf-8-sig')
    except UnicodeDecodeError: raise HTTPException(400,'Transcript must be UTF-8 text.')
    if not text.strip(): raise HTTPException(400,'Transcript is empty.')
    if not store.get_session(session_id): raise HTTPException(404,'Session not found.')
    result=orchestrator.process(session_id,text)
    path=docx_service.build(session_id,result['profile'].company_name,result['sections'],result['qa_issues'])
    store.update(session_id,latest_docx=path)
    return {'session_id':session_id,'profile':result['profile'].model_dump(),'missing_fields':result['profile'].missing_fields,'retrieved_chunks':len(result['context']),'outline':result['outline'],'sections':result['sections'],'qa_issues':result['qa_issues'],'docx_path':path,'status':result['status']}

@app.post('/revise')
def revise(req:ReviseRequest):
    try:
        result=orchestrator.revise(req.session_id,req.instruction)
        s=store.get_session(req.session_id); profile=json.loads(s['profile_json'])
        path=docx_service.build(req.session_id,profile.get('company_name'),result['sections'],result['qa_issues'])
        store.update(req.session_id,latest_docx=path)
        return {**result,'docx_path':path}
    except Exception as e: raise HTTPException(400,str(e))

@app.post('/ask')
def ask(req:AskRequest):
    if not store.get_session(req.session_id): raise HTTPException(404,'Session not found.')
    answer=answer_question(req.session_id,req.question)
    store.add_message(req.session_id,'user',req.question); store.add_message(req.session_id,'assistant',answer)
    return {'answer':answer}

@app.get('/sessions/{session_id}')
def get_session(session_id:str):
    s=store.get_session(session_id)
    if not s: raise HTTPException(404,'Session not found.')
    s['profile']=json.loads(s.pop('profile_json') or '{}'); s['sections']=json.loads(s.pop('sections_json') or '{}'); s['history']=store.history(session_id)
    return s
