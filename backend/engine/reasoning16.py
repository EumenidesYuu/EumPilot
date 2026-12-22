"""Adaptive cohort analysis. Model picks constrained tools; raw records stay local."""
import os,json
from collections import defaultdict
from datetime import date
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel,ConfigDict,Field,SecretStr,StrictBool
import pymysql
import ops,council,warehouse
from office import cents


class Ask(BaseModel):
    model_config=ConfigDict(extra='forbid')
    smart:StrictBool=False
    focus:Literal['auto','refund','margin']='auto'


class MySQL(Ask):
    user:str=Field(min_length=1,max_length=64)
    password:SecretStr=Field(min_length=1,max_length=256)
    start:date|None=None
    end:date|None=None


class Decision(BaseModel):
    model_config=ConfigDict(extra='forbid')
    pick:str
    reason:Literal['concentration','loss','contrast','limited','cost','refund']


PROMPT="""你是电商分析员，按当前证据选择下一项核验，不得生成SQL或业务数值。
只输出 JSON {"pick":"候选项","reason":"原因码"}。pick 必须来自 options。
目标 refund 是找退款金额集中处，margin 是找利润最低处。先选维度，再根据首轮集中度及亏损信号在该子集选另一维度。
最后选复核工具 refund_test 检验去掉退款能否消除亏损，cost_test 核验扣退款前成本是否已超过收入，
mix_test 比较子集退款占比和全样本。signals 给出各候选或当前子集的本机信号，优先有损失或集中的分组，优先核查有足够样本的维度。原因码只能用 concentration、loss、contrast、limited、cost、refund。
sample_small 表示不足五行，majority 表示该组占上层过半退款，loss 表示所查口径为负。"""


def mysql_rows(req):
    if req.start and req.end and req.start>req.end:raise ValueError('起始日不能晚于截止日')
    conditions=["order_status='completed'"]
    args=[]
    for op,d in [('>=',req.start),('<=',req.end)]:
        if d:
            conditions.append('order_date '+op+' %s')
            args.append(d)
    sql="""SELECT order_item_id,order_date,channel,store_id,store_name,product_id,category,
             item_amount,cost_amount,refund_amount FROM chatbi_demo.chatbi_fact_order_items WHERE """
    try:
        with pymysql.connect(host='127.0.0.1',port=3306,user=req.user,password=req.password.get_secret_value(),
                             connect_timeout=4,read_timeout=15,write_timeout=8,local_infile=False,charset='utf8mb4') as db,db.cursor() as cur:
            cur.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY')
            cur.execute(sql+' AND '.join(conditions)+' ORDER BY order_date,order_item_id LIMIT 50001',args)
            data=cur.fetchall()
            db.rollback()
    except pymysql.MySQLError as exc:
        raise ValueError({1045:'MySQL 登录失败，请检查账号和密码。',1142:'该账号无权读取订单视图。',1146:'未找到 chatbi_demo 订单视图。'}.get(exc.args[0],'无法读取本机 MySQL，请核对服务及订单视图。')) from None
    if len(data)>50000:raise ValueError('超过五万行，请缩小日期范围。')
    ids=set()
    rows=[]
    for oid,d,channel,sid,shop,sku,cat,p,c,r in data:
        if oid is None or oid in ids:raise ValueError('存在空白或重复订单行编号，已停止汇总。')
        ids.add(oid)
        if None in (d,p,c,r,sid,sku):raise ValueError('日期、金额、店铺或商品编号不完整。')
        rows.append(dict(day=str(d),platform=str(channel or '未知渠道'),shop=f'{shop} · {sid}',sku=str(sku),
                         category=str(cat or '未分类'),paid=cents(p),cost=cents(c),refund=cents(r)))
    return rows


def total(rows):
    p=sum(x['paid'] for x in rows)
    c=sum(x['cost'] for x in rows)
    f=sum(x['refund'] for x in rows)
    return dict(n=len(rows),paid=p,cost=c,refund=f,margin=p-c-f)


