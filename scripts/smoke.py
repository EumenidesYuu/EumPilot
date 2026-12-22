"""Verify loopback startup and SQLite connectivity without creating real accounts."""
from pathlib import Path
import os,sys,webbrowser,runpy,uvicorn,json
from urllib.request import urlopen
from urllib.parse import urlsplit
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'backend'))
from tempfile import TemporaryDirectory
tmp=TemporaryDirectory(ignore_cleanup_errors=True)
for k in list(os.environ):
    if k.startswith(('MODEL_','DASHSCOPE_','FEISHU_','OP21_','OP22_','LANGSMITH_','LANGCHAIN_')):
        del os.environ[k]
os.environ.update(OFFICE_DATA=tmp.name,OP21_PORT='0',OP21_TEST_DB=str(Path(tmp.name)/'workspace.db'),PYTHON_DOTENV_DISABLED='1')
server=None
original=uvicorn.Server.run
def run(self,*args,**kwargs):
    global server
    server=self
    return original(self,*args,**kwargs)
ok=False
def headless(url):
    global ok
    try:
        base=url.split('#')[0]
        assert urlsplit(base).hostname=='127.0.0.1'
        assert json.load(urlopen(base+'healthz'))['version']=='36.0'
        import time
        for _ in range(40):
            try:
                if json.load(urlopen(base+'readyz'))['ok']:break
            except OSError:time.sleep(.25)
        else:raise AssertionError('worker unavailable')
        status=json.load(urlopen(base+'api/workspace/session'))
        if not status['active']:assert '#setup=' in url
        assert b'console.js' in urlopen(base).read()
        assert len(urlopen(base+'console.js').read())>10000
        assert len(urlopen(base+'console.css').read())>1000
        assert b'studio20' in urlopen(base+'workbench').read()
        ok=True
    finally:
        server.should_exit=True
uvicorn.Server.run=run
webbrowser.open=headless
runpy.run_path(str(root/'backend/server.py'),run_name='__main__')
import gc
from service.storage import engine
engine.dispose()
gc.collect()
assert ok
print('PASS startup / SQLite / login page / workbench')

