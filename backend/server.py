"""Start with python backend/server.py. Keep only one process per workspace."""
import os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend/engine'))
os.environ['OP21_SERVER']='1'
if os.getenv('OP21_CONTAINER') != '1' and not os.getenv('OP21_TEST_DB'):
    os.environ['OFFICE_DATA'] = str(ROOT/'data')
    os.environ.pop('OP22_LAN_IP', None)
    os.environ.pop('OP21_SETUP', None)
    for key in ('MODEL_URL','MODEL_KEY','MODEL_NAME','DASHSCOPE_API_KEY','FEISHU_WEBHOOK','LANGCHAIN_TRACING_V2','LANGSMITH_TRACING'):
        os.environ.pop(key, None)
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    from dotenv import dotenv_values
    for key, value in dotenv_values(ROOT/'.env').items():
        if key in ('MODEL_URL','MODEL_KEY','MODEL_NAME','DASHSCOPE_API_KEY') and value:
            os.environ[key] = value
os.environ.setdefault('OFFICE_DATA',str(ROOT/'data'))
from service.storage import migrate,engine
migrate()
from app import app
from service import reviews
from fastapi.responses import FileResponse
from sqlalchemy import text

import asyncio,subprocess,ipaddress
from contextlib import asynccontextmanager

original_lifespan=app.router.lifespan_context
@asynccontextmanager
async def lifespan(api):
    async with original_lifespan(api):
        async def supervise():
            while True:
                child=subprocess.Popen([sys.executable,'-B',str(ROOT/'backend/worker.py')],stdin=subprocess.PIPE)
                try:
                    while child.poll() is None:await asyncio.sleep(1)
                finally:
                    child.stdin.close()
                    try:await asyncio.to_thread(child.wait,timeout=6)
                    except subprocess.TimeoutExpired:
                        child.terminate()
                        child.wait()
                await asyncio.sleep(3)
        task=asyncio.create_task(supervise())
        try:yield
        finally:
            task.cancel()
            try:await task
            except asyncio.CancelledError:pass
app.router.lifespan_context=lifespan
reviews.install(app)
from service import tracking
tracking.install(app)
from service import agent,ingest
agent.install(app)
ingest.install(app)
from service import dashboard
dashboard.install(app)
from service import proof27
proof27.install(app)
from service import sync30
sync30.install(app)

def binding(container):
    lan=os.getenv('OP22_LAN_IP')
    if not lan:return ('0.0.0.0' if container else '127.0.0.1'),{}
    ip=ipaddress.IPv4Address(lan)
    if container or not any(ip in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
        raise ValueError('Use a private IPv4 address on the native server')
    ssl={'ssl_certfile':os.environ['OP22_CERT'],'ssl_keyfile':os.environ['OP22_KEY']}
    if not all(Path(p).is_file() for p in ssl.values()):raise ValueError('TLS files required')
    with engine.connect() as db:
        if not db.scalar(text("select count(*) from members where enabled=1 and role='管理员'")):
            raise ValueError('Initialize administrator on loopback first')
    return lan,ssl


@app.get('/')
def portal():return FileResponse(ROOT/'frontend/dist/index.html')

@app.get('/console.js')
def bundle():return FileResponse(ROOT/'frontend/dist/console.js',media_type='text/javascript')

@app.get('/console.css')
def styles():return FileResponse(ROOT/'frontend/dist/console.css',media_type='text/css')

@app.get('/readyz')
def ready():
    import time
    from fastapi.responses import JSONResponse
    with engine.connect() as db:
        beat=db.scalar(text('select beat from pulse22 where id=1'))
    ok=0<=time.time()-beat<15
    return JSONResponse({'ok':ok},status_code=200 if ok else 503)

@app.get('/healthz')
def health():
    with engine.connect() as db:
        db.execute(text('select 1 from alembic_version'))
    return {'ok':True,'version':'36.0'}

if __name__=='__main__':
    import uvicorn,socket,webbrowser
    container=os.getenv('OP21_CONTAINER')=='1'
    port=int(os.getenv('OP21_PORT','18721'))
    if container and not os.getenv('OP21_SETUP'):
        raise SystemExit('Set OP21_SETUP before serving')
    sock=socket.socket()
    host,tls=binding(container)
    sock.bind((host,port))
    addr='http://127.0.0.1:'+str(sock.getsockname()[1])+'/'
    if not container and not tls:
        import threading
        from urllib.request import urlopen
        def launch():
            for _ in range(60):
                try:
                    with urlopen(addr+'healthz',timeout=2) as resp:
                        if resp.status==200:break
                except OSError:threading.Event().wait(.25)
            else:return
            with engine.connect() as db:active=db.execute(text('select 1 from members limit 1')).first()
            webbrowser.open(addr if active else addr+'#setup='+app.state.setup15)
        threading.Thread(target=launch,daemon=True).start()
    uvicorn.Server(uvicorn.Config(app,access_log=False,ws='none',http='h11',**tls)).run(sockets=[sock])
