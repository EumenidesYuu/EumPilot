"""Child process owned by the single workspace server."""
import os,sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'engine'))
from service import reviews as r
r.ops.path=Path(os.environ['OFFICE_DATA'])/'operations.db'
stop=threading.Event()

def watch():
    try:sys.stdin.buffer.read()
    finally:stop.set()

def heartbeat():
    while not stop.is_set():
        try:
            with r.engine.begin() as db:db.execute(r.pulse.update().values(beat=int(time.time())))
        except Exception:pass
        stop.wait(4)

threading.Thread(target=watch,daemon=True).start()
# Prevent a new worker reclaiming a still-live parent's in-flight job.
guard=(r.ops.path.parent/'.worker.lock').open('a+b')
guard.seek(0)
if os.name=='nt':
    import msvcrt
    msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
else:
    import fcntl
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
r.recover()
threading.Thread(target=heartbeat,daemon=True).start()
from service import feeds,sync30
import logging
due=0
while not stop.is_set():
    if time.monotonic()>=due:
        try:sync30.tick()
        except Exception:logging.warning('sync30 unavailable')
        try:feeds.scan()
        except OSError:pass
        due=time.monotonic()+30
    if not r.run_one():stop.wait(.6)
