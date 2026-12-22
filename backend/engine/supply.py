"""Business imports. A snapshot is immutable. Only canonical fields are persisted."""
import csv,hashlib,io,json,os,re,threading,zipfile
from datetime import date,datetime,timedelta
from pathlib import Path
from fastapi import Form,UploadFile,HTTPException,Response

from warehouse import TABLES,conn,put
from office import cents

FIELDS={k:TABLES[k][1] for k in ('orders','stock','offers')}
TITLES={'orders':'订单','stock':'库存','offers':'报价'}
ALIASES={
 '订单号':'订单编号 子订单号 子订单编号 订单行号 订单ID order_id',
 '付款日期':'付款时间 支付时间 成交日期 支付日期 日期 day',
 '平台':'渠道 销售渠道 电商平台 platform','仓库':'仓库名称 发货仓 wh',
 'SKU':'商品编码 商家编码 商家SKU 商品SKU SKU编码 货号 sku_id',
 '件数':'购买数量 商品数量 销量 数量 qty','实付':'实付金额 买家实付 订单实付 paid',
 '退款':'退款金额 成功退款金额 refund','销货成本':'商品成本 销售成本 成本 cost',
 '平台费':'佣金 平台佣金 fee','履约费':'发货运费 物流费 运费 ship',
 '商品':'商品名称 品名 产品名称 name','现存':'实际库存 现有库存 账面库存 库存数量 total',
 '锁定':'锁定库存 已锁定 占用库存 locked','交期内在途':'在途 在途库存 在途数量 transit',
 '供应商':'供应商名称 供货商 vendor','单价':'采购单价 含税单价 报价 price',
 '起订量':'最小起订量 起购量 MOQ','整单运费':'运费 配送费 freight','交期天数':'交期 交货天数 到货天数 lead'}
LIMIT=50000
def norm(s):
    return re.sub(r'\s+|[（(](元|件|天)[）)]','',str(s)).casefold()

def workbook(sample=False):
    from openpyxl import Workbook
    wb=Workbook()
    wb.remove(wb.active)
    for k,cols in FIELDS.items():
        ws=wb.create_sheet(TITLES[k]);ws.append(cols);ws.freeze_panes='A2'
        for c in ws[1]:ws.column_dimensions[c.column_letter].width=19
        if not sample:continue
        if k=='orders':
            for i in range(35):
                for s,qty in [('TEA01',9),('CUP02',4)]:
                    ws.append([f'D{i}-{s}',str(date(2026,11,30)-timedelta(days=i)),'天猫','苏州仓',s,qty,qty*26,0,qty*11,2,5])
        if k=='stock':
            ws.append(['TEA01','茉莉茶礼盒',25,5,10]);ws.append(['CUP02','焖茶杯',15,2,5])
        if k=='offers':
            ws.append(['TEA01','示范供应商甲',11,10,35,4]);ws.append(['TEA01','示范供应商乙',10,20,50,7])
            ws.append(['CUP02','示范供应商乙',18,5,20,6])
    b=io.BytesIO();wb.save(b);return b.getvalue()

def decode(files):
    from openpyxl import load_workbook
    tabs={}
    if len(files) not in (1,3) or not all(name.lower().endswith('.csv' if len(files)==3 else '.xlsx') for name,_ in files):raise ValueError('需要一个 XLSX 工作簿或三个 CSV 文件')
    for name,raw in files:
        if name.lower().endswith('.xlsx'):
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if sum(i.file_size for i in z.infolist())>70000000:raise ValueError('工作簿展开后超过 70 MB')
            wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=False,keep_links=False)
            try:
                for ws in wb:
                    if ws.title in tabs:raise ValueError('工作表重名，请分别命名')
                    if ws.max_column and ws.max_column>100:raise ValueError('每张表最多 100 列')
                    tabs[ws.title]=list_rows(ws.values)
            finally:wb.close()
        elif name.lower().endswith('.csv'):
            try:text=raw.decode('utf-8-sig')
            except UnicodeDecodeError:text=raw.decode('gb18030')
            if Path(name).stem in tabs:raise ValueError("CSV 文件请分别命名")
            tabs[Path(name).stem]=list_rows(csv.reader(io.StringIO(text)))
        else:raise ValueError('请选择一份 XLSX 或三份 CSV')
    return tabs

