"""Local execution requires explicit authorization against a fixed store snapshot."""
from datetime import datetime,timedelta
from typing import Literal
import sqlalchemy as sa
from fastapi import HTTPException,Request
from pydantic import BaseModel,Field,ConfigDict
from . import reviews as r,tracking

cases=sa.Table('cases24',r.meta,autoload_with=r.engine)
c=cases.c

class Change(BaseModel):
    model_config=ConfigDict(extra='forbid')
    version:int=Field(ge=1,strict=True)
    op:Literal['授权','提交','验收','退回','取消']
    owner:str=Field(default='',max_length=32)
    note:str=Field(default='',max_length=300)
    goal:int=Field(default=0,ge=0,le=1000000000,strict=True)

def propose(db,key):
    row=db.execute(tracking.reports().where(r.jobs.c.id==key)).first()
    if not row or not row.plan['shop']:return
    report=row.payload
    decision=report.get('decision',{})
    if not decision.get('eligible') or decision['risk']=='常规':return
    shop=row.plan['shop']
    db.execute(cases.insert().values(id=key,shop=shop,store=r.store_key(report['source'],shop),
        risk=decision['risk'],state='待授权',version=1,changed=r.stamp(),
        details=dict(batch=report['source'][-6:],check=decision['check'],start=report['first'],end=report['last'],events=[])))

def operators(db,store):
    m=r.members.c
    return list(db.scalars(sa.select(m.name).where(m.enabled==1,m.role=='运营',
        m.name.in_(sa.select(r.access.c.name).where(r.access.c.store==store))).order_by(m.name)))

def scope(s):
    if s.role=='管理员':return sa.true()
    granted=c.store.in_(r.grants(s.actor))
    if s.role=='财务':return granted & (c.state!='待授权')
    if s.role=='运营':return granted & (c.owner==s.actor)
    return sa.false()

def checklist(db,row):
    report=db.scalar(sa.select(r.jobs.c.payload).where(r.jobs.c.id==row.id))
    with r.warehouse.conn(r.ops.path) as local:
        rows=local.execute("""select sku,count(*),sum(refund),sum(paid-refund-cost-fee-ship)
            from uploads where batch=? and json_extract(id,'$[0]')=? and day between ? and ?
            group by sku order by 4 asc,3 desc,1""",
            (report['source'],row.shop,report['first'],report['last'])).fetchall()
    if [sum(x[i] for x in rows) for i in (1,2,3)]!=[report['total'][k] for k in ('n','refund','margin')]:
        raise HTTPException(409,'明细与审批快照不一致，已停止生成清单')
    if row.risk=='局部亏损':rows=[x for x in rows if x[1]>=5 and x[3]<0]
    if row.risk=='高退款':rows.sort(key=lambda x:-x[2])
    return [dict(sku=sku,n=n,refund=refund,margin=margin) for sku,n,refund,margin in rows[:10]]

def update(db,row,actor,op,note,state,**values):
    now=r.stamp()
    event=dict(actor=actor,op=op,note=note,at=now)
    details=values.pop('details',row.details)
    details=dict(details,events=details['events']+[event])
    changed=db.execute(cases.update().where(c.id==row.id,c.version==row.version)
        .values(state=state,version=row.version+1,changed=now,details=details,**values)).rowcount
    if not changed:raise HTTPException(409,'任务已更新，请刷新')

def manual(db,key,actor):
    row=db.execute(sa.select(cases).where(c.id==key).with_for_update()).first()
    if not row:return
    if row.state!='待授权':raise HTTPException(409,'该报告已进入协作流程')
    update(db,row,actor,'手工登记','','已跟踪')

def install(api):
    @api.get('/api/company/cases')
    def tasks(request:Request):
        s=request.state
        with r.engine.connect() as db:
            rows=[]
            loads=dict(db.execute(sa.select(c.owner,sa.func.count()).where(c.state=='处理中')
                .group_by(c.owner)).all()) if s.role=='管理员' else {}
            for row in db.execute(sa.select(cases).where(scope(s)).order_by(
                    c.state.in_(['已跟踪','已取消']),c.changed.desc(),c.id).limit(100)):
                item=dict(row._mapping)
                item['late']=bool(row.state=='处理中' and row.due<r.stamp())
                if s.role=='管理员':
                    item['people']=sorted(operators(db,row.store),key=lambda name:(loads.get(name,0),name))
                    item['loads']={name:loads.get(name,0) for name in item['people']}
                rows.append(item)
        return dict(items=rows)

    @api.get('/api/company/cases/{key}/memory')
    def memory(request:Request,key:str):
        r.admin(request)
        with r.engine.connect() as db:
            shop=db.scalar(sa.select(c.shop).where(c.id==key))
            if not shop:raise HTTPException(404,'任务不存在')
            prior=[x for x in tracking.history(db,shop,20) if x['id']!=key and x['shop']==shop and x['result']]
            return dict(records=prior[:3])

    @api.post('/api/company/cases/{key}')
    def change(request:Request,key:str,b:Change):
        s=request.state
        note=b.note.strip()
        with r.engine.begin() as db:
            row=db.execute(sa.select(cases).where(c.id==key,scope(s)).with_for_update()).first()
            if not row:raise HTTPException(404,'任务不存在或已撤权')
            if row.version!=b.version or row.state in ('已跟踪','已取消'):raise HTTPException(409,'状态已变更')
            info=row.details
            values={}
            if b.op=='授权' and row.state in ('待授权','处理中'):
                r.admin(request)
                if b.owner not in operators(db,row.store):raise HTTPException(403,'须选择已授权该批次的运营成员')
                due=datetime.fromisoformat(r.stamp())+timedelta(hours=24 if row.risk=='亏损' else 48)
                values.update(owner=b.owner,due=due.isoformat(' '))
                info=dict(info,lines=checklist(db,row),goal=b.goal)
                note=f'{b.owner} · 目标增量 {b.goal/100:.2f} 元'
                state='处理中'
            elif b.op=='提交' and row.state=='处理中' and s.role=='运营' and row.owner==s.actor:
                state='待验收'
                info=dict(info,measure=note,submitted=r.stamp())
            elif b.op in ('验收','退回') and row.state=='待验收' and s.role in ('财务','管理员') and s.actor!=row.owner:
                state='已跟踪' if b.op=='验收' else '处理中'
            elif b.op=='取消' and s.role=='管理员':
                state='已取消'
            else:raise HTTPException(403,'当前角色或阶段不能执行此操作')
            if len(note)<2:raise HTTPException(400,'请填写至少两个字的处理记录或意见')
            update(db,row,s.actor,b.op,note,state,details=info,**values)
            if state=='已跟踪':
                db.execute(r.actions.insert().values(id=key,created=info['submitted'],actor=row.owner,
                    measure=info['measure'],goal=info['goal']))
        request.state.event='协作任务'+b.op+' · '+key
        return dict(state=state)
