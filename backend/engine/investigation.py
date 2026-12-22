"""Daily contribution analysis. All comparisons keep the same batch and platform."""
from datetime import date, timedelta
import json
import re
import uuid

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

import briefing
import council
import ops
import warehouse


class Scope(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source: str = Field(min_length=1, max_length=80)
    question: str = Field('', max_length=200)


class Run(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source: str = Field(min_length=1, max_length=80)
    day: str = Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    platform: str = Field('', max_length=120)


RELATIVE = {'今天':0, '今日':0, '昨天':1, '昨日':1, '前天':2}
DATE = re.compile(r'今天|今日|昨天|昨日|前天|(?:(\d{4})年)?(\d{1,2})月(\d{1,2})[日号]|(\d{4})[-/](\d{1,2})[-/](\d{1,2})')


def scope(db, req):
    if req.source == 'latest':
        raise ValueError('请指定固定订单批次。')
    key, title, last = briefing.resolve(db, req.source)
    table, where, args = warehouse.table('orders', key)
    platforms = [x[0] for x in db.execute(
        f'select distinct platform from {table} where {where} order by platform', args)]
    today = briefing.now().date()
    result = dict(source=key, title=title, last=last, day=last, platforms=platforms, platform='')
    if not req.question.strip():
        return result
    text = re.sub(r'[\s，,？?。！!]', '', req.question).replace('抖音小店','抖音').replace('抖店','抖音')
    dates = list(DATE.finditer(text))
    if len(dates) != 1:
        raise ValueError('请指定一个付款日，例如「2026年11月30日抖音为什么亏钱？」')
    m = dates[0]
    if m[0] in RELATIVE:
        day = today - timedelta(days=RELATIVE[m[0]])
    else:
        y, month, d = m.groups()[:3] if m[2] else m.groups()[3:]
        try:
            day = date(int(y or today.year),int(month),int(d))
        except ValueError:
            raise ValueError('日期无效，请检查年月日。') from None
    text = DATE.sub('',text)
    for name in sorted(platforms,key=len,reverse=True):
        if name and name in text and name not in ('全部平台','全平台','各平台'):
            result['platform'] = name
            text = text.replace(name,'',1)
            break
    if not re.search('利润|亏钱|亏损|赚钱|赚了|亏了|盈亏',text):
        raise ValueError('日调查支持贡献利润。请单独提问或选择日期和平台。')
    rest = re.sub('请问|请|帮我|看一下|查一下|看看|分析一下|分析|调查|查|为什么|怎么回事|怎么|原因|哪些|哪个|哪家|各平台|全部平台|全平台|平台|贡献利润|利润|亏钱|亏损|赚钱|亏了|赚了|盈亏|下降|减少|下滑|变化|情况|多少|最大的|最大|影响|商品|的|了|是|吗|呢','',text)
    if rest:
        raise ValueError('无法确认条件「'+rest[:24]+'」，请核对批次中的平台，或手动选择日期和平台。')
    result['day'] = day.isoformat()
    return result


def investigate(db, req):
    meta = scope(db, Scope(source=req.source))
    try:
        day = date.fromisoformat(req.day)
        start = str(day-timedelta(days=7))
    except (ValueError, OverflowError):
        raise ValueError('请填写有效的付款日期。') from None
    today = briefing.now().date()
    if day > today:
        raise ValueError('付款日晚于今天，请核对日期。')
    if req.platform and req.platform not in meta['platforms']:
        raise ValueError('该批次中没有这个平台。')
    table, where, args = warehouse.table('orders',req.source)
    where += ' and day between ? and ?'
    args += [start,req.day]
    if req.platform:
        where += ' and platform=?'
        args.append(req.platform)
    rows = db.execute(f"""select day,count(*),sum(paid),sum(refund),sum(cost),sum(fee),sum(ship)
            from {table} where {where} group by day order by day""",args).fetchall()
    if not rows or rows[-1][0]!=req.day:
        raise ValueError(f"{req.day} 在所选范围没有订单。该批次最新付款日为 {meta['last']}，未改用其他日期。")
    margin = council.attribution(rows)
    values = margin['values']
    profit = values[0]-sum(values[1:])
    missing = [str(day-timedelta(days=i)) for i in range(7,0,-1)
               if not any(r[0]==str(day-timedelta(days=i)) for r in rows)]
    if missing or day==today:
        margin.update(delta=None,factors=None)
    delta = margin['delta']
    if delta is not None and delta!=7*profit-sum(r[2]-sum(r[3:]) for r in rows[:-1]):
        raise ValueError('七日变化核对未通过。')
    # Keep integer cents and seven times the change until presentation.
    dimensions = {}
    for dim in ('sku','wh','platform'):
        groups = db.execute(f"""select {dim},
            sum(case when day=? then 1 else 0 end),
            sum(case when day=? then paid-refund-cost-fee-ship else 0 end),
            sum(case when day=? then refund else 0 end),
            sum((case when day=? then 7 else -1 end)*(paid-refund-cost-fee-ship))
            from {table} where {where} group by {dim} order by {dim}""",[req.day]*4+args).fetchall()
        totals = [sum(r[i] for r in groups) for i in range(1,5)]
        if totals[:3]!=[rows[-1][1],profit,values[1]] or (delta is not None and totals[3]!=delta):
            raise ValueError('分组数据与总额不一致，请核实订单。')
        data = [dict(name=k,orders=n,profit=p,refund=f,change7=v if delta is not None else None)
                for k,n,p,f,v in groups if n or (delta is not None and v)]
        dimensions[dim] = dict(
            lowest=sorted((r for r in data if r['orders']),key=lambda r:r['profit'])[:5],
            drag=sorted((r for r in data if (r['change7'] or 0)<0),key=lambda r:r['change7'])[:5],
            changes=sorted((r for r in data if r['change7']),key=lambda r:abs(r['change7']),reverse=True)[:5],
            refunds=sorted((r for r in data if r['refund']),key=lambda r:-r['refund'])[:5])
    return dict(id=uuid.uuid4().hex,at=briefing.now().isoformat(' ',timespec='seconds'),
                **req.model_dump(),title=meta['title'],last=meta['last'],partial=day==today,
                missing=missing,start=start,orders=rows[-1][1],profit=profit,values=values,
                factors7=margin['factors'],change7=delta,groups=dimensions)


def install(api):
    def connect():
        return warehouse.conn(ops.path)

    with connect() as db:
        db.execute('create table if not exists probes(id text primary key, summary text, payload text)')

    @api.get('/api/probe')
    def history():
        with connect() as db:
            return [json.loads(r[0]) for r in db.execute('select summary from probes order by rowid desc limit 20')]

    @api.post('/api/probe/scope')
    def select(req: Scope):
        ops.ensure_data()
        try:
            with connect() as db:
                return scope(db,req)
        except ValueError as exc:
            raise HTTPException(400,str(exc)) from exc

    @api.post('/api/probe')
    def run(req: Run):
        ops.ensure_data()
        try:
            with connect() as db:
                db.execute('begin immediate')
                report = investigate(db,req)
                summary = {k:report[k] for k in ('id','at','day','platform','title','source')}
                db.execute('insert into probes values(?,?,?)',(report['id'],json.dumps(summary),json.dumps(report)))
                db.execute('delete from probes where rowid not in (select rowid from probes order by rowid desc limit 20)')
                db.execute('delete from probe_reviews where probe not in (select id from probes)')
                return report
        except ValueError as exc:
            raise HTTPException(400,str(exc)) from exc

    @api.get('/api/probe/{key}')
    def read(key:str):
        with connect() as db:
            row=db.execute('select payload from probes where id=?',(key,)).fetchone()
        if not row:
            raise HTTPException(404,'没有这份调查记录，请刷新。')
        return json.loads(row[0])

    import casebook
    casebook.install(api,connect)
    import followup
    followup.install(api,connect)
    import advisor
    advisor.install(api, read)
