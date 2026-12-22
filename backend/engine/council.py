"""Constrained daily investigation. Only the host executes tools or publishes numbers."""
import json,os,uuid
from typing import Literal
from datetime import date,timedelta
from fastapi import HTTPException
from pydantic import BaseModel,ConfigDict,Field
import team,ops,warehouse,briefing

class Goal(BaseModel):
    model_config=ConfigDict(extra="forbid")
    budget:int=Field(20000,ge=0,le=10000000)
    deadline:int=Field(7,ge=1,le=30)
    safety:int=Field(5,ge=0,le=60)
    focus:Literal['auto','profit','stock','refund']='auto'
    smart:bool=False

class Plan(BaseModel):
    model_config=ConfigDict(extra='forbid')
    tools:list[Literal['margin','refund','stock']]=Field(min_length=1,max_length=3)
    dimension:Literal['sku','wh']

class Review(BaseModel):
    model_config=ConfigDict(extra='forbid')
    action:Literal['drill','compare','finish']

NAMES={'margin':'贡献利润拆解','refund':'退款核查','stock':'预警商品补货','compare':'比较交期优先方案','drill':'追查变化来源','finish':'完成复核'}
def model(role,prompt,flags,cls):
    response=ops.call(role,os.environ['MODEL_URL'],headers={'Authorization':'Bearer '+os.environ['MODEL_KEY']},
        json=dict(model=os.environ['MODEL_NAME'],messages=[dict(role='system',content=prompt),dict(role='user',content=json.dumps(flags,ensure_ascii=False))]),timeout=10)
    return cls.model_validate_json(response.json()['choices'][0]['message']['content'])

def check_source(db,r):
    table,where,args=warehouse.table('orders',r['source'])
    old=(date.fromisoformat(r['day'])-timedelta(days=7)).isoformat()
    rows=db.execute(f"""select day,count(*),sum(paid),sum(refund),sum(cost),sum(fee),sum(ship)
       from {table} where {where} and day between ? and ? group by day order by day""",args+[old,r['day']]).fetchall()
    daily={d:[n,p,f,p-f-c-t-s] for d,n,p,f,c,t,s in rows}
    if not rows or daily.get(r['day'])!=[r['orders'],r['paid'],r['refund'],r['profit']] or any(daily.get(d)!=x for d,x in r['trend']):
        raise ValueError('订单与日报快照不一致，请重新生成日报')
    return rows

def attribution(rows):
    v=rows[-1][2:]
    prior=[sum(row[i] for row in rows[:-1]) for i in range(2,7)]
    factors=[(x*7-y)*(1 if k==0 else -1) for k,(x,y) in enumerate(zip(v,prior))]
    return dict(values=v,factors=factors if len(rows)==8 else None,delta=sum(factors) if len(rows)==8 else None)

def details(db,r,dim,refund=False):
    if dim not in ('sku','wh'):raise ValueError('下钻维度无效')
    table,where,args=warehouse.table('orders',r['source'])
    if refund:
        rows=db.execute(f"""select {dim},sum(refund) from {table} where {where} and day=? group by {dim} having sum(refund)>0 order by 2 desc,1""",args+[r['day']]).fetchall()
        if sum(x[1] for x in rows)!=r['refund']:raise ValueError('退款明细与日报不一致')
        return rows[:5]
    start=str(date.fromisoformat(r['day'])-timedelta(days=7))
    rows=db.execute(f"""select {dim},sum((case when day=? then 7 else -1 end)*(paid-refund-cost-fee-ship))
        from {table} where {where} and day between ? and ? group by {dim} order by 2,1""",[r['day']]+args+[start,r['day']]).fetchall()
    return rows

