"""Action register for administrators. Later approved snapshots are compared on read."""
from datetime import date,timedelta
from fastapi import HTTPException,Request
from pydantic import BaseModel,Field
import sqlalchemy as sa
from . import reviews as r

class Action(BaseModel):
    measure:str=Field(min_length=2,max_length=300)
    goal:int=Field(ge=0,le=1000000000,strict=True)

def compare(base,after,created,goal):
    if not all(x.get('decision',{}).get('eligible') for x in (base,after)):return None
    if base['days']!=after['days'] or after['first']<=base['last']:return None
    if after['first']!=str(date.fromisoformat(created[:10])+timedelta(days=1)):return None
    delta=after['total']['margin']-base['total']['margin']
    return dict(delta=delta,met=delta>=goal,first=after['first'],last=after['last'],
        orders=after['total']['n']-base['total']['n'])

j,w,a=r.jobs,r.work,r.actions
def reports():
    return sa.select(j.c.id,j.c.payload,w.c.plan).join(w,w.c.id==j.c.id).where(j.c.status=='通过')

def history(db,shop=None,limit=50):
    filters=[] if shop is None else [w.c.plan['shop'].as_string()==shop]
    records=[]
    for item in db.execute(sa.select(a,w.c.plan,j.c.payload).join(w,w.c.id==a.c.id)
            .join(j,j.c.id==a.c.id).where(*filters).order_by(a.c.created.desc()).limit(limit)).mappings():
        entry=dict(item)
        base=entry.pop('payload')
        shop=entry.pop('plan')['shop']
        start=date.fromisoformat(entry['created'][:10])+timedelta(days=1)
        entry.update(shop=shop,first=str(start),last=str(start+timedelta(days=base['days']-1)),result=None)
        records.append(entry)
        for candidate in db.execute(reports().where(j.c.created>=entry['created'],
                w.c.plan['shop'].as_string()==shop,j.c.payload['first'].as_string()==entry['first'],
                j.c.payload['last'].as_string()==entry['last']).order_by(j.c.changed,j.c.id)):
            if candidate.plan['shop']!=shop:continue
            match=compare(base,candidate.payload,entry['created'],entry['goal'])
            if match:
                entry['result']=dict(match,id=candidate.id)
                break
    return records

def install(api):
    @api.post('/api/company/track/{key}')
    def record(request:Request,key:str,action:Action):
        r.admin(request)
        if len(action.measure.strip())<2:raise HTTPException(400,'请填写实际执行的措施')
        with r.engine.begin() as db:
            row=db.execute(reports().where(j.c.id==key).with_for_update()).first()
            if not row or not row.plan['shop'] or not row.payload.get('decision',{}).get('eligible'):
                raise HTTPException(409,'需要已通过且日期完整的单店报告')
            if db.scalar(sa.select(a.c.id).where(a.c.id==key)):raise HTTPException(409,'已登记')
            from .agent import manual
            manual(db,key,request.state.actor)
            db.execute(a.insert().values(id=key,created=r.stamp(),actor=request.state.actor,
                measure=action.measure.strip(),goal=action.goal))
        request.state.event='登记经营措施 · '+key
        return {'ok':True}

    @api.get('/api/company/track')
    def dashboard(request:Request):
        r.admin(request)
        with r.engine.connect() as db:
            files=[dict(row) for row in db.execute(sa.select(r.receipts,j.c.status)
                .outerjoin(j,j.c.id==r.receipts.c.job).order_by(r.receipts.c.created.desc()).limit(20)).mappings()]
            records=history(db)
        return dict(files=files,records=records)
