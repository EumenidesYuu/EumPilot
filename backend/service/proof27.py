"""Admin-only preview, import and financial evidence receipts."""
import hashlib,json,os
from fastapi import Request,HTTPException
from pydantic import BaseModel,Field
import sqlalchemy as sa
from . import reviews as r,tracking,feeds,source27 as source,reason27

proof=sa.Table('evidence27',r.meta,autoload_with=r.engine)

class Pull(BaseModel):
    shop:str=Field(min_length=1,max_length=48)
    last:str=Field(pattern=r'^\d{4}-\d\d-\d\d$')
    confirm:str=Field(default='',max_length=64)

def connected():
    return source.PROFILE.is_file() and not os.getenv('OP21_TEST_DB')

def read(fn,*args):
    if not connected():raise HTTPException(409,'未配置本机只读来源')
    try:return fn(*args)
    except ValueError as exc:raise HTTPException(422,str(exc)) from None
    except Exception:raise HTTPException(503,'无法读取视图，请检查 MySQL 服务和当前 Windows 用户的读取权限') from None

def latest(db,baseline,report):
    row=db.execute(sa.select(proof.c.receipt,proof.c.created).where(proof.c.baseline==baseline,
        proof.c.report==report).order_by(proof.c.seq.desc()).limit(1)).first()
    if row:return dict(row.receipt,at=row.created)

class Ledger(BaseModel):
    csv:str|None=Field(default=None,min_length=1,max_length=100000)

def install(api):
    @api.get('/api/company/source27')
    def status(request:Request):
        r.admin(request)
        return dict(connected=connected(),model=reason27.available(),shops=read(source.sources) if connected() else [])

    @api.post('/api/company/source27/demo')
    def demo(request:Request):
        r.admin(request)
        return read(source.demo)

    @api.post('/api/company/source27')
    def pull(request:Request,b:Pull):
        r.admin(request)
        raw,preview=read(source.extract,b.shop,b.last)
        if not b.confirm:return preview
        if b.confirm!=preview['digest']:raise HTTPException(409,'来源数据已变化，请重新预览')
        receipt=feeds.consume(b.shop,'MySQL-v_orders.csv',raw)
        if not receipt.get('job'):raise HTTPException(422,'校验未通过，请检查接收记录')
        request.state.event='只读订单导入 · '+receipt['job']
        return dict(id=receipt['job'])

    @api.post('/api/company/proof27/{baseline}/{report}')
    def verify(request:Request,baseline:str,report:str,body:Ledger|None=None):
        r.admin(request)
        with r.engine.connect() as db:
            action=db.execute(sa.select(r.actions).where(r.actions.c.id==baseline)).first()
            entries={x.id:x for x in db.execute(tracking.reports().where(r.jobs.c.id.in_([baseline,report])))}
        first,last=entries.get(baseline),entries.get(report)
        if not action or not first or not last or not first.plan['shop'] or first.plan['shop']!=last.plan['shop']:
            raise HTTPException(409,'需要同店、已审批的基准与观察报告')
        if not tracking.compare(first.payload,last.payload,action.created,action.goal):
            raise HTTPException(409,'观察期或完整性不符合要求')
        from .ledger32 import parse
        if body and body.csv:
            try:rows=parse(body.csv,first.plan['shop'],first.payload,last.payload)
            except ValueError as exc:raise HTTPException(422,str(exc)) from None
        else:rows=read(source.statements,first.plan['shop'],first.payload,last.payload)
        try:receipt=source.reconcile(first.payload,last.payload,rows,action.goal)
        except ValueError as exc:raise HTTPException(422,str(exc)) from None
        receipt['source']='管理员上传 CSV' if body and body.csv else 'MySQL'
        receipt['digest']=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
        with r.engine.begin() as db:
            db.execute(proof.insert().values(baseline=baseline,report=report,receipt=receipt,
                actor=request.state.actor,created=r.stamp()))
        request.state.event='财务对账 · '+report
        return receipt
