"""Local drill-down and user-confirmed decision memory."""
from collections import defaultdict
from typing import Literal
import json
from fastapi import HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StrictInt
import briefing
import warehouse

LABELS = ['实付','退款','销货成本','平台费','履约费']
CHECKS = ['核对销量、折扣及缺货记录','逐单核对售后原因和退款流水','核对采购单价及商品组合','对照平台扣点和结算单','核对运费账单、重量和配送区域']


def trace(db,r,limit):
    table,where,args=warehouse.table('orders',r['source'])
    if r['platform']:
        where+=' and platform=?'
        args.append(r['platform'])
    rows=db.execute(f"""select day,sku,wh,count(*),sum(paid),sum(refund),sum(cost),sum(fee),sum(ship)
        from {table} where {where} and day between ? and ? group by day,sku,wh order by day,sku,wh""",
        args+[r['start'],r['day']]).fetchall()
    today=[row for row in rows if row[0]==r['day']]
    if sum(row[3] for row in today)!=r['orders'] or [sum(row[i] for row in today) for i in range(4,9)]!=r['values']:
        raise HTTPException(409,'原订单与调查金额不符，请重新调查。')
    factors=r['factors7']
    if factors:
        prior=[row for row in rows if row[0]!=r['day']]
        check=[(v*7-sum(row[i+4] for row in prior))*(1 if not i else -1) for i,v in enumerate(r['values'])]
        if len({row[0] for row in prior})!=7 or check!=factors:
            raise HTTPException(409,'七日基准已变化，请重新调查。')
    paid,refund=r['values'][:2]
    alert=paid>0 and refund*100>paid*limit
    if alert:
        mode,label,action='refund','退款超出关注线',CHECKS[1]
        def score(row):return row[5] if row[0]==r['day'] else 0
    elif factors and min(factors)<0:
        i=factors.index(min(factors))
        mode,label,action='drag',LABELS[i]+'变化拖累利润',CHECKS[i]
        def score(row):return row[4+i]*(7 if row[0]==r['day'] else -1)*(-1 if i==0 else 1)
    else:
        mode,label,action='loss','当日亏损商品','核对成交折扣、退货和成本分摊'
        def score(row):return sum(row[5:])-row[4] if row[0]==r['day'] else 0
    by_sku=defaultdict(int)
    by_pair=defaultdict(int)
    for row in rows:
        by_sku[row[1]]+=score(row)
        by_pair[row[1],row[2]]+=score(row)
    result=dict(mode=mode,label=label,total=sum(by_sku.values()),action=action,limit=limit)
    sku=max(by_sku,key=by_sku.get)
    if by_sku[sku]<=0:
        return dict(result,action='当日没有亏损商品，暂不建议追加核查。',sku=None)
    pair=max((k for k in by_pair if k[0]==sku),key=by_pair.get)
    subset=[row for row in today if row[1:3]==pair]
    return dict(result,sku=sku,amount=by_sku[sku],wh=pair[1],part=by_pair[pair],
                lines=sum(row[3] for row in subset),profit=sum(row[4]-sum(row[5:]) for row in subset))


class Decision(BaseModel):
    model_config=ConfigDict(extra='forbid')
    status: Literal['采纳','暂缓','拒绝']
    note: str=Field(max_length=240)
    limit: StrictInt=Field(ge=0,le=100)


def install(api,connect):
    with connect() as db:
        db.execute("""create table if not exists casebook(source text,platform text,day text,payload text,
                    primary key(source,platform,day))""")

    def scope(db,key):
        row=db.execute('select payload from probes where id=?',(key,)).fetchone()
        if not row:raise HTTPException(404,'请重新打开调查。')
        r=json.loads(row[0])
        return r,(r['source'],r['platform'],r['day'])

    def view(db,r,k,limit=None):
        entries=[json.loads(row[0]) for row in db.execute(
            'select payload from casebook where source=? and platform=? order by rowid desc',k[:2])]
        current=next((x for x in entries if x['day']==k[2]),None)
        pref=current or next((x for x in entries if x['day']<k[2]),None)
        plan=trace(db,r,limit if limit is not None else pref['limit'] if pref else 10)
        previous=[x for x in entries if x['day']<k[2]]
        previous.sort(key=lambda x:(x['plan']['sku']==plan['sku'],x['plan']['label']==plan['label'],x['day']),reverse=True)
        return dict(plan=plan,current=current,previous=previous[:3],inherited=pref and pref['day'])

    @api.get('/api/probe/{key}/cases')
    def get(key:str,limit:int|None=Query(None,ge=0,le=100)):
        with connect() as db:
            db.execute('begin')
            return view(db,*scope(db,key),limit)

    @api.post('/api/probe/{key}/cases')
    def save(key:str,req:Decision):
        with connect() as db:
            db.execute('begin immediate')
            r,k=scope(db,key)
            plan=trace(db,r,req.limit)
            item=dict(**req.model_dump(),day=k[2],plan=plan,at=briefing.now().isoformat(' ',timespec='seconds'))
            db.execute('insert or replace into casebook values(?,?,?,?)',(*k,json.dumps(item)))
            return view(db,r,k)

    @api.post('/api/probe/{key}/forget')
    def forget(key:str):
        with connect() as db:
            db.execute('begin immediate')
            r,k=scope(db,key)
            db.execute('delete from casebook where source=? and platform=? and day=?',k)
            return view(db,r,k)
