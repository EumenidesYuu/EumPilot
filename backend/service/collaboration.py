"""Four scoped analysts and an executive decision policy. All money is integer fen."""
from collections import defaultdict
from datetime import date,timedelta
from concurrent.futures import ThreadPoolExecutor
import ops,team,warehouse,council
from pydantic import BaseModel,ConfigDict

class Agenda(BaseModel):
    model_config=ConfigDict(extra='forbid')
    priority:str

def coordinate(report,losses,buy,smart):
    decision=report['decision']
    deep=report['deep']
    if not decision['eligible']:
        return '先补齐本期样本，暂缓经营调整。',False
    agenda={}
    if decision['risk'] not in ('常规','局部亏损'):agenda['review']=decision['check']
    if losses:agenda['margin']='优先核对亏损商品的进货价、退款与履约费，查清前暂缓补货。'
    if buy and buy['count']:agenda['stock']='先核实在途到货时间和库存覆盖天数，再复核可选报价。'
    if not agenda:return '未触发当前风险规则，继续观察下一个完整周期。',False
    if smart and deep and not deep['fallback'] and len(agenda)>1:
        try:
            deep['calls']+=1
            choice=council.model('经营联合决策',
                '从 options 选择最先核查的事项。review 核查整店风险，margin 查亏损商品，stock 查库存。'
                '优先避免扩大亏损。只返回 JSON {"priority":"候选项"}，不生成金额或指令。',
                dict(options=list(agenda),loss=report['total']['margin']<0,
                     refund_risk=decision['risk']=='高退款',held=bool(buy and buy['held'])),Agenda)
            return agenda[choice.priority],True
        except Exception:deep['fallback']=True
    return next(iter(agenda.values())),False

class Disagreement(ValueError):
    pass

def operations(rows):
    by_channel=defaultdict(lambda:[0,0,0])
    for _,platform,paid,refund,*_ in rows:
        item=by_channel[platform]
        item[0]+=1
        item[1]+=paid
        item[2]+=refund
    name=min(by_channel,key=lambda k:(-by_channel[k][2],k))
    count,paid,refund=by_channel[name]
    return dict(platform=name,n=count,paid=paid,refund=refund,channels=len(by_channel),
        total=[sum(v[i] for v in by_channel.values()) for i in range(3)])

def finance(rows):
    ledger=defaultdict(lambda:[0,0,0,0])
    for sku,_,paid,refund,cost,fee,ship in rows:
        item=ledger[sku]
        item[0]+=1
        item[1]+=paid
        item[2]+=refund
        item[3]+=paid-refund-cost-fee-ship
    return dict(ledger),[sum(v[i] for v in ledger.values()) for i in range(4)]

