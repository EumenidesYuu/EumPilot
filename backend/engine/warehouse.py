"""Indexed six-month teaching dataset. Integer fen, one line per paid order."""
from datetime import date,timedelta
from collections import Counter
import sqlite3,random,calendar,math,csv,io,re
from decimal import Decimal
from contextlib import contextmanager
from office import cents
HEAD="订单号 付款日期 平台 仓库 SKU 件数 实付 退款 销货成本 平台费 履约费".split()
TABLES={
 "orders":("订单",HEAD),
 "stock":("库存","SKU 商品 现存 锁定 交期内在途".split()),
 "offers":("报价","SKU 供应商 单价 起订量 整单运费 交期天数".split()),
 "purchases":("采购记录","采购单 SKU 供应商 件数 到货日期 延误天数".split()),
 "movement":("出入库","来源单号 日期 SKU 类型 数量".split()),
 "reviews":("评价","订单号 星级 评价".split()),
 "customers":("客户","客户编号 区域 客户类型".split()),
 "ledger":("资金流水","订单号 类别 金额".split())}
MONEY={"单价","整单运费","实付","退款","销货成本","平台费","履约费","金额"}
@contextmanager
def conn(path):
    db=sqlite3.connect(path,timeout=30)
    try:
        with db:yield db
    finally:db.close()
def put(db,name,rows):
    for i in range(0,len(rows),1000):
        db.executemany("insert into "+name+" values("+",".join("?"*len(rows[0]))+")",rows[i:i+1000])
