"""Slack SDK bot (Socket Mode). Invite the bot to a channel and grant files/chat scopes."""
import os, threading, tempfile, requests
from pathlib import Path
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from app.config import settings
from app.db import store
from app.orchestrator import orchestrator
from app.services.docx import docx_service
from app.services.qa_assistant import answer_question

bot=App(token=settings.slack_bot_token,signing_secret=settings.slack_signing_secret or 'socket-mode')

def say(client,channel,text,blocks=None):
    client.chat_postMessage(channel=channel,text=text,blocks=blocks)

def send_doc(client,channel,path,session_id,qa_issues=None):
    client.files_upload_v2(channel=channel,file=path,title='Client proposal',filename=Path(path).name,initial_comment='Proposal draft generated. Please review the internal QA notes and approve or request a targeted change.')
    blocks=[{'type':'section','text':{'type':'mrkdwn','text':f'*Draft ready* · Session `{session_id[:8]}`\nReview the DOCX. Approve it or reply with a specific section change.'}},
      {'type':'actions','elements':[{'type':'button','text':{'type':'plain_text','text':'Approve draft'},'style':'primary','action_id':'proposal_approve','value':session_id},{'type':'button','text':{'type':'plain_text','text':'Request a change'},'action_id':'proposal_revise_help','value':session_id}]}]
    if qa_issues:
        blocks.insert(0,{'type':'section','text':{'type':'mrkdwn','text':'*QA review flags*\n'+'\n'.join('• '+x for x in qa_issues[:8])}})
    say(client,channel,'Proposal draft is ready for review.',blocks)

@bot.event('file_shared')
def handle_file_shared(event,client,logger):
    file_id=event.get('file_id'); channel=event.get('channel_id')
    if not file_id:return
    info=client.files_info(file=file_id).get('file',{})
    name=info.get('name','')
    if not name.lower().endswith(('.txt','.md')):
        if channel:say(client,channel,'Please upload the discovery transcript as a UTF-8 `.txt` or `.md` file.')
        return
    try:
        content=requests.get(info['url_private_download'],headers={'Authorization':f"Bearer {settings.slack_bot_token}"},timeout=30)
        content.raise_for_status(); transcript=content.content.decode('utf-8-sig')
        user=event.get('user') or info.get('user') or 'unknown'
        session=store.find_active(user,channel) if channel else None
        sid=session['id'] if session else store.create_session(user,channel or 'unknown')
        result=orchestrator.process(sid,transcript)
        path=docx_service.build(sid,result['profile'].company_name,result['sections'],result['qa_issues'])
        store.update(sid,latest_docx=path); store.add_document(sid,name,'transcript')
        send_doc(client,channel,path,sid,result['qa_issues'])
        if result['profile'].missing_fields:
            say(client,channel,'*Information to confirm:* '+', '.join(result['profile'].missing_fields)+'. I have left these unspecified rather than guessing.')
    except Exception as exc:
        logger.exception('Transcript processing failed')
        if channel:say(client,channel,f'I could not process that transcript: `{str(exc)[:250]}`')

@bot.event('message')
def handle_message(event,client,logger):
    if event.get('subtype') or event.get('bot_id') or not event.get('user'):return
    text=event.get('text','').strip(); channel=event.get('channel'); user=event.get('user')
    if not text:return
    session=store.find_active(user,channel)
    if not session:
        say(client,channel,'Upload a `.txt` or `.md` discovery transcript to begin. I will create a persistent proposal session for you.')
        return
    sid=session['id']; store.add_message(sid,'user',text)
    revise_words=['revise','change','update','make the','expand','shorten','rewrite','more detailed','less detailed']
    if any(w in text.lower() for w in revise_words):
        try:
            result=orchestrator.revise(sid,text)
            profile=__import__('json').loads(store.get_session(sid)['profile_json'])
            path=docx_service.build(sid,profile.get('company_name'),result['sections'],result['qa_issues'])
            store.update(sid,latest_docx=path)
            send_doc(client,channel,path,sid,result['qa_issues'])
            say(client,channel,f"Updated only the *{result['changed_section']}* section. Other proposal sections were preserved.")
        except Exception as exc:say(client,channel,f'I could not apply that change: {str(exc)[:250]}')
    else:
        answer=answer_question(sid,text); store.add_message(sid,'assistant',answer); say(client,channel,answer)

@bot.action('proposal_approve')
def approve(ack,body,client):
    ack(); sid=body['actions'][0]['value']; user=body['user']['id']
    store.add_approval(sid,'approved',user); store.update(sid,status='approved')
    client.chat_postMessage(channel=body['channel']['id'],text=f'Approved by <@{user}>. The proposal draft is marked approved in session `{sid[:8]}`.')

@bot.action('proposal_revise_help')
def revise_help(ack,body,client):
    ack(); client.chat_postMessage(channel=body['channel']['id'],text='Tell me the exact section and the change you want, for example: “Make the Proposed Solution section more detailed, with a phased implementation approach.” I will update only that section.')

def start():
    if not settings.slack_bot_token or not settings.slack_app_token:
        print('Slack disabled: set SLACK_BOT_TOKEN and SLACK_APP_TOKEN to enable Socket Mode.')
        return
    SocketModeHandler(bot,settings.slack_app_token).start()

if __name__=='__main__': start()