def list_rows(values):
    data=[]
    for row in values:
        if len(row)>100 or len(data)>LIMIT:raise ValueError('单表最多 5 万行、100 列')
        data.append(row)
    return data

def clean(val):
    if val is None:raise ValueError('不能为空')
    s=str(val).strip()
    if not s or len(s)>120 or s[0] in '=+-@' or '\x00' in s:raise ValueError('为空、过长或含公式，请粘贴为值')
    return s
def parse(c,v):
    s=clean(v)
    if c=='付款日期':
        m=re.fullmatch(r'(20\d\d)[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T]\d\d?:\d\d(?::\d\d(?:\.\d+)?)?)?',s)
        if not m:raise ValueError('请使用 YYYY-MM-DD')
        try:return date(*map(int,m.groups())).isoformat()
        except ValueError:raise ValueError('日期无效')
    if c in ('现存','锁定','交期内在途','件数','起订量','交期天数'):
        if not re.fullmatch(r'\d{1,7}',s) or (not int(s) and c in ('件数','起订量','交期天数')):raise ValueError('请检查数量或天数')
        return int(s)
    if c in ('实付','退款','销货成本','平台费','履约费','单价','整单运费'):
        if not re.fullmatch(r'[¥￥]?(?:\d{1,9}|\d{1,3}(?:,\d{3}){1,2})(?:\.\d{1,2})?',s):raise ValueError('请填非负人民币金额，最多两位小数')
        n=cents(s.lstrip('¥￥').replace(',',''))
        if c=='单价' and n==0:raise ValueError('单价应大于零')
        return n
    if c in ('订单号','SKU') and isinstance(v,(float,int)) and len(s)>15:raise ValueError('长编号请在源文件中以文本保存')
    return s

def normalize(tabs):
    result={};mapping={}
    for title,rows in tabs.items():
        if not rows:continue
        header=[norm(v) for v in rows[0]]
        def match(c):return [i for i,v in enumerate(header) if v in {norm(x) for x in [c,*ALIASES[c].split()]}]
        k=max(FIELDS,key=lambda t:sum(bool(match(c)) for c in FIELDS[t])/len(FIELDS[t]))
        if sum(bool(match(c)) for c in FIELDS[k])<2:continue
        if k in result:raise ValueError('多份'+TITLES[k]+'表，请合并后再导入')
        cols=FIELDS[k];idx=[]
        for c in cols:
            hits=match(c)
            if len(hits)!=1:raise ValueError(f'{title} · {c} 列缺失或有歧义，请按模板改名')
            idx.append(hits[0])
        mapping[k]=[str(rows[0][i])+' → '+c for i,c in zip(idx,cols)]
        group=result[k]={}
        for n,row in enumerate(rows[1:],2):
            if not any(str(v or '').strip() or v==0 for v in row):continue
            try:
                out=[]
                for c,i in zip(cols,idx):out.append(parse(c,row[i] if i<len(row) else None))
                c={'stock':'锁定','orders':'退款','offers':'供应商'}[k]
                key=tuple(out[:2]) if k=='offers' else out[0]
                if key in group:raise ValueError('订单行号、库存 SKU 或 SKU 与供应商组合重复')
                if k=='orders' and out[7]>out[6]:raise ValueError('退款超过实付')
                if k=='stock' and out[3]>out[2]:raise ValueError('锁定大于现存')
                group[key]=out
            except ValueError as e:raise ValueError(f'{title} 第 {n} 行 · {c} · {e}') from e
    for k in FIELDS:
        if not result.get(k):raise ValueError('缺少有效的'+TITLES[k]+'表，请下载模板核对')
    return result,mapping