def quote(db,r,g,policy):
    selected=[item[0] for item in r['risk']]
    if not selected:raise ValueError('无预警商品，禁止扩大采购范围')
    req=team.Request(kind='buy',source=r['source'],budget=g.budget,deadline=g.deadline,safety=g.safety,policy=policy).model_dump()
    req['selected_skus']=selected
    fc=team.forecast(db,r['source']);inv=team.inventory(db,r['source'])
    if set(selected)!={s for s,v in fc.items() if inv[s][1]*56<v*r['rule']['cover']}:raise ValueError('库存预警范围变化，请更新日报')
    raw=team.source(db,dict(inputs=req,forecast=fc,inventory=inv),'cost')
    output=team.replan(raw,g.budget*100) if raw['total']>g.budget*100 else raw
    chosen=output['chosen'];held=output['held']
    ids=[x['sku'] for x in chosen+held]
    total=sum(x['qty']*x['unit']+x['fee'] for x in chosen)
    if len(ids)!=len(set(ids)) or set(ids)-set(selected) or total!=output['total'] or total>g.budget*100 or any(x['lead']>g.deadline or x['qty']<max(x['moq'],x['gap']) for x in chosen):raise ValueError('复核未通过，停止展示采购方案')
    return dict(policy=policy,count=len(selected),total=total,initial=raw['total'],chosen=len(chosen),held=len(held),
        lead=max((x['lead'] for x in chosen),default=None),covered=len(selected)-len(ids),
        rows=[[x['sku'],x['name'],x['vendor'],x['qty'],x['lead'],x['total']] for x in chosen]+[[x['sku'],x['name'],x['why'],0,None,0] for x in held])

