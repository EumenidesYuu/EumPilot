"""Company review workflow. No database transactions are held during analysis."""
from datetime import datetime,timezone,timedelta
from typing import Literal
import uuid,json,time,hashlib
import sqlalchemy as sa
from fastapi import HTTPException,Request
from pydantic import BaseModel,Field,ConfigDict,StrictBool
import studio20,ops,warehouse
from .decision import assess
from .deepseek import ready as ds_ready
from .collaboration import investigate,Disagreement
from .storage import engine

jobs=sa.Table('reviews',sa.MetaData(),autoload_with=engine)
columns=[col for col in jobs.c if col.name!='payload']
columns.append(jobs.c.payload['decision']['risk'].as_string().label('risk'))


class Plan(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source:str=Field(min_length=1,max_length=80)
    days:Literal[7,14,30]=14
    focus:Literal['auto','margin','refund','stock']='auto'
    smart:StrictBool=False
    local:StrictBool=False
    goal:str=Field(default="",max_length=240)
    deepseek:StrictBool|None=None
    budget:int|None=Field(default=None,strict=True,ge=0,le=1000000000)


class Verdict(BaseModel):
    model_config=ConfigDict(extra='forbid')
    decision:Literal['通过','退回']
    note:str=Field(min_length=1,max_length=300)


def stamp():
    return datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None).isoformat(' ',timespec='seconds')


meta=sa.MetaData()
staff,access,work,pulse,members=[sa.Table(t,meta,autoload_with=engine) for t in
    ('staff22','access22','work22','pulse22','members')]

receipts=sa.Table('receipts23',meta,autoload_with=engine)
actions=sa.Table('actions23',meta,autoload_with=engine)

def store_key(batch,shop):
    return hashlib.sha256((batch+'|'+shop).encode()).hexdigest()[:32]

class Assignment(BaseModel):
    name:str=Field(min_length=2,max_length=32)
    department:str=Field(max_length=60)
    stores:list[str]=Field(max_length=500)

def grants(name):
    return sa.select(access.c.store).where(access.c.name==name)

def scope(request):
    s=request.state
    if s.role=='管理员':return sa.true()
    visible=jobs.c.id.in_(sa.select(work.c.id).where(
        (work.c.store=='demo') | work.c.store.in_(grants(s.actor))))
    if s.role=='财务':return visible
    if s.role=='运营':return visible & (jobs.c.owner==s.actor)
    raise HTTPException(403,'无权查看')

def catalog():
    ops.ensure_data()
    result={'demo':('模拟店群','demo',None)}
    with warehouse.conn(ops.path) as db:
        for batch,title in db.execute('select id,name from sources order by rowid desc'):
            result[batch]=(title+' · 整批仅管理员',batch,None)
        for batch,payload in db.execute('select id,payload from import16 order by rowid desc'):
            for shop in json.loads(payload)['shops']:
                key=store_key(batch,shop)
                result[key]=(shop+' · '+batch[-6:],batch,shop)
    return result

def available(request):
    options=catalog()
    if request.state.role=='管理员':return options
    with engine.connect() as db:allowed=set(db.scalars(grants(request.state.actor)))
    return {k:v for k,v in options.items() if k=='demo' or (k in allowed and v[2] is not None)}

def run_one():
    with engine.begin() as db:
        key=db.scalar(sa.select(jobs.c.id).where(jobs.c.status=='排队中').order_by(jobs.c.created,jobs.c.id).limit(1))
        if not key:return False
        if not db.execute(jobs.update().where(jobs.c.id==key,jobs.c.status=='排队中').values(status='分析中')).rowcount:return False
        db.execute(work.update().where(work.c.id==key).values(attempts=work.c.attempts+1,started=stamp()))
        spec=db.scalar(sa.select(work.c.plan).where(work.c.id==key))
    try:
        report=studio20.review(studio20.Review(**spec['args'],deep=True),shop=spec['shop'])
        report['decision']=assess(report,spec['args'].get('smart',False))
        report['joint']=investigate(report,spec['shop'],spec.get('budget'),spec['args'].get('smart',False))
        if spec.get('goal') and spec.get('deepseek'):
            from .planner30 import run
            from .learning31 import learn
            policy=learn(spec['shop'],report['first'],report['days'])
            report['deepseek']=run(report,spec['goal'],policy)
        elif spec.get('deepseek'):
            from .reason27 import run
            report['deepseek']=run(report)
        result=dict(status='待复核',payload=report)
    except Disagreement:
        result=dict(status='失败',note='跨岗位复算未通过，已阻止审批。请核对订单、库存与报价快照。')
    except Exception as exc:
        result=dict(status='失败',note='请核对批次、日期与订单量后重新提交。错误类型 '+type(exc).__name__)
    with engine.begin() as db:
        db.execute(jobs.update().where(jobs.c.id==key,jobs.c.status=='分析中').values(**result))
        db.execute(work.update().where(work.c.id==key).values(finished=stamp()))
    return True

def recover():
    # The supervisor starts exactly one worker after its predecessor exits.
    with engine.begin() as db:
        exhausted=sa.select(work.c.id).where(work.c.attempts>=3)
        db.execute(jobs.update().where(jobs.c.status=='分析中',jobs.c.id.in_(exhausted)).values(status='失败',note='工作进程多次中断，请检查服务器'))
        db.execute(jobs.update().where(jobs.c.status=='分析中').values(status='排队中'))

def admin(request):
    if request.state.role!='管理员':raise HTTPException(403,'仅管理员可访问')