def ingest(path,tabs,name,parent='',confirm=''):
    tables,mapping=normalize(tabs)
    orders,stock,quotes=[tables[k] for k in FIELDS]
    added=len(orders);changed=same=0
    with conn(path) as db:
        if parent:
            if not ready(db,parent):raise ValueError('增量基准批次不存在')
            prior={r[1]:list(r[1:]) for r in db.execute('select * from uploads where batch=?',(parent,))}
            same=sum(prior.get(i)==r for i,r in orders.items())
            changed=sum(i in prior for i in orders)-same
            added-=changed+same
            conflicts=[i for i in orders if i in prior and (orders[i][2],orders[i][4])!=(prior[i][2],prior[i][4])]
            if conflicts:raise ValueError("订单行号关联的平台或 SKU 发生变化，请核对 "+conflicts[0])
            prior.update(orders);orders=prior
        if len(orders)>200000:raise ValueError('合并后超过 20 万订单行，请按时间段拆分')
        days=[r[1] for r in orders.values()]
        start,end=min(days),max(days)
        need={r[4] for r in orders.values() if not r[7] and r[1]>=str(date.fromisoformat(end)-timedelta(days=27))}
        if not need:raise ValueError('近 28 天没有可用于预测的未退款订单')
        for kind,missing in [('库存',need-stock.keys()),('报价',need-{x[0] for x in quotes})]:
            if missing:raise ValueError(f'{kind}缺少 {len(missing)} 个近期销售 SKU，例如 '+ '、'.join(sorted(missing)[:5]))
        digest=hashlib.sha256()
        for group in (orders,stock,quotes):
            for k in sorted(group):digest.update(json.dumps(group[k],ensure_ascii=False).encode()+b'\n')
        uid='s5_'+digest.hexdigest()[:24]
        report=dict(id=uid,name=name[:80],parent=parent,first=start,last=end,orders=len(orders),stock=len(stock),offers=len(quotes),added=added,changed=changed,same=same,mapping=mapping)
        if start>str(date.fromisoformat(end)-timedelta(days=27)):report['warning']='订单覆盖不足 28 天，缺失日期按零销量计算，建议补齐后再决策。'
        if confirm and confirm not in (uid,'watch'):raise ValueError('预检后数据发生变化，请重新预检')
        if confirm:db.execute('begin immediate')
        report['duplicate']=ready(db,uid)
        if confirm and not report['duplicate']:
            db.execute('insert into sources values(?,?,?,?,?)',(uid,'联动 · '+name[:64]+' · '+uid[-6:],len(orders),start,end))
            for key,group in [('uploads',orders),('s5_stock',stock),('s5_quotes',quotes)]:
                put(db,key,[[uid,*r] for r in group.values()])
            db.execute('insert into s5_batches values(?,?,?)',(uid,datetime.now().isoformat(timespec='seconds'),json.dumps(report,ensure_ascii=False)))
        return report

def ready(db,uid):
    return bool(db.execute('select 1 from s5_batches where batch=?',(uid,)).fetchone())


def mysql_source():
    import pymysql,ssl
    host=os.getenv('PILOT_MYSQL_HOST','')
    if not host:raise ValueError('请按 5.0 说明配置 MySQL')
    args={}
    try:
        if host not in ('localhost','127.0.0.1','::1'):
            args['ssl']=ssl.create_default_context(cafile=os.getenv('PILOT_MYSQL_CA') or None)
        db=pymysql.connect(host=host,port=int(os.getenv('PILOT_MYSQL_PORT','3306')),
            user=os.environ['PILOT_MYSQL_USER'],password=os.environ['PILOT_MYSQL_PASSWORD'],
            database=os.environ['PILOT_MYSQL_DATABASE'],connect_timeout=5,read_timeout=20,
            local_infile=False,cursorclass=pymysql.cursors.SSCursor,**args)
        with db,db.cursor() as cur:
            if args and not isinstance(db._sock,ssl.SSLSocket):raise ValueError("TLS")
            cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            cur.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY')
            tables={}
            for k,cols in FIELDS.items():
                cur.execute('SELECT '+','.join(cols)+' FROM pilot_'+k+' LIMIT 50001')
                tables[k]=[cols,*cur.fetchall()]
                if len(tables[k])>LIMIT+1:raise ValueError('视图超过 5 万行')
            db.rollback()
            return tables
    except Exception:raise ValueError('MySQL 读取失败，请核对连接、证书、只读账号及视图列名，单表最多 5 万行')

