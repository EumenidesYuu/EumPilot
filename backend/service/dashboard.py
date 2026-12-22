"""Read-only management view over approved, non-overlapping store snapshots."""
from datetime import date,timedelta
from fastapi import Request,HTTPException
import sqlalchemy as sa
from . import reviews as r,tracking,agent

j,w,a=r.jobs,r.work,r.actions
fields=('n','net','margin','refund')

def rollup(rows,first,last):
    days=(date.fromisoformat(last)-date.fromisoformat(first)).days+1
    dates=[str(date.fromisoformat(first)+timedelta(days=i)) for i in range(days)]
    series=[dict(day=d,margin=0) for d in dates]
    stores=[]
    seen=set()
    omitted=[]
    duplicates=0
    for row in rows:
        plan,p=row.plan,row.payload
        shop=plan.get('shop')
        if not shop or not p.get('source','').startswith('u16_'):continue
        if (p['first'],p['last'])!=(first,last):continue
        if shop in seen:
            duplicates+=1
            continue
        seen.add(shop)
        points=p['series']
        if p.get('partial') or [x['day'] for x in points]!=dates or not all(x['values'] for x in points):
            omitted.append(dict(shop=shop,id=row.id,reason='日期不完整'))
            continue
        if any(sum(x['values'][f] for x in points)!=p['total'][f] for f in fields):
            omitted.append(dict(shop=shop,id=row.id,reason='逐日汇总不符'))
            continue
        totals={f:p['total'][f] for f in fields}
        risk=p.get('decision',{}).get('risk') or '未评估'
        if totals['margin']<0:risk='亏损'
        daily=[x['values']['margin'] for x in points]
        for i,v in enumerate(daily):series[i]['margin']+=v
        prior=p.get('prior')
        stores.append(dict(shop=shop,id=row.id,changed=row.changed,risk=risk,daily=daily,
            delta=totals['margin']-prior['margin'] if prior else None,**totals))
    stores.sort(key=lambda s:(-s['margin'],s['shop']))
    totals={f:sum(s[f] for s in stores) for f in fields}
    totals['delta']=sum(s['delta'] for s in stores) if stores and all(s['delta'] is not None for s in stores) else None
    return dict(stores=stores,series=series,totals=totals,duplicates=duplicates,omitted=omitted)

def outcomes(db,stores,first):
    from .proof27 import latest
    # One baseline per shop. Reuse the exact report selected for the dashboard.
    registered=str(date.fromisoformat(first)-timedelta(days=1))
    candidates=db.execute(sa.select(a,w.c.plan,j.c.payload).join(w,w.c.id==a.c.id).join(j,j.c.id==a.c.id)
        .where(a.c.created.like(registered+'%'),j.c.status=='通过').order_by(a.c.created.desc(),a.c.id))
    selected={x['shop']:x for x in stores}
    results=[]
    reports={key:payload for key,payload in db.execute(sa.select(j.c.id,j.c.payload).where(
        j.c.id.in_([s['id'] for s in stores])))}
    for entry in candidates:
        shop=entry.plan['shop']
        store=selected.get(shop)
        if not store:continue
        change=tracking.compare(entry.payload,reports[store['id']],entry.created,entry.goal)
        if change:
            results.append(dict(shop=shop,measure=entry.measure,goal=entry.goal,baseline=entry.id,
                id=store['id'],proof=latest(db,entry.id,store['id']),delta=change['delta'],met=change['met']))
            del selected[shop]
    return results

def install(api):
    @api.get('/api/company/dashboard')
    def dashboard(request:Request,period:str=''):
        r.admin(request)
        first=j.c.payload['first'].as_string()
        last=j.c.payload['last'].as_string()
        approved=(sa.select(first.label('start_day'),last.label('end_day')).join(w,w.c.id==j.c.id)
            .where(j.c.status=='通过',w.c.store.not_in(['private','demo'])))
        with r.engine.connect() as db:
            periods=[f'{start}/{end}' for start,end in db.execute(approved.distinct().order_by(
                sa.desc('end_day'),sa.desc('start_day'))) if start and end]
            if period and period not in periods:raise HTTPException(400,'所选账期不存在')
            now=r.stamp()
            pending=db.scalar(sa.select(sa.func.count()).select_from(j).where(j.c.status=='待复核'))
            overdue=db.scalar(sa.select(sa.func.count()).select_from(agent.cases).where(
                agent.c.state=='处理中',agent.c.due<now))
            data=dict(periods=periods,period=period or (periods[0] if periods else ''),
                updated=now,pending=pending,overdue=overdue)
            if not periods:return data
            start,end=data['period'].split('/')
            rows=db.execute(sa.select(j.c.id,j.c.payload,j.c.changed,w.c.plan).join(w,w.c.id==j.c.id)
                .where(j.c.status=='通过',w.c.store.not_in(['private','demo']),first==start,last==end)
                .order_by(j.c.changed.desc(),j.c.created.desc(),j.c.id.desc()))
            data.update(rollup(rows,start,end))
            data['outcomes']=outcomes(db,data['stores'],start)
            data['age']=(date.fromisoformat(now[:10])-date.fromisoformat(end)).days
            return data
