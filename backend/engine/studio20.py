"""Reconciled business reviews over fixed snapshots and read-only MySQL metadata."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta
from typing import Literal
import json
import pymysql
from fastapi import HTTPException
from pydantic import BaseModel,ConfigDict,Field,SecretStr,StrictBool
import briefing,ops,team,warehouse,reasoning16
from office import cents


class Review(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source:str=Field(default='demo',min_length=1,max_length=80)
    days:Literal[7,14,30]=14
    focus:Literal['auto','margin','refund','stock']='auto'
    deep:StrictBool=False
    smart:StrictBool=False


def finance(rows):
    paid,refund,cost,fee,ship=[sum(x[k] for x in rows) for k in ('paid','refund','goods','fee','ship')]
    return dict(n=len(rows),paid=paid,refund=refund,goods=cost,fee=fee,ship=ship,
                net=paid-refund,margin=paid-refund-cost-fee-ship)


def groups(rows,key):
    data=defaultdict(list)
    for row in rows:data[row[key]].append(row)
    return {k:finance(v) for k,v in data.items()}


def inventory(stock,demand):
    if stock is None:return None
    risk=[]
    for sku,units in demand.items():
        if sku not in stock:continue
        name,available,transit=stock[sku]
        if units>0 and available*56<units*3:
            risk.append(dict(sku=sku,available=available,transit=transit,cover=round(available*56/units,2)))
    risk.sort(key=lambda x:(x['cover'],x['sku']))
    return dict(count=len(risk),top=risk[:5],unmatched=len(set(demand)-set(stock)))


def verify(total,byday,bychannel,raw):
    for k in total:
        if any(sum(v[k] for v in part.values())!=total[k] for part in (byday,bychannel)):
            raise ValueError('渠道、日期与汇总金额不一致，暂停生成建议。')
    if (total['n'],total['margin'])!=raw:
        raise ValueError('明细与独立核算不一致，暂停生成建议。')


def challenge(rows,deep):
    # Reconstruct the selected subgroup independently and broaden sparse samples.
    kept=rows
    reliable=rows
    level='渠道'
    for step in deep['steps']:
        kept=[x for x in kept if x[step['pick']]==step['name']]
        if not kept or reasoning16.total(kept)!=step['total']:
            raise ValueError('所选分组无法复算，暂停给出建议。')
        if len(kept)>=5:
            reliable=kept
            level={'wh':'仓库','shop':'店铺','sku':'商品'}[step['pick']]
    if reasoning16.total(kept)!=deep['review']['total']:
        raise ValueError('复核范围与明细不符。')
    final=finance(reliable)
    weak=len(kept)<5
    if final['n']<5:
        note='渠道样本也不足五行，只列出金额，暂不建议调整经营策略。'
    elif final['margin']<0 and final['margin']+final['refund']<0:
        note='即使不计退款仍会亏损，先核对进货价、折扣和履约成本。'
    elif final['margin']<0:
        note='退款金额大于或等于亏损额，请逐单核对退款与成本冲回。'
    elif final['refund'] and final['refund']*10>=final['paid']:
        note='虽有盈利，退款已占实付至少 10%，建议先查售后原因。'
    else:
        note='当前口径下未发现亏损或高退款占比，暂缓调整，继续观察。'
    return dict(broadened=weak and len(reliable)>len(kept),level=level,n=final['n'],margin=final['margin'],note=note)


def review(q,shop=None):
    ops.ensure_data()
    if q.source=='latest':raise ValueError('请指定固定批次')
    with warehouse.conn(ops.path) as db:
        db.execute('begin')
        key,title,last=briefing.resolve(db,q.source)
        table,where,args=warehouse.table('orders',key)
        if shop is not None:
            if not key.startswith('u16_'):raise ValueError('需要新版订单批次')
            where+=" and json_extract(id,'$[0]')=?"
            args=args+[shop]
            last=db.execute(f"select max(day) from {table} where {where}",args).fetchone()[0]
            if not last:raise ValueError('店铺没有订单')
            title=shop+' · '+key[-6:]
        end=date.fromisoformat(last)
        today=briefing.now().date()
        if end>today:raise ValueError('最新付款日晚于今天')
        dates=[str(end-timedelta(days=i)) for i in reversed(range(q.days*2))]
        start=dates[q.days]
        records=db.execute(f"""select id,day,sku,platform,wh,paid,refund,cost,fee,ship from {table}
             where {where} and day between ? and ? order by day,id limit 100001""",args+[dates[0],last]).fetchall()
        if len(records)>100000:raise ValueError('所选区间超过十万行，请缩小范围')
        raw=db.execute(f"""select count(*),coalesce(sum(paid-refund-cost-fee-ship),0) from {table}
                  where {where} and day between ? and ?""",args+[start,last]).fetchone()
        stock=demand=None
        if key=='demo' or key.startswith('s5_'):
            stock=team.inventory(db,key)
            demand=team.forecast(db,key)
    rows=[dict(day=d,sku=s,platform=p,wh=w,paid=a,refund=r,goods=c,fee=f,ship=h,cost=c+f+h,
               shop=json.loads(i)[0] if key.startswith('u16_') else '') for i,d,s,p,w,a,r,c,f,h in records]
    active=[x for x in rows if x['day']>=start]
    if not active:raise ValueError('本期没有可核查订单')
    with ThreadPoolExecutor(max_workers=4) as pool:
        totals=pool.submit(finance,active)
        channels=pool.submit(groups,active,'platform')
        days=pool.submit(groups,rows,'day')
        check=pool.submit(inventory,stock,demand)
        total,bychannel,byday,risks=[job.result() for job in (totals,channels,days,check)]
    verify(total,{d:v for d,v in byday.items() if d>=start},bychannel,raw)
    missing=[d for d in dates if d not in byday]
    prior=finance([x for x in rows if x['day']<start]) if not missing and end<today else None
    drivers=[]
    if prior:
        for field in ['paid','refund','goods','fee','ship']:
            drivers.append(dict(field=field,impact=(total[field]-prior[field])*(1 if field=='paid' else -1)))
        drivers.sort(key=lambda x:x['impact'])
        if sum(x['impact'] for x in drivers)!=total['margin']-prior['margin']:raise ValueError('归因差额核对失败')
    focus=q.focus
    if focus=='auto':
        focus='refund' if total['refund']>0 and (total['refund']*10>=total['paid'] or
                 (drivers and drivers[0]['impact']<0 and drivers[0]['field']=='refund')) else 'margin'
    metric='refund' if focus=='refund' and total['refund'] else 'margin'
    platform=min(bychannel,key=lambda p:-bychannel[p]['refund'] if metric=='refund' else bychannel[p]['margin'])
    chosen=[x for x in active if x['platform']==platform]
    parts=groups(chosen,'day')
    day=min(parts,key=lambda d:-parts[d]['refund'] if metric=='refund' else parts[d]['margin'])
    deep=None
    if q.deep and focus!='stock':
        deep=reasoning16.analyse(chosen,reasoning16.Ask(smart=q.smart,focus=metric),['shop','wh','sku'])
    if deep:
        deep['challenge']=challenge(chosen,deep)
    return dict(title=title,source=key,days=q.days,first=start,last=last,priorStart=dates[0],
                priorEnd=dates[q.days-1],today=str(today),partial=end==today,missing=missing,
                total=total,prior=prior,drivers=drivers,stock=risks,focus=focus,metric=metric,
                platform=platform,day=day,channel=bychannel[platform],deep=deep,
                lossDays=sum(x['margin']<0 for x in parts.values()),worstDay=parts[day],
                series=[dict(day=d,values=byday.get(d)) for d in dates[q.days:]])


class Catalog(BaseModel):
    model_config=ConfigDict(extra='forbid')
    user:str=Field(min_length=1,max_length=64)
    password:SecretStr=Field(min_length=1,max_length=256)
    database:str=Field(default='chatbi_demo',pattern=r'^[A-Za-z0-9_]{1,64}$')
    report:StrictBool=False


def catalog(req):
    if req.database.lower() in ('mysql','information_schema','performance_schema','sys'):
        raise ValueError('请选择业务数据库')
    with pymysql.connect(host='127.0.0.1',port=3306,user=req.user,password=req.password.get_secret_value(),
                         database=req.database,connect_timeout=4,read_timeout=15,local_infile=False,charset='utf8mb4') as con,con.cursor() as cur:
        cur.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY')
        cur.execute("""select table_name,column_name,data_type,column_key from information_schema.columns
            where table_schema=%s order by table_name,ordinal_position limit 2001""",(req.database,))
        tables=defaultdict(list)
        for table,col,kind,key in cur.fetchall():tables[table].append([col,kind,key])
        if not tables or sum(map(len,tables.values()))>2000:raise ValueError('数据库为空、无权限或字段超过 2000 个')
        cur.execute("""select table_name,column_name,referenced_table_name,referenced_column_name
            from information_schema.key_column_usage where table_schema=%s and referenced_table_schema=%s
            and referenced_table_name is not null order by table_name,column_name""",(req.database,req.database))
        links=cur.fetchall()
        required={'orders':{'id','order_status','channel'},'order_items':{'id','order_id','item_amount','cost_amount'}}
        ready=all(fields<={c[0] for c in tables.get(k,[])} for k,fields in required.items())
        result=dict(tables=tables,links=links,ready=ready)
        if req.report:
            if not ready:raise ValueError('缺少标准订单字段，未执行跨表汇总')
            cur.execute("""select count(*),count(distinct id) from orders""")
            n,u=cur.fetchone()
            if n!=u:raise ValueError('订单主键重复或缺失，已停止关联')
            cur.execute("""select count(*),count(distinct i.id),count(o.id) from order_items i left join orders o on i.order_id=o.id""")
            n,u,m=cur.fetchone()
            if n!=u or n!=m:raise ValueError('存在重复明细编号或无法匹配的订单，已停止关联')
            cur.execute("""select o.channel,count(*),sum(i.item_amount),sum(i.cost_amount),count(i.item_amount),count(i.cost_amount)
             from order_items i join orders o on i.order_id=o.id where o.order_status='completed'
             group by o.channel order by sum(i.item_amount) desc limit 101""")
            data=cur.fetchall()
            if not data or len(data)>100 or any(n!=p or n!=c for _,n,_,_,p,c in data):
                raise ValueError('没有完成订单、金额缺失或渠道超过 100 个')
            result['report']=[dict(channel=str(name or '未标记'),n=n,amount=cents(a),cost=cents(c)) for name,n,a,c,_,_ in data]
        con.rollback()
        return result


def install(api):
    @api.post('/api/studio20')
    def run(q:Review):
        try:return review(q)
        except ValueError as e:raise HTTPException(400,str(e)) from None

    @api.post('/api/studio20/catalog')
    def schema(req:Catalog):
        try:return catalog(req)
        except pymysql.MySQLError:raise HTTPException(400,'请检查本机 MySQL、账号权限和库名。') from None
        except ValueError as e:raise HTTPException(400,str(e)) from None
