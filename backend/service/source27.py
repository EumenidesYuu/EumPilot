"""Fixed local MySQL queries. Only the Windows-protected view user connects."""
from contextlib import contextmanager
import csv,io,hashlib
from datetime import date,timedelta
from decimal import Decimal
from pathlib import Path
import pymysql

PROFILE=Path(__file__).resolve().parents[2]/'settings/source27.win'
FIELDS=('paid','refund','goods','fee','ship')

@contextmanager
def reader():
    import win32crypt
    pwd=win32crypt.CryptUnprotectData(PROFILE.read_bytes(),None,None,None,0)[1].decode()
    with pymysql.connect(host='127.0.0.1',user='op27_reader',password=pwd,database='officepilot27_source',
            local_infile=False,charset='utf8mb4',connect_timeout=4,read_timeout=30) as db,db.cursor() as cur:
        cur.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY')
        try:yield cur
        finally:db.rollback()

def demo():
    with reader() as cur:
        cur.execute('''select store_id,order_date,count(*),sum(item_amount),sum(cost_amount),sum(refund_amount)
            from v_demo_orders group by store_id,order_date''')
        view={(s,d):(n,p,g,f) for s,d,n,p,g,f in cur.fetchall()}
        cur.execute('select store_id,order_date,line_count,paid,goods,refund from v_demo_check')
        check={(s,d):(n,p,g,f) for s,d,n,p,g,f in cur.fetchall()}
    return dict(lines=sum(x[0] for x in view.values()),shops=len({s for s,d in view}),
        groups=len(view),mismatch=sum(view.get(k)!=check.get(k) for k in view.keys()|check.keys()))

def sources():
    with reader() as cur:
        cur.execute('select shop,count(*),min(paid_day),max(paid_day) from v_orders group by shop order by shop')
        return [dict(shop=shop,count=n,first=str(first),last=str(last)) for shop,n,first,last in cur.fetchall()]

def cents(value):
    amount=Decimal(value)*100
    if not amount.is_finite() or amount!=amount.to_integral_value():raise ValueError('金额必须精确到分')
    return int(amount)

def extract(shop,last):
    import warehouse
    end=date.fromisoformat(last)
    start=end-timedelta(days=27)
    with reader() as cur:
        cur.execute('''select line_id,paid_day,platform,warehouse,sku,quantity,paid,refund,goods,fee,ship
          from v_orders where shop=%s and paid_day between %s and %s order by paid_day,platform,line_id limit 50000''',(shop,start,end))
        rows=cur.fetchall()
    if not rows or rows[-1][1]!=end:raise ValueError('所选期末没有订单')
    if len(rows)>=50000:raise ValueError('28 天超过 49999 行，请分批导入')
    if len({(x[2],x[0]) for x in rows})!=len(rows):raise ValueError('存在重复订单行')
    if any(None in x for x in rows):raise ValueError('缺少订单字段，未导入')
    buf=io.StringIO()
    writer=csv.writer(buf)
    writer.writerow(warehouse.HEAD)
    writer.writerows(rows)
    raw=buf.getvalue().encode()
    if len(raw)>15000000:raise ValueError('批次超过 15 MB')
    return raw,dict(shop=shop,first=str(start),last=last,lines=len(rows),days=len({r[1] for r in rows}),
        margin=sum(cents(x[6])-sum(cents(y) for y in x[7:]) for x in rows),
        digest=hashlib.sha256(shop.encode()+bytes([0])+raw).hexdigest())

def statements(shop,base,after):
    with reader() as cur:
        cur.execute("""select paid_day,document_ref,paid,refund,goods,fee,ship,extra_cost
           from v_settlements where shop=%s and ((paid_day between %s and %s) or (paid_day between %s and %s))
           order by paid_day""",(shop,base['first'],base['last'],after['first'],after['last']))
        return [dict(day=str(day),ref=ref,**dict(zip((*FIELDS,'extra'),map(cents,values))))
                for day,ref,*values in cur.fetchall()]

def reconcile(base,after,lines,goal):
    ledger={x['day']:x for x in lines}
    if len(ledger)!=len(lines):raise ValueError('财务视图出现重复日期')
    issues=[]
    costs=[]
    for report in (base,after):
        expense=0
        for point in report['series']:
            day=point['day']
            entry=ledger.get(day)
            if not entry or not entry['ref'].strip():
                issues.append(day+' 缺少结算单据')
                continue
            if entry['extra']<0:raise ValueError('额外费用不能为负')
            expense+=entry['extra']
            for key,label in zip(FIELDS,['实付','退款','货品成本','平台费','履约费']):
                if entry[key]!=point['values'][key]:
                    issues.append(f"{day} {label}差额 {entry[key]-point['values'][key]} 分")
        costs.append(expense)
    receipt=dict(ok=not issues,issues=issues[:5],count=len(issues),days=len(ledger))
    if not issues:
        gross=after['total']['margin']-base['total']['margin']
        net=gross-costs[1]+costs[0]
        n0,n1=base['total']['n'],after['total']['n']
        if n0>0 and n1>0:
            change=Decimal(after['total']['margin']-costs[1])/n1-Decimal(base['total']['margin']-costs[0])/n0
            receipt.update(unitChange=round(change),normalized=round(change*n1))
        receipt.update(gross=gross,extraChange=costs[1]-costs[0],net=net,met=net>=goal)
    return receipt
