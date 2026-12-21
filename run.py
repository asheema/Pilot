import threading, uvicorn
from app.slack_bot import start

if __name__=='__main__':
    t=threading.Thread(target=start,daemon=True); t.start()
    uvicorn.run('app.main:app',host='0.0.0.0',port=8000,reload=False)
