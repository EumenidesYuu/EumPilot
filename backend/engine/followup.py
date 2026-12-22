"""Compare a frozen payment day with a complete later period, using integer cents."""
from datetime import date, timedelta
from fractions import Fraction
import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt

import briefing
import warehouse


class Review(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source: str = Field(min_length=1,max_length=80)
    period: Literal['next','week','weekday']
    target: StrictInt = Field(ge=0,le=100)


def compare(db, base, req):
    if base['partial']:
        raise ValueError('原调查只覆盖部分时段，请用已结束的付款日重新调查。')
    if req.source=='latest' or (req.source=='demo')!=(base['source']=='demo'):
        raise ValueError('请指定同类固定批次，模拟店群与导入订单不能混用。')
    _,title,_=briefing.resolve(db,req.source)
    start=date.fromisoformat(base['day'])
    offsets={'next':[1],'week':range(1,8),'weekday':[7]}[req.period]
    days=[str(start+timedelta(days=i)) for i in offsets]
    if days[-1]>=str(briefing.now().date()):
        raise ValueError('请等到 '+days[-1]+' 结束后再复查。')
    table,where,args=warehouse.table('orders',req.source)
    if base['platform']:
        where+=' and platform=?'
        args.append(base['platform'])
    rows=db.execute(f"""select day,count(*),sum(paid),sum(refund),sum(cost),sum(fee),sum(ship)
        from {table} where {where} and day between ? and ? group by day order by day""",
        args+[days[0],days[-1]]).fetchall()
    missing=[d for d in days if d not in {row[0] for row in rows}]
    if missing:
        raise ValueError('当前范围缺少订单记录：'+'、'.join(missing)+'。请补齐数据或选择其他批次，未按零计算。')
    n,paid,refund,cost,fee,ship=map(sum,zip(*(row[1:] for row in rows)))
    profit=paid-refund-cost-fee-ship
    count=len(days)
    # Split delta at the original profit per order line. Round once per displayed component.
    volume=round(Fraction((n-base['orders']*count)*base['profit'],base['orders']*count))
    delta=round(Fraction(profit,count))-base['profit']
    old=base['values'][4]
    met=(100*ship*base['orders'] <= (100-req.target)*old*n) if old else None
    return dict(**req.model_dump(),title=title,at=briefing.now().isoformat(' ',timespec='seconds'),
                orders=n,paid=paid,refund=refund,ship=ship,profit=profit,met=met,
                delta=delta,volume=volume,unit=delta-volume,
                daily=[dict(day=d,orders=k,profit=p-r-c-f-s) for d,k,p,r,c,f,s in rows])


def install(api,connect):
    with connect() as db:
        db.execute('create table if not exists probe_reviews(probe text primary key,payload text)')

    @api.post('/api/probe/{key}/review')
    def run(key:str,req:Review):
        with connect() as db:
            db.execute('begin immediate')
            row=db.execute('select payload from probes where id=?',(key,)).fetchone()
            if not row:
                raise HTTPException(404,'原调查已过期，请重新调查。')
            try:
                result=compare(db,json.loads(row[0]),req)
            except ValueError as exc:
                raise HTTPException(400,str(exc)) from exc
            db.execute('insert or replace into probe_reviews values(?,?)',(key,json.dumps(result)))
            return result

    @api.get('/api/probe/{key}/review')
    def saved(key:str):
        with connect() as db:
            row=db.execute('select payload from probe_reviews where probe=?',(key,)).fetchone()
            return json.loads(row[0]) if row else {}
