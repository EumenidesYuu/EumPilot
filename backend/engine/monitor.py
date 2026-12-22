"""Local platform checks. Each scan freezes a single source and threshold pair."""
from datetime import date,timedelta
import json,uuid
from fastapi import HTTPException
from pydantic import BaseModel,ConfigDict,Field,StrictInt
from typing import Literal
import warehouse,ops


class Scan(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source:str=Field(min_length=1,max_length=80)


class Update(BaseModel):
    model_config=ConfigDict(extra='forbid')
    index:StrictInt=Field(ge=0)
    status:Literal['待核查','跟进中','已处理']


def inspect(db,key,day,rule,today):
    start=str(day-timedelta(days=7))
    table,where,args=warehouse.table('orders',key)
    rows=db.execute(f"""select platform,day,sum(paid),sum(refund),sum(paid-refund-cost-fee-ship)
       from {table} where {where} and day between ? and ? group by platform,day order by platform,day""",
       args+[start,str(day)])
    groups={}
    for name,d,p,r,x in rows:
        groups.setdefault(name,{})[d]=(p,r,x)
    issues=[]
    skipped=absent=0
    for name,days in groups.items():
        if str(day) not in days:
            absent+=1
            continue
        paid,refund,profit=days.pop(str(day))
        prior=sum(p-r for p,r,_ in days.values())
        tags=[]
        if profit<0:tags.append('贡献利润为负')
        if paid>0 and 100*refund>=paid*rule.refund:tags.append('退款占比偏高')
        if day==today or len(days)!=7 or prior<=0:
            skipped+=1
        elif (prior-7*(paid-refund))*100>=prior*rule.decline:
            tags.append(f'净销售额下降 {(prior-7*(paid-refund))*100/prior:.2f}%')
        if tags:
            issues.append(dict(platform=name,profit=profit,paid=paid,refund=refund,tags=tags,status='待核查'))
    if len(groups)==absent:raise ValueError('最新付款日未找到订单，请检查批次。')
    issues.sort(key=lambda x:(x['profit']>=0,-len(x['tags']),x['profit']))
    return dict(items=issues,platforms=len(groups)-absent,skipped=skipped,absent=absent)


def install(api,connect,config,resolve,now):
    with connect() as db:
        db.execute("""create table if not exists platform_scans(id text primary key,signature text unique,
            payload text,pending integer)""")

    def run(clock,manual=None):
        with connect() as db:
            rule=config(db)
            if not manual and not rule.monitor:return
        ops.ensure_data()
        with connect() as db:
            db.execute('begin immediate')
            rule=config(db)
            if not manual and not rule.monitor:return
            key,title,last=resolve(db,manual or rule.source)
            day=date.fromisoformat(last)
            if day>clock.date():raise ValueError('最新付款日晚于今天，请核对批次。')
            signature=json.dumps([key,last,rule.refund,rule.decline,day==clock.date()])
            existing=db.execute('select payload from platform_scans where signature=?',(signature,)).fetchone()
            if existing:return dict(json.loads(existing[0]),reused=True) if manual else None
            result=inspect(db,key,day,rule,clock.date())
            result.update(id=uuid.uuid4().hex,source=key,title=title,day=last,at=clock.isoformat(' ',timespec='seconds'),
                          refund=rule.refund,decline=rule.decline,partial=day==clock.date(),auto=not manual)
            db.execute('insert into platform_scans values(?,?,?,?)',(result['id'],signature,json.dumps(result),len(result['items'])))
            return result
    api.state.scan14=run

    def status(db):
        row=db.execute('select id,pending from platform_scans order by rowid desc limit 1').fetchone()
        total=db.execute('select coalesce(sum(pending),0) from (select pending from platform_scans order by rowid desc limit 60)').fetchone()[0]
        return dict(last=row[0] if row else '',pending=row[1] if row else 0,total=total)

    @api.post('/api/monitor')
    def scan(req:Scan):
        try:return run(now(),req.source)
        except ValueError as e:raise HTTPException(400,str(e))

    @api.get('/api/monitor')
    def history():
        with connect() as db:
            records=[]
            for raw,n in db.execute('select payload,pending from platform_scans order by rowid desc limit 60'):
                r=json.loads(raw)
                records.append(dict(id=r['id'],title=r['title'],day=r['day'],at=r['at'],pending=n))
            return records

    def read(db,key):
        row=db.execute('select payload from platform_scans where id=?',(key,)).fetchone()
        if not row:raise HTTPException(404,'没有这份巡检记录。')
        return json.loads(row[0])

    @api.get('/api/monitor/{key}')
    def detail(key:str):
        with connect() as db:return read(db,key)

    @api.post('/api/monitor/{key}')
    def change(key:str,req:Update):
        with connect() as db:
            db.execute('begin immediate')
            r=read(db,key)
            if req.index>=len(r['items']):raise HTTPException(404,'找不到该预警。')
            item=r['items'][req.index]
            item.update(status=req.status,updated=now().isoformat(' ',timespec='seconds'))
            pending=sum(x['status']!='已处理' for x in r['items'])
            db.execute('update platform_scans set payload=?,pending=? where id=?',(json.dumps(r),pending,key))
            return r
    return status