def analyse(rows,req,dims):
    if not rows:raise ValueError('所选范围没有订单。')
    base=total(rows)
    focus=req.focus
    if focus=='auto':focus='refund' if base['refund'] and base['margin']>=0 else 'margin'
    if focus=='refund' and not base['refund']:focus='margin'
    result=dict(first=min(r['day'] for r in rows),last=max(r['day'] for r in rows),total=base,focus=focus,steps=[],calls=0,fallback=False)
    active=req.smart and all(os.getenv('MODEL_'+k) for k in ('URL','NAME','KEY'))
    result['fallback']=bool(req.smart and not active)
    flags=dict(focus=focus,loss=base['margin']<0,has_refund=bool(base['refund']),checked=[])
    def choose(options,signals):
        nonlocal active
        if active and len(options)>1:
            try:
                result['calls']+=1
                choice=council.model('经营深度研判',PROMPT,dict(flags,options=options,signals=signals),Decision)
                if choice.pick not in options:raise ValueError()
                return choice.pick,choice.reason
            except Exception:
                active=False
                result['fallback']=True
        return options[0],None
    subset=rows
    for _ in range(2):
        candidates={}
        parent=total(subset)
        for dim in dims:
            groups=defaultdict(list)
            for row in subset:groups[row[dim]].append(row)
            if len(groups)<2:continue
            def rank(pair):
                t=total(pair[1])
                return (-t['refund'] if focus=='refund' else t['margin'],pair[0])
            name,group=min(groups.items(),key=rank)
            candidates[dim]=(name,group,total(group))
        if not candidates:break
        options=sorted(candidates,key=lambda d:-candidates[d][2]['refund'] if focus=='refund' else candidates[d][2]['margin'])
        # Expose only category flags for each candidate, never labels, rows or amounts.
        signals={dim:dict(loss=t['margin']<0,majority=t['refund']*2>parent['refund'],
                          sample_small=t['n']<5,cost_exceeds=t['cost']>t['paid'])
                 for dim,(_,_,t) in candidates.items()}
        pick,reason=choose(options,signals)
        name,subset,t=candidates[pick]
        result['steps'].append(dict(pick=pick,reason=reason,name=name,total=t))
        flags['checked'].append(dict(dimension=pick,loss=t['margin']<0,majority=t['refund']*2>parent['refund'],
                                     sample_small=t['n']<5,cost_exceeds=t['cost']>t['paid']))
    t=total(subset)
    tools=['cost_test']
    if t['refund']:tools.insert(0,'refund_test')
    if t['paid'] and base['paid'] and t['n']<base['n']:
        tools.insert(0 if t['margin']>=0 else len(tools),'mix_test')
    pick,reason=choose(tools,dict(loss=t['margin']<0,sample_small=t['n']<5,
                      higher_refund_share=t['refund']*base['paid']>base['refund']*t['paid'],
                      cost_exceeds=t['cost']>t['paid']))
    result['review']=dict(pick=pick,reason=reason,total=t,before=t['paid']-t['cost'],
                          higher=t['refund']*base['paid']>base['refund']*t['paid'])
    return result


def install(api):
    @api.post('/api/reason16/mysql')
    def mysql(req:MySQL):
        try:return analyse(mysql_rows(req),req,['shop','platform','category','sku'])
        except ValueError as e:raise HTTPException(400,str(e)) from None

    @api.post('/api/reason16/batch/{key}')
    def batch(key:str,req:Ask):
        ops.ensure_data()
        with warehouse.conn(ops.path) as db:
            if not db.execute('select 1 from sources where id=?',(key,)).fetchone():raise HTTPException(404,'请选择已导入的订单')
            data=db.execute('select id,day,platform,wh,sku,paid,refund,cost+fee+ship from uploads where batch=? limit 100001',(key,)).fetchall()
        if len(data)>100000:raise HTTPException(400,'请选择十万行以内的批次')
        rows=[dict(day=d,platform=p,wh=w,sku=s,paid=a,refund=f,cost=c,shop=json.loads(i)[0] if key.startswith('u16_') else '') for i,d,p,w,s,a,f,c in data]
        try:return analyse(rows,req,['shop','platform','wh','sku'])
        except ValueError as e:raise HTTPException(400,str(e)) from e