def import_files(path,files,parent,confirm):
    if sum(len(f[1]) for f in files)>15000000:raise ValueError('文件合计超过 15 MB')
    try:tabs=decode(files)
    except ValueError:raise
    except Exception:raise ValueError('文件解析失败，请核对编码及 XLSX 格式')
    return ingest(path,tabs,Path(files[0][0]).stem,parent,confirm)

def install(api,path,ensure):
    folder=Path(path).parent/'inbox'
    with conn(path) as db:
        db.executescript("""
        create table if not exists s5_batches(batch text primary key,created text,report text);
        create table if not exists s5_stock(batch,sku,name,total,locked,transit,primary key(batch,sku));
        create table if not exists s5_quotes(batch,sku,vendor,price,moq,freight,lead,primary key(batch,sku,vendor));
        create table if not exists s5_inbox(name text primary key,stamp text,note text);
        create table if not exists s5_prefs(id integer primary key,enabled integer);
        """)
    def enabled():
        with conn(path) as db:return bool(db.execute('select 1 from s5_prefs where id=1 and enabled=1').fetchone())
    @api.get('/v5/template')
    def template(sample:bool=False):
        return Response(workbook(sample),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename=OfficePilot-'+('sample' if sample else 'template')+'.xlsx'})
    @api.get('/api/v5/status')
    def status():
        with conn(path) as db:
            return dict(enabled=enabled(),folder=str(folder.absolute()),mysql=bool(os.getenv('PILOT_MYSQL_HOST')),
                logs=db.execute('select name,note from s5_inbox order by rowid desc limit 5').fetchall(),
                batches=[dict(json.loads(r),created=d) for d,r in db.execute('select created,report from s5_batches order by rowid desc')])
    @api.post('/api/v5/import')
    def receive(files:list[UploadFile]|None=None,parent:str=Form(''),confirm:str=Form(''),mysql:bool=Form(False)):
        ensure()
        try:
            if confirm=='watch':raise ValueError('请重新预检')
            if mysql:return ingest(path,mysql_source(),'MySQL',parent,confirm)
            if not files or len(files)>3:raise ValueError('请选择一份 XLSX 或三份 CSV')
            return import_files(path,[(f.filename or '',f.file.read(15000001)) for f in files],parent,confirm)
        except ValueError as e:raise HTTPException(400,str(e)[:250])
    @api.post('/api/v5/watch')
    def watch(b:dict):
        if b.get('enabled') is True:folder.mkdir(exist_ok=True)
        with conn(path) as db:db.execute('insert or replace into s5_prefs values(1,?)',(int(b.get('enabled') is True),))
        return status()
    def scan():
        if not enabled() or not folder.is_dir():return
        for f in folder.glob('*.xlsx'):
            if not enabled():break
            if f.name.startswith('~') or f.is_symlink() or not f.is_file():continue
            stat=f.stat();stamp=str((stat.st_size,stat.st_mtime_ns))
            if stat.st_mtime>datetime.now().timestamp()-10:continue
            with conn(path) as db:
                if db.execute('select 1 from s5_inbox where name=? and stamp=?',(f.name,stamp)).fetchone():continue
            ensure()
            try:
                if stat.st_size>15000000:raise ValueError('超过 15 MB')
                r=import_files(path,[(f.name,f.read_bytes())],'','watch')
                note=('已去重' if r['duplicate'] else '已导入')+' · '+r['id'][-6:]
            except ValueError as e:note='失败 · '+str(e)[:160]
            with conn(path) as db:db.execute('insert or replace into s5_inbox values(?,?,?)',(f.name,stamp,note))
    stop=threading.Event()
    def loop():
        while not stop.wait(20):
            try:scan()
            except Exception:
                import logging
                logging.exception('OfficePilot inbox scan failed')
    api.state.scan5=scan
    threading.Thread(target=loop,daemon=True,name='OfficeInbox').start()


