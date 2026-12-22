"""Local business briefs. Scheduling never sends anything to third parties."""
from contextlib import asynccontextmanager
from datetime import date,datetime,timedelta,timezone
import io,json,logging,threading,uuid
import httpx
from fastapi import HTTPException,Response
from pydantic import BaseModel,Field,ConfigDict
import ops,team,warehouse

def now():
    return datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None)

class Rule(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source:str=Field('demo',min_length=1,max_length=80)
    at:str=Field('09:00',pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    enabled:bool=False
    monitor:bool=False
    decline:int=Field(20,ge=1,le=100)
    refund:int=Field(10,ge=1,le=100)
    cover:int=Field(3,ge=1,le=30)

def resolve(db,key):
    if key=='demo':return key,'模拟店群','2026-11-30'
    if key=='latest':
        row=db.execute('select s.id,s.name,s.last from sources s join s5_batches b on b.batch=s.id order by b.rowid desc limit 1').fetchone()
    else:row=db.execute('select id,name,last from sources where id=?',(key,)).fetchone()
    if not row:raise ValueError('没有对应批次，请先导入经营数据或选择模拟店群')
    return row

def build(db,rule,clock):
    src,title,last=resolve(db,rule.source)
    day=date.fromisoformat(last)
    if day>clock.date():raise ValueError('最新付款日期晚于今天，请核对日期后重新导入')
    start=str(day-timedelta(days=7))
    table,where,args=warehouse.table('orders',src)
    measures='count(*),sum(paid),sum(refund),sum(paid-refund-cost-fee-ship)'
    days={r[0]:r[1:] for r in db.execute(f'select day,{measures} from {table} where {where} and day between ? and ? group by day',args+[start,last])}
    platforms=db.execute(f'select platform,{measures} from {table} where {where} and day=? group by platform order by 2 desc',args+[last]).fetchall()
    trend=[[str(day-timedelta(days=n)),days.get(str(day-timedelta(days=n)))] for n in range(7,-1,-1)]
    count,paid,refund,profit=days[last]
    net=paid-refund
    base=sum(r[1]-r[2] for _,r in trend[:-1] if r)
    diff=round(100*(7*net-base)/base,2) if len(days)==8 and base>0 else None
    ratio=round(100*refund/paid,2) if paid else None
    alerts=[]
    age=(clock.date()-day).days
    if age>1:alerts.append(f'数据滞后 {age} 天，请确认订单是否已同步。')
    elif age==0:alerts.append('当日数据可能尚未齐全。')
    if diff is None:alerts.append('前七天缺少订单记录或净销售额基准为零，未判断销售降幅。')
    elif age and (base-7*net)*100>=rule.decline*base:alerts.append(f'净销售额较前七天日均下降 {-diff:.2f}%，请逐平台核对销量和退款。')
    if paid and refund*100>=paid*rule.refund:alerts.append(f'退款金额占实付 {ratio:.2f}%，请复核高退款订单。')
    if profit<0:alerts.append('贡献利润为负，请核对退款、成本和履约费用。')
    risk=None
    if src=='demo' or src.startswith('s5_'):
        fc=team.forecast(db,src);stock=team.inventory(db,src)
        risk=[]
        for sku,demand in fc.items():
            name,available,transit=stock[sku]
            if available*56 < demand*rule.cover:
                risk.append([sku,name,available,transit,round(demand/56,2),round(available*56/demand,2)])
        risk.sort(key=lambda x:(x[-1],-x[4],x[0]))
        if risk:alerts.append(f'{len(risk)} 个 SKU 现货预计不足 {rule.cover} 天，请结合在途数量核对补货。')
        if src!='demo':
            first=db.execute('select first from sources where id=?',(src,)).fetchone()[0]
            if first>str(day-timedelta(days=27)):alerts.append('订单覆盖不足 28 天，可能低估销量和缺货风险。')
    stamp=clock.isoformat(timespec='seconds',sep=' ')
    note='模拟数据' if src=='demo' else '导入数据'
    summary=f'OfficePilot 经营日报 · {last}（{note}）\n生成于 {stamp} 北京时间\n{count} 行订单，净销售额 ¥{net/100:,.2f}，退款 ¥{refund/100:,.2f}，贡献利润 ¥{profit/100:,.2f}。'
    if diff is not None:summary+=f'\n净销售额相对前七天均值 {diff:+.2f}%。'
    summary+='\n'+('\n'.join(alerts) or '未触发已设置的预警。')
    if risk is None:summary+='\n订单单表未核查库存。'
    return dict(id=uuid.uuid4().hex,created=stamp,source=src,title=title,day=last,rule=rule.model_dump(),trend=trend,platforms=platforms,
                risk=risk,alerts=alerts,summary=summary,orders=count,paid=paid,refund=refund,net=net,profit=profit,ratio=ratio,diff=diff)

def workbook(r):
    from openpyxl import Workbook
    book=Workbook()
    ws=book.active;ws.title='经营日报'
    ws.append(['数据日期','来源','生成时间（北京时间）','订单行','实付元','退款元','净销售额元','贡献利润元','批次'])
    ws.append([r['day'],r['title'],r['created'],r['orders'],r['paid']/100,r['refund']/100,r['net']/100,r['profit']/100,r['source']])
    for alert in r['alerts']:ws.append([alert])
    for name,label,rows in [('八日趋势','付款日期',r['trend']),('平台拆分','平台',[(x[0],x[1:]) for x in r['platforms']])]:
        ws=book.create_sheet(name);ws.append([label,'订单行','实付元','退款元','净销售额元','贡献利润元'])
        for k,v in rows:ws.append([k,v[0],v[1]/100,v[2]/100,(v[1]-v[2])/100,v[3]/100] if v else [k,'无记录'])
    if r['risk'] is not None:
        ws=book.create_sheet('库存提醒');ws.append(['SKU','商品','可用','在途','预测日销量','现货可售天数'])
        for row in r['risk']:ws.append(row)
    for ws in book:
        ws.freeze_panes='A2'
        for c in ws[1]:ws.column_dimensions[c.column_letter].width=26
        for row in ws:
            for c in row:
                if isinstance(c.value,str):c.data_type='s'
    buf=io.BytesIO();book.save(buf);return buf.getvalue()

def install(a):
    api=a.app
    def dbopen():return warehouse.conn(ops.path)
    with dbopen() as db:
        db.executescript("""
        create table if not exists brief_config(id integer primary key,settings text);
        create table if not exists briefs(id text primary key,slot text unique,created text,day text,title text,n integer,payload text,sent text,seen integer);
        update briefs set sent='待核实' where sent='发送中';
        """)
    def config(db):
        row=db.execute('select settings from brief_config where id=1').fetchone()
        return Rule.model_validate_json(row[0]) if row else Rule()
    def load(i):
        with dbopen() as db:
            row=db.execute('select payload,sent,seen,slot from briefs where id=?',(i,)).fetchone()
        if not row:raise HTTPException(404,'日报不存在')
        return dict(json.loads(row[0]),sent=row[1],seen=bool(row[2]),scheduled=bool(row[3]))
    def make(rule,clock,slot=None):
        ops.ensure_data()
        with dbopen() as db:
            r=build(db,rule,clock)
            db.execute('begin immediate')
            if slot and config(db)!=rule:return
            if db.execute("insert or ignore into briefs values(?,?,?,?,?,?,?,'未发送',0)",(r['id'],slot,r['created'],r['day'],r['title'],len(r['alerts']),json.dumps(r,ensure_ascii=False))).rowcount:
                return r['id']
    def tick(clock):
        slot=str(clock.date())
        with dbopen() as db:
            rule=config(db)
            if not rule.enabled or clock.strftime('%H:%M')<rule.at or db.execute('select 1 from briefs where slot=?',(slot,)).fetchone():return
        return make(rule,clock,slot)
    api.state.tick7=tick
    import monitor
    scan_status=monitor.install(api,dbopen,config,resolve,now)
    health={'error':'','monitor':''}
    prior=api.router.lifespan_context
    @asynccontextmanager
    async def lifespan(application):
        event=threading.Event()
        def scheduler():
            while not event.wait(20):
                try:
                    tick(now());health['error']=''
                except ValueError as e:health['error']=str(e)
                except Exception:
                    health['error']='定时生成失败，请检查本地数据和磁盘空间。'
                    logging.exception('Brief failed')
                try:
                    api.state.scan14(now())
                    health['monitor']=''
                except ValueError as e:health['monitor']=str(e)
                except Exception:
                    health['monitor']='平台巡检失败，请核对数据来源和本地存储。'
                    logging.exception('Monitor failed')
        async with prior(application):
            threading.Thread(target=scheduler,daemon=True,name='BriefScheduler').start()
            try:yield
            finally:event.set()
    api.router.lifespan_context=lifespan
    @api.get('/api/brief')
    def dashboard():
        ops.ensure_data()
        with dbopen() as db:
            rule=config(db)
            history=[dict(id=i,at=t,day=d,title=name,n=n,seen=seen,auto=bool(slot)) for i,t,d,name,n,seen,slot in db.execute('select id,created,day,title,n,seen,slot from briefs order by rowid desc limit 60')]
            sources=db.execute('select id,name,last from sources order by rowid desc').fetchall()
            ran=bool(db.execute('select 1 from briefs where slot=?',(str(now().date()),)).fetchone())
        return dict(rule=rule,history=history,sources=sources,ran=ran,hook=a.enabled,error=health['error'] or health['monitor'])
    @api.get('/api/brief/status')
    def status():
        with dbopen() as db:
            unseen=db.execute('select count(*) from (select n,seen from briefs order by rowid desc limit 60) where n>0 and seen=0').fetchone()[0]
            latest=db.execute('select id from briefs order by rowid desc limit 1').fetchone()
            scan=scan_status(db)
        return dict(scan=scan,count=unseen,last=latest[0] if latest else '',error=health['error'] or health['monitor'])
    @api.post('/api/brief/settings')
    def save(rule:Rule):
        ops.ensure_data()
        with dbopen() as db:
            if rule.enabled or rule.monitor:
                try:resolve(db,rule.source)
                except ValueError as e:raise HTTPException(400,str(e))
            db.execute('insert or replace into brief_config values(1,?)',(rule.model_dump_json(),))
        health.update(error='',monitor='')
        return dict(ok=True)
    @api.post('/api/brief/run')
    def run(rule:Rule):
        try:return load(make(rule,now()))
        except ValueError as e:raise HTTPException(400,str(e))
    @api.get('/api/brief/{i}')
    def read(i:str):return load(i)
    @api.get('/brief/{i}.xlsx')
    def export(i:str):
        r=load(i)
        return Response(workbook(r),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':f'attachment; filename=OfficePilot-{r["day"]}-{i[:6]}.xlsx'})
    @api.post('/api/brief/{i}/seen')
    def seen(i:str):
        with dbopen() as db:db.execute('update briefs set seen=1 where id=?',(i,))
        return load(i)
    @api.post('/api/brief/{i}/send')
    def send(i:str,b:dict):
        r=load(i)
        if not a.enabled or b.get('confirm') is not True:raise HTTPException(400,'请先配置飞书并确认发送')
        with dbopen() as db:
            if not db.execute("update briefs set sent='发送中' where id=? and sent in ('未发送','发送失败')",(i,)).rowcount:
                raise HTTPException(409,'已处理或状态待核实，请勿重复发送')
        try:
            res=httpx.post(a.hook,json={'msg_type':'text','content':{'text':r['summary']}},timeout=10)
            res.raise_for_status()
            result=res.json()['code']
            state='已发送' if result==0 else '发送失败'
        except Exception:state='待核实'
        with dbopen() as db:db.execute('update briefs set sent=? where id=?',(state,i))
        return load(i)

