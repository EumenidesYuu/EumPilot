"""Only pick up completed, local, single-shop snapshots. No external writes."""
import csv,hashlib,time,logging
import sqlalchemy as sa
import intake,ops,warehouse
from . import reviews as r

seen={}

def receive(path):
    root=ops.path.parent/'feeds23'
    if root.is_symlink() or path.parent.is_symlink() or path.is_symlink():return
    if path.resolve().parent.parent!=root.parent.resolve()/'feeds23':return
    shop=path.parent.name
    if len(shop)>48 or shop!=shop.strip():return
    stat=path.stat()
    marker=(stat.st_size,stat.st_mtime_ns)
    if seen.get(path)==marker:return
    with path.open('rb') as stream:raw=stream.read(15000001)
    if path.stat().st_mtime_ns!=marker[1]:return
    consume(shop,path.name,raw)
    seen[path]=marker

def consume(shop,filename,raw):
    digest=hashlib.sha256(shop.encode()+b'\x00'+raw).hexdigest()
    with r.engine.connect() as db:
        existing=db.execute(sa.select(r.receipts).where(r.receipts.c.digest==digest)).mappings().first()
        if existing:return dict(existing)
    receipt=dict(digest=digest,shop=shop,filename=filename[:200],created=r.stamp())
    ops.ensure_data()
    try:
        with warehouse.conn(ops.path) as db:
            args=(db,filename,raw,shop,'','',1,'')
            preview=intake.analyse(*args,'',False)
            if preview.get('invalid'):raise ValueError(preview['errors'][0])
            if 'token' not in preview:raise ValueError('表头缺列或映射重复')
            db.execute('begin immediate')
            result=intake.analyse(*args,preview['token'],False)
    except (ValueError,UnicodeError,csv.Error) as exc:
        receipt['message']=('未导入 · '+str(exc))[:200]
    else:
        batch=result['id']
        source=r.store_key(batch,shop)
        receipt['message']=f"已接收 {preview['n']} 行 · {batch[-6:]}"
        with r.engine.begin() as db:
            previous=db.scalar(sa.select(r.receipts.c.job).join(r.work,r.work.c.id==r.receipts.c.job)
                .where(r.work.c.store==source))
            receipt['job']=previous or r.enqueue(db,r.Plan(source=source,days=7),
                (shop+' · '+batch[-6:],batch,shop),'@巡检')
            db.execute(r.receipts.insert().values(**receipt))
        return receipt
    with r.engine.begin() as db:db.execute(r.receipts.insert().values(**receipt))
    return receipt

def scan():
    root=ops.path.parent/'feeds23'
    if not root.is_dir() or root.is_symlink():return
    start=time.monotonic()
    for path in sorted(root.glob('*/*.ready.csv')):
        try:receive(path)
        except Exception as exc:logging.warning('Import postponed: %s',type(exc).__name__)
        if time.monotonic()-start>5:break