def inventory(stock,demand):
    alerts=[]
    for sku,units in demand.items():
        if sku not in stock or units<=0:continue
        _,available,transit=stock[sku]
        if available*56>=units*3:continue
        # Seven days of demand, less free stock and goods already in transit.
        gap=max(0,(units*7+55)//56-available-transit)
        alerts.append(dict(sku=sku,available=available,transit=transit,gap=gap,
            cover=round(available*56/units,2),units=units))
    return sorted(alerts,key=lambda a:(a['cover'],a['sku']))

def sourcing(quotes):
    by_sku=defaultdict(list)
    for sku,vendor,price,moq,fee,lead in quotes:
        if price>0 and moq>0 and fee>=0 and lead>=0:
            by_sku[sku].append((vendor,price,moq,fee,lead))
    return by_sku

def reconcile(alerts,quotes,ledger,eligible,budget,days=28):
    lines=[]
    spent=0
    for alert in alerts:
        line=dict(alert)
        sku=alert['sku']
        group=ledger.get(sku)
        options=[]
        for vendor,price,moq,fee,lead in quotes.get(sku,[]):
            qty=max(alert['gap'],moq)
            if lead<=3:options.append((price*qty+fee,lead,vendor,qty,price,fee))
        if not eligible:reason='本期数据待补'
        elif days<28:reason='近 28 天订单日期不完整'
        elif not alert['gap']:reason='在途可覆盖缺口，核对到货日'
        elif not group or group[0]<5:reason='本期样本不足 5 行'
        elif group[3]<=0:reason='商品贡献利润非正，先查成本'
        elif group[2] and group[2]*10>=group[1]:reason='退款占比过高，先查售后'
        elif not options:reason='缺少 3 天内可交付的有效报价'
        else:
            amount,lead,vendor,qty,price,fee=min(options)
            line.update(vendor=vendor,qty=qty,amount=amount,lead=lead,price=price,fee=fee,
                choices=len(options),late=lead*alert['units']>alert['available']*56)
            if amount!=qty*price+fee or qty<alert['gap']:raise Disagreement()
            if budget is not None and spent+amount>budget:reason='超过剩余试算预算'
            else:
                reason=''
                spent+=amount
        line['hold']=reason
        lines.append(line)
    if spent!=sum(x['amount'] for x in lines if not x['hold']):raise Disagreement()
    return dict(spent=spent,budget=budget,count=len(lines),held=sum(bool(x['hold']) for x in lines),
        lines=lines[:10])

def investigate(report,shop,budget=None,smart=False):
    key=report['source']
    linked=key=='demo' or key.startswith('s5_')
    if shop is not None and not key.startswith('u16_'):raise Disagreement()
    with warehouse.conn(ops.path) as db:
        db.execute('begin')
        table,where,args=warehouse.table('orders',key)
        if shop is not None:
            where+=" and json_extract(id,'$[0]')=?"
            args=args+[shop]
        args=args+[report['first'],report['last']]
        clause=f"from {table} where {where} and day between ? and ?"
        rows=db.execute('select sku,platform,paid,refund,cost,fee,ship '+clause+' limit 100001',args).fetchall()
        if not rows or len(rows)>100000:raise Disagreement()
        raw=db.execute('select count(*),sum(paid),sum(refund),sum(paid-refund-cost-fee-ship) '+clause,args).fetchone()
        stock,demand,quotes={},{},[]
        days=0
        if linked:
            start=str(date.fromisoformat(report['last'])-timedelta(days=27))
            days=db.execute('select count(distinct day) '+clause,args[:-2]+[start,report['last']]).fetchone()[0]
            stock=team.inventory(db,key)
            demand=team.forecast(db,key)
            qt,qw,qa=warehouse.table('offers',key)
            quotes=db.execute(f'select sku,vendor,price,moq,freight,lead from {qt} where {qw}',qa).fetchall()
    with ThreadPoolExecutor(max_workers=4) as pool:
        ops_job=pool.submit(operations,rows)
        fin_job=pool.submit(finance,rows)
        stock_job=pool.submit(inventory,stock,demand)
        buy_job=pool.submit(sourcing,quotes)
        channel=ops_job.result()
        ledger,totals=fin_job.result()
        alerts,offers=stock_job.result(),buy_job.result()
    expected=[report['total'][k] for k in ('n','paid','refund','margin')]
    if list(raw)!=totals or totals!=expected or channel.pop('total')!=totals[:3]:
        raise Disagreement()
    if linked and (not report['stock'] or report['stock']['count']!=len(alerts)):raise Disagreement()
    losses=sorted((v[3],sku,v[0]) for sku,v in ledger.items() if v[0]>=5 and v[3]<0)
    decision=report['decision']
    buy=reconcile(alerts,offers,ledger,decision['eligible'],budget,days) if linked else None
    if losses and decision['risk']=='常规':
        decision.update(risk='局部亏损',check='整体盈利可能掩盖单品亏损，优先核对负贡献商品的采购成本与退款。')
    summary,model=coordinate(report,losses,buy,smart)
    if linked and days<28 and alerts and decision['risk']=='常规':
        summary='先补齐最近 28 天订单记录，再评估补货需求。'
    return dict(version=25,model=model,summary=summary,operations=channel,
        finance=dict(skus=len(ledger),losses=len(losses),worst=[dict(sku=k,n=n,margin=v) for v,k,n in losses[:3]]),
        inventory=dict(days=days,count=len(alerts),unmatched=len(set(demand)-set(stock))) if linked else None,
        purchase=buy)
