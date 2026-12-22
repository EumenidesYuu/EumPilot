"""Optional shop-bound CSV push endpoint for trusted ERP exporters."""
import csv,os,json,hashlib
from fastapi import Request,HTTPException
from starlette.concurrency import run_in_threadpool
import sqlalchemy as sa
import intake,supply
from . import feeds

def source(request):
    try:
        config=json.loads(os.getenv('OP24_SOURCES','{}'))
        if not config or not request.state.active:raise HTTPException(404,'接口未启用')
        auth=request.headers.get('Authorization','')
        if not auth.startswith('Bearer ') or len(auth)<39:raise KeyError()
        digest=hashlib.sha256(auth[7:].encode()).hexdigest()
        settings=config[digest]
        shop=supply.clean(settings['shop'])
        platform=supply.clean(settings['platform'])
        if len(shop)>48:raise KeyError()
        return shop,platform
    except (KeyError,TypeError,ValueError):raise HTTPException(401,'接入配置或令牌无效') from None

def process(shop,platform,raw):
    try:
        _,_,rows=intake.read_file('push.csv',raw,'')
        if not rows or rows[0]!=intake.HEAD:raise ValueError()
        if any(len(row)!=len(intake.HEAD) or str(row[2]).strip()!=platform for row in rows[1:]):
            raise ValueError()
    except (ValueError,csv.Error,UnicodeError):raise HTTPException(422,'请使用标准模板并核对平台列') from None
    try:record=feeds.consume(shop,'API-'+platform+'.csv',raw)
    except sa.exc.IntegrityError:raise HTTPException(409,'同一份文件正在接收，请稍后重试') from None
    if not record.get('job'):raise HTTPException(422,'订单校验失败，管理员可查接收记录')
    return dict(id=record['job'],receipt=record['digest'])

def install(api):
    @api.post('/api/intake24')
    async def receive(request:Request):
        shop,platform=source(request)
        if request.headers.get('content-type','').split(';')[0].strip()!='text/csv':
            raise HTTPException(415,'需要 text/csv')
        raw=bytearray()
        async for chunk in request.stream():
            if len(raw)+len(chunk)>15000000:raise HTTPException(413,'文件超过 15 MB')
            raw.extend(chunk)
        result=await run_in_threadpool(process,shop,platform,bytes(raw))
        request.state.actor='@接入'
        request.state.event='订单接入 · '+result['id']
        return result