def investigate(r,g):
    log=[];results={};used=0
    def record(role,why):log.append([role,why])
    with warehouse.conn(ops.path) as db:rows=check_source(db,r)
    record('数据复核',f"已按批次核对 {len(rows)} 天订单与日报金额。"+('前七天记录不完整，不推断变化。' if len(rows)<8 else ''))
    allowed=['margin']
    required={'margin'}
    if r['refund']>0:allowed.append('refund')
    high=r['paid']>0 and 100*r['refund']>=r['paid']*r['rule']['refund']
    if high or (r['refund'] and g.focus=='refund'):required.add('refund')
    if r['risk']:allowed.append('stock');required.add('stock')
    if g.focus=='stock' and not r['risk']:record('主管','库存无预警或缺少联动库存，跳过采购，不扩大到全部商品。')
    if g.focus=='refund' and not r['refund']:record('主管','该日退款为零，无需展开退款明细。')
    primary={'profit':'margin','stock':'stock','refund':'refund','auto':'margin'}[g.focus]
    order=[x for x in allowed if x in required];dim='sku'
    if g.smart:
        try:
            choice=model('经营主管','只返回 JSON。tools 是从 allowed 选择的有序工具数组，必须包含 required，每项最多一次。dimension 选 sku 或 wh。优先处理 focus。',dict(allowed=allowed,required=sorted(required),focus=g.focus,loss=r['profit']<0,refund_alert=high,complete=len(rows)==8),Plan)
            if not required<=set(choice.tools)<=set(allowed) or len(set(choice.tools))!=len(choice.tools):raise ValueError()
            order=choice.tools;dim=choice.dimension;used+=1
            record('模型规划','已核对工具范围和必查项。')
        except Exception:record('本地接管','模型未返回可执行计划，保留全部必查工具。')
    if g.focus!='auto' and primary in order:order.remove(primary);order.insert(0,primary)
    record('主管',' → '.join(NAMES[x] for x in order))
    def execute(tool):
        with warehouse.conn(ops.path) as db:
            if tool=='margin':
                out=attribution(rows)
                if out['values'][0]-sum(out['values'][1:])!=r['profit']:raise ValueError('贡献利润未平')
                record('财务','已核对实付、退款、销货成本、平台费与履约费。')
            elif tool=='refund':
                out=details(db,r,dim,True)
                record('售后','已核对退款总额，按退款金额展示前五项。')
            elif tool=='drill':
                data=details(db,r,dim)
                if sum(x[1] for x in data)!=results['margin']['delta']:raise ValueError('变化贡献与总差额不一致')
                out=data[:5] if results['margin']['delta']<=0 else data[::-1][:5]
                record('运营','全部分组的变化之和已核对，展示与总变化方向一致的主要分组。')
                out=[x for x in out if x[1]*results['margin']['delta']>0]
            else:
                out=quote(db,r,g,'cost' if tool=='stock' else 'speed')
                record('采购',f"{NAMES[tool]}，限定 {out['count']} 个预警 SKU，建议 {out['chosen']} 项，暂缓 {out['held']} 项。")
                if out['initial']>g.budget*100:record('预算复核','初选超预算，已按现货可售天数从短到长重新分配并核对费用。')
        results[tool]=out
    for tool in order:execute(tool)
    possible=[];mandatory=[]
    delta=results['margin']['delta']
    if delta:
        possible.append('drill')
        if delta<0 or g.focus=='profit':mandatory.append('drill')
    if results.get('stock',{}).get('chosen'):
        possible.append('compare')
        if g.focus=='stock' or results['stock']['lead']>1:mandatory.append('compare')
    follow=mandatory.copy()
    if g.smart and possible:
        try:
            choice=model('经营复核','根据已有信号选一项最有价值的额外检查。仅返回 JSON，action 取 allowed 中一项。drill 追查利润变化，compare 比较交期，finish 不追加。',dict(allowed=possible+['finish'],declined=bool(delta and delta<0),deferred=bool(results.get('stock',{}).get('held')),focus=g.focus),Review)
            if choice.action not in possible+['finish']:raise ValueError()
            if choice.action!='finish' and choice.action not in follow:follow.append(choice.action)
            used+=1;record('模型复核',NAMES[choice.action]+'。硬性复核项仍由本地执行。')
        except Exception:record('本地接管','复核建议无效或超时，按已验证的指标决定追加检查。')
    for tool in follow:
        reason='贡献利润低于前七天日均' if tool=='drill' and delta<0 else '还可对比到货速度' if tool=='compare' else '核对利润变化来源'
        record('追加任务',reason+'，'+NAMES[tool]+'。')
        execute(tool)
    record('最终复核','金额和数据范围校验通过。只生成分析与试算，不下单、不发消息。')
    return dict(plan=order,extra=follow,dimension=dim,results=results,log=log,model_calls_used=used,goal=g.model_dump(),at=briefing.now().isoformat(timespec='seconds',sep=' '),source=r['source'],day=r['day'],id=uuid.uuid4().hex)

def install(a):
    api=a.app
    with warehouse.conn(ops.path) as db:db.execute('create table if not exists councils(id text primary key,brief text,at text,payload text)')
    @api.post('/api/council/{i}')
    def run(i:str,g:Goal):
        if g.smart and not a.model:raise HTTPException(400,'尚未连接模型，请取消模型选项或先连接')
        with warehouse.conn(ops.path) as db:row=db.execute('select payload from briefs where id=?',(i,)).fetchone()
        if not row:raise HTTPException(404,'日报不存在')
        try:out=investigate(json.loads(row[0]),g)
        except ValueError as e:raise HTTPException(400,str(e))
        with warehouse.conn(ops.path) as db:db.execute('insert into councils values(?,?,?,?)',(out['id'],i,out['at'],json.dumps(out,ensure_ascii=False)))
        return out
    @api.get('/api/council/{i}')
    def history(i:str):
        with warehouse.conn(ops.path) as db:
            return [dict(id=k,at=t) for k,t in db.execute('select id,at from councils where brief=? order by rowid desc limit 20',(i,))]
    @api.get('/api/council/{i}/{key}')
    def detail(i:str,key:str):
        with warehouse.conn(ops.path) as db:row=db.execute('select payload from councils where brief=? and id=?',(i,key)).fetchone()
        if not row:raise HTTPException(404,'未找到本日报的分析记录')
        return json.loads(row[0])