def seed(path):
    with conn(path) as db:
        db.execute("pragma journal_mode=WAL")
        db.execute("begin immediate")
        if db.execute("select 1 from sqlite_master where name='ready'").fetchone():return
        for name,cols in dict(orders="id text primary key,day,platform,wh,sku,qty,paid,refund,cost,fee,ship,customer",stock="sku primary key,name,total,locked,transit",offers="sku,vendor,price,moq,freight,lead",purchases="id primary key,sku,vendor,qty,day,delay",movement="ref,day,sku,kind,qty",reviews="id,stars,remark",customers="id primary key,region,kind",ledger="id,kind,amount",uploads="batch,id,day,platform,wh,sku,qty,paid,refund,cost,fee,ship,primary key(batch,id)",sources="id primary key,name,n,first,last").items():
            db.execute(f"create table {name}({cols})")
        r=random.Random(20261130);pick=r.choice
        days=[(date(2026,6,1)+timedelta(days=i)).isoformat() for i in range(183)]
        names="瓦楞纸箱 热敏标签纸 封箱胶带 牛皮纸袋 气泡袋 快递袋 复印纸 档案盒 文件夹 标签贴".split()
        vendors=[town+brand+"包装" for town in ["宁城","云杭","苏南","沪东","锡北"] for brand in "禾川 蓝屿 青谷 栖木 远舟 明桥 白鹭 纸源 晨丰 瑞嘉".split()]
        catalog={};offers=[];purchases=[];movement=[];orders=[];ledger=[];stock=[];sold=Counter();recent=Counter()
        clients=[(f"C{i:05}",pick(["江浙沪","华北","华南","西南","华中"]),pick(["零售","零售","企业"])) for i in range(2000)]
        put(db,"customers",clients)
        for j in range(1000):
            sku=f"OP{j+1:04}";price=r.randint(15,145)*100-10
            catalog[sku]=(names[j%10]+f" {['白色','原色','灰色','蓝色','本色'][j//10%5]} {j//50+1}号",price)
            for v in r.sample(vendors,3):
                offers.append([sku,v,price*r.randint(49,68)//100,pick([2,5,10,20]),pick([0,600,1200,2000]),r.randint(1,7)])
        for i in range(3000):
            s,v,*_=offers[i];num=r.randint(15,160);day=pick(days);ref=f"CG{i+1:05}"
            purchases.append([ref,s,v,num,day,pick([0]*8+[1,2])])
            movement.append([ref,day,s,"采购入库",num])
        keys=list(catalog);platforms=["天猫","京东","抖音","拼多多","1688"]
        returned=set(r.sample(range(30000),1500))
        for i in range(30000):
            day=pick(days);channel=pick(platforms);nov=day.startswith("2026-11")
            s=pick(keys[:85] if r.random()<.65 else keys)
            qty=r.randint(3,9) if channel=="1688" else r.randint(1,5)
            price=catalog[s][1];gross=price*qty
            paid=gross*(r.randint(66,82) if nov and channel in ("天猫","抖音") else r.randint(88,100))//100
            refund=paid if i in returned else 0
            cost=0 if refund else gross*(65 if nov else 59)//100
            fee=(paid-refund)*[32,30,45,16,12][platforms.index(channel)]//1000
            freight=pick([460,600,840,1120])+(180 if nov else 0)
            wh=pick(["南京仓","苏州仓","杭州仓"]);oid=f"DS{day[2:].replace('-','')}{i+1:06}"
            orders.append([oid,day,channel,wh,s,qty,paid,refund,cost,fee,freight,pick(clients)[0]])
            movement.append([oid,day,s,"销售出库",-qty])
            ledger.extend([[oid,"销售收款",paid],[oid,"平台扣费",-fee],[oid,"履约支出",-freight]])
            if refund:
                movement.append([oid,day,s,"退货入库",qty]);ledger.append([oid,"退款",-refund])
            elif day>="2026-11-03":
                sold[s]+=qty
                if day>="2026-11-24":recent[s]+=qty
        # Represent multi-bin shipments as separate picks; totals are unchanged.
        for row in list(movement):
            if len(movement)>=50000:break
            if row[4]<-1:
                row[4]+=1;movement.append([*row[:4],-1])
        reviews=[]
        for o in r.sample(orders,5000):
            stars=pick([1,2,3] if o[7] else [3,4,5,5,5])
            reviews.append([o[0],stars,pick(["尺寸不符","包装破损","到货晚"]) if stars<4 else pick(["包装完好","发货快","规格准确","已回购"])])
        for s,(name,price) in catalog.items():
            base=(sold[s]+recent[s]*4)/56
            locked=r.randint(0,4)
            stock.append([s,name,locked+int(base*r.uniform(0,21)),locked,pick([0,0,0,5,10])])
        # Keep a nonnegative opening balance consistent with the closing snapshot.
        net=Counter()
        for ref,day,s,kind,qty in movement:net[s]+=qty
        for row in stock:
            row[2]=max(row[2],net[row[0]])
        for name,rows in dict(orders=orders,stock=stock,offers=offers,purchases=purchases,movement=movement,reviews=reviews,ledger=ledger).items():put(db,name,rows)
        db.execute("create index dates on orders(day,platform,sku)")
        db.execute("create index up_dates on uploads(batch,day)")
        db.execute("create index quotes on offers(sku)")
        db.execute("create table ready(version)")
        db.execute("insert into ready values(1)")
def upload(db,filename,raw):
    import hashlib
    if not filename.lower().endswith(".csv") or len(raw)>15000000:raise ValueError("请选择 15 MB 内的 CSV 文件")
    uid=hashlib.sha256(raw).hexdigest()[:20]
    if db.execute("select 1 from sources where id=?",(uid,)).fetchone():return uid
    reader=csv.reader(io.StringIO(raw.decode("utf-8-sig")))
    if next(reader,[])!=HEAD:raise ValueError("请使用订单模板，保持字段顺序")
    batch=[];n=0
    for line,row in enumerate(reader,2):
        if not row:continue
        try:
            if len(row)!=11 or any(not v.strip() or len(v)>100 or v.strip()[0] in "=+-@" for v in row):raise ValueError()
            oid,day,platform,wh,s,q,*amounts=map(str.strip,row)
            parsed=date.fromisoformat(day)
            if not 2000<=parsed.year<=2100 or not re.fullmatch(r"[1-9]\d{0,6}",q):raise ValueError()
            values=[cents(v) for v in amounts]
            if values[1]>values[0]:raise ValueError()
            batch.append([uid,oid,parsed.isoformat(),platform,wh,s,int(q),*values]);n+=1
        except (ValueError,TypeError):raise ValueError(f"第 {line} 行字段不合法，核对件数、退款及日期")
        if len(batch)==1000:put(db,"uploads",batch);batch=[]
    if not n:raise ValueError("没有订单")
    if batch:put(db,"uploads",batch)
    db.execute("insert into sources select ?,?,?,min(day),max(day) from uploads where batch=?",(uid,filename[:120],n,uid))
    return uid
def table(k,source):
    if source!="demo":
        if k in ("stock","offers") and source.startswith("s5_"):
            return ("s5_stock" if k=="stock" else "s5_quotes"),"batch=?",[source]
        if k!="orders":raise ValueError("导入批次仅支持订单")
        return "uploads", "batch=?", [source]
    if k not in TABLES:raise ValueError("未知数据表")
    return k,"1",[]
def browse(db,k,source,q,page):
    name,where,args=table(k,source)
    title,cols=TABLES[k]
    fields=[v[1] for v in db.execute("pragma table_info("+name+")") if v[1]!="batch"]
    if name=="orders":cols=cols+["客户编号"]
    if q:
        where+=" and ("+" or ".join(f"instr({x},?)" for x in fields)+")"
        args+=[q]*len(fields)
    n=db.execute(f"select count(*) from {name} where {where}",args).fetchone()[0]
    rows=db.execute("select "+",".join(fields)+f" from {name} where {where} order by rowid limit 30 offset ?",args+[max(0,page)*30]).fetchall()
    return dict(cols=cols,n=n,rows=[[f"{Decimal(v)/100:.2f}" if c in MONEY else v for c,v in zip(cols,r)] for r in rows])

