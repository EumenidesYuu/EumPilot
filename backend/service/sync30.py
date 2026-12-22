"""Single worker owns ingestion. API only schedules a shop or pauses it."""
import time,csv,io,hashlib,json
from fastapi import Request,HTTPException
from pydantic import BaseModel,Field,StrictBool
import sqlalchemy as sa
from . import reviews as r,proof27 as proof,feeds
from . import source27 as source

sync=sa.Table('sync30',r.meta,autoload_with=r.engine)

class Schedule(BaseModel):
    shop:str=Field(min_length=1,max_length=48)
    enabled:StrictBool

def delta(raw,previous,first):
    rows=csv.reader(io.StringIO(raw.decode()))
    next(rows)
    current={}
    added=changed=0
    for row in rows:
        key=json.dumps([row[2],row[0]],ensure_ascii=False)
        if key in current or any(not x.strip() for x in row):raise ValueError('缺字段或订单行重复')
        signature=[row[1],hashlib.sha256(json.dumps(row).encode()).hexdigest()]
        current[key]=signature
        if key not in previous:added+=1
        elif previous[key]!=signature:changed+=1
    if any(previous[k][0]>=first for k in previous.keys()-current.keys()):
        raise ValueError('窗口内订单消失，暂停导入，请核对源表')
    return current,added,changed

def tick():
    now=int(time.time())
    with r.engine.begin() as db:
        row=db.execute(sa.select(sync).where(sync.c.enabled==True,sync.c.due<=now).order_by(sync.c.due).limit(1)).first()
        if not row:return
        db.execute(sync.update().where(sync.c.shop==row.shop).values(due=now+900))
    values={}
    try:
        if not proof.connected():raise ValueError('只读来源不可用')
        shop=next((s for s in source.sources() if s['shop']==row.shop),None)
        if not shop:raise ValueError('未找到店铺订单')
        raw,meta=source.extract(row.shop,shop['last'])
        index,a,c=delta(raw,row.fingerprints or {},meta['first'])
        if index!=row.fingerprints:
            receipt=feeds.consume(row.shop,'mysql30.csv',raw)
            if not receipt.get('job'):raise ValueError('字段或金额校验失败，请预览原始批次')
        values.update(fingerprints=index,receipt=dict(at=r.stamp(),message=f"截至 {shop['last']} · {len(index)} 行 · 新增 {a} · 修订 {c}"))
    except Exception as exc:
        values.update(receipt=dict(at=r.stamp(),message=str(exc)[:120] if type(exc)==ValueError else '同步失败，请检查只读连接与字段'))
    with r.engine.begin() as db:db.execute(sync.update().where(sync.c.shop==row.shop).values(**values))

def install(app):
    @app.get('/api/company/sync30')
    def status(request:Request):
        r.admin(request)
        with r.engine.connect() as db:
            return [dict(x) for x in db.execute(sa.select(sync.c.shop,sync.c.enabled,sync.c.receipt)).mappings()]

    @app.post('/api/company/sync30')
    def schedule(request:Request,body:Schedule):
        r.admin(request)
        if body.enabled and body.shop not in {x['shop'] for x in proof.read(source.sources)}:
            raise HTTPException(422,'没有可用订单')
        with r.engine.begin() as db:
            cond=sync.c.shop==body.shop
            if db.scalar(sa.select(sync.c.shop).where(cond)):
                db.execute(sync.update().where(cond).values(enabled=body.enabled,due=0))
            elif body.enabled:db.execute(sync.insert().values(shop=body.shop,enabled=True,due=0))
        request.state.event=('启用' if body.enabled else '暂停')+'订单同步'
        return dict(ok=True)