def enqueue(db,plan,option,owner):
    title,batch,shop=option
    if plan.focus=='stock' and batch!='demo' and not batch.startswith('s5_'):raise HTTPException(400,'库存分析需要联动批次')
    store=plan.source if shop is not None or batch=='demo' else 'private'
    if plan.budget is not None and batch!='demo' and not batch.startswith('s5_'):
        raise HTTPException(400,'采购预算仅适用于有库存和报价的联动批次')
    spec=dict(args=dict(plan.model_dump(exclude={'budget','local','deepseek','goal'}),source=batch),goal=plan.goal.strip(),shop=shop,budget=plan.budget,deepseek=plan.deepseek if plan.deepseek is not None else ds_ready())
    key=uuid.uuid4().hex
    labels={'auto':'经营检查','margin':'利润核查','refund':'退款追踪','stock':'库存核查'}
    db.execute(jobs.insert().values(id=key,owner=owner,title=(title+' · '+labels[plan.focus])[:160],
            created=stamp(),status='排队中',payload={}))
    db.execute(work.insert().values(id=key,store=store,plan=spec,attempts=0))
    return key

def single_store(key):
    from .agent import cases
    with engine.connect() as db:
        plan=db.scalar(sa.select(work.c.plan).where(work.c.id==key))
        state=db.scalar(sa.select(cases.c.state).where(cases.c.id==key))
        return state in (None,'待授权') and plan and plan['shop'] and not db.scalar(sa.select(actions.c.id).where(actions.c.id==key))

def install(api):
    @api.get('/api/company/team')
    def team(request:Request):
        admin(request)
        stores=[[k,v[0]] for k,v in catalog().items() if v[2] is not None]
        with engine.connect() as db:
            people=[]
            for name,role,department in db.execute(sa.select(members.c.name,members.c.role,staff.c.department)
                    .outerjoin(staff,staff.c.name==members.c.name).where(members.c.role!='管理员',members.c.enabled==1)):
                people.append(dict(name=name,role=role,department=department or '',stores=list(db.scalars(grants(name)))))
            counts=dict(db.execute(sa.select(jobs.c.status,sa.func.count()).group_by(jobs.c.status)).all())
            beat=db.scalar(sa.select(pulse.c.beat))
        return dict(people=people,stores=stores,counts=counts,online=0<=time.time()-beat<15)

    @api.post('/api/company/team')
    def assign(request:Request,a:Assignment):
        admin(request)
        valid={k for k,v in catalog().items() if v[2] is not None}
        if not set(a.stores)<=valid:raise HTTPException(400,'店铺批次不存在')
        with engine.begin() as db:
            name=db.scalar(sa.select(members.c.name).where(members.c.name==a.name,
                members.c.enabled==1,members.c.role!='管理员').with_for_update())
            if not name or name!=a.name:raise HTTPException(400,'请选择有效成员')
            db.execute(staff.delete().where(staff.c.name==name))
            db.execute(staff.insert().values(name=name,department=a.department.strip()))
            db.execute(access.delete().where(access.c.name==name))
            if a.stores:db.execute(access.insert(),[dict(name=name,store=k) for k in set(a.stores)])
        request.state.event=f'设置部门及店铺权限 · {name} · {len(set(a.stores))} 项'
        return dict(ok=True)

    @api.get('/api/company/reviews')
    def history(request:Request):
        with engine.connect() as db:
            items=[dict(x) for x in db.execute(sa.select(*columns).where(scope(request)).order_by(
                jobs.c.created.desc(),jobs.c.id.desc()).limit(100)).mappings()]
        sources=[[k,v[0]] for k,v in available(request).items()]
        return dict(items=items,sources=sources,deepseek=ds_ready())

    @api.post('/api/company/reviews')
    def submit(request:Request,plan:Plan):
        role=request.state.role
        if role not in ('管理员','运营') or (role!='管理员' and (plan.goal or plan.smart or plan.local or plan.deepseek)):raise HTTPException(403,'无权发起')
        if plan.goal and not plan.deepseek:raise HTTPException(409,'目标调查需明确启用 DeepSeek')
        if plan.local:raise HTTPException(409,'本地模型已停用')
        if plan.deepseek and not ds_ready():raise HTTPException(409,'请先配置 DeepSeek')
        option=available(request).get(plan.source)
        if option is None:raise HTTPException(403,'未授权的订单来源')
        with engine.begin() as db:key=enqueue(db,plan,option,request.state.actor)
        request.state.event='提交经营复核 · '+key
        return dict(id=key)

    @api.get('/api/company/reviews/{key}')
    def detail(request:Request,key:str):
        with engine.connect() as db:
            item=db.execute(sa.select(jobs).where(jobs.c.id==key,scope(request))).mappings().first()
        if not item:raise HTTPException(404,'记录不存在或无权查看')
        return dict(item,trackable=bool(request.state.role=='管理员' and item.status=='通过'
            and item.payload.get('decision',{}).get('eligible') and item.payload['source'].startswith('u16_')
            and single_store(key)))

    @api.post('/api/company/reviews/{key}')
    def decide(request:Request,key:str,v:Verdict):
        if request.state.role not in ('财务','管理员'):raise HTTPException(403,'仅限财务或管理员复核')
        if not v.note.strip():raise HTTPException(400,'请填写意见')
        with engine.begin() as db:
            changed=db.execute(jobs.update().where(jobs.c.id==key,scope(request),jobs.c.owner!=request.state.actor,
                jobs.c.status=='待复核').values(reviewer=request.state.actor,changed=stamp(),
                status=v.decision,note=v.note.strip())).rowcount
            if not changed:raise HTTPException(409,'不能复核本人提交的任务或重复处理，请刷新列表')
            if v.decision=='通过':
                from .agent import propose
                propose(db,key)
        request.state.event='经营复核'+v.decision+' · '+key
        return dict(ok=True)
