"""Local operations API, model receipts and replay log."""
from fastapi import HTTPException,UploadFile
from fastapi.responses import Response
import json,os,time,uuid,httpx,csv,io,sqlite3,math
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from warehouse import conn,seed,upload,browse,TABLES,HEAD
from team import Request,run
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

def now():return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
path=None
def rates(model):
    with conn(path) as db:
        row=db.execute("select a,b from prices where model=?",(model,)).fetchone()
    if row:return list(row)
    return [os.getenv(k,"") for k in ("INPUT_PER_M","OUTPUT_PER_M")]
def deepseek(url):
    return url in ("https://api.deepseek.com/chat/completions","https://api.deepseek.com/v1/chat/completions")

def connection_error(exc):
    if isinstance(exc,httpx.HTTPStatusError):
        status=exc.response.status_code
        reason={400:"请求参数有误，请核对模型名和接口格式",401:"服务商未接受密钥，请核对密钥是否完整、有效",402:"可用余额不足，请检查服务商平台余额",403:"当前账号或密钥无权访问此接口",404:"接口或模型不存在，请核对地址和模型名",422:"请求参数不符合模型要求",429:"请求频率或额度受限，请稍后再试",500:"模型服务出现内部错误",503:"模型服务繁忙，请稍后重试"}.get(status,"服务商未接受请求，请核对接口配置")
        return f"HTTP {status} · {reason}"
    if isinstance(exc,httpx.TimeoutException):return "模型接口响应超时，请稍后重试"
    if isinstance(exc,httpx.ProxyError):return "代理连接失败，请检查系统代理设置"
    if isinstance(exc,httpx.ConnectError):
        if "CERTIFICATE_VERIFY_FAILED" in str(exc):return "证书验证失败，请检查系统时间和受信任证书"
        return "无法连接模型服务器，请检查网络、DNS 或代理"
    if isinstance(exc,httpx.RequestError):return "网络请求中断，请检查网络后重试"
    if isinstance(exc,(ValueError,KeyError,IndexError,TypeError,AttributeError)):
        return "未收到有效的聊天回复，请检查接口是否兼容 Chat Completions"
    return "本机请求异常（"+type(exc).__name__+"），请检查运行环境"

def call(role,url,**kw):
    start=time.monotonic();model=kw["json"]["model"]
    ok=0;usage={}
    try:
        if deepseek(url) and model=="deepseek-flash":
            kw["json"]={**kw["json"],"thinking":{"type":"disabled"}}
            if role=="连接测试":kw["json"]["max_tokens"]=8
        reply=httpx.post(url,**kw);reply.raise_for_status()
        data=reply.json()
        usage=data.get("usage") or {}
        ok=int(bool(data.get("choices")))
        return reply
    finally:
        try:
            a,b=rates(model)
            x,y=usage.get("prompt_tokens"),usage.get("completion_tokens")
            fee=(x*float(a)+y*float(b))/1e6 if x!=None and y!=None and str(a) and str(b) else None
            with conn(path) as db:
                db.execute("insert into usage values(?,?,?,?,?,?,?,?,?)",(now(),role,model,x,y,usage.get("total_tokens",x+y if x!=None and y!=None else None),fee,round((time.monotonic()-start)*1000),ok))
        except Exception:pass
def output(name,rows):
    buf=io.StringIO();w=csv.writer(buf)
    for row in rows:w.writerow(["'"+x if isinstance(x,str) and x.strip().startswith(("=","+","-","@")) else x for x in row])
    return Response(buf.getvalue().encode("utf-8-sig"),media_type="text/csv",headers={"Content-Disposition":f'attachment; filename="{name}.csv"'})
from threading import Lock
_ready_path=None
_seed_lock=Lock()
def ensure_data():
    global _ready_path
    with _seed_lock:
        if _ready_path!=path:
            seed(path)
            _ready_path=path

def install(a):
    global path
    path=a.DATA/"operations.db";api=a.app;pool=ThreadPoolExecutor(2)
    with conn(path) as db:
        db.executescript("""
        create table if not exists runs(id primary key,created,req,status,result,note);
        create table if not exists events(id,at,role,tool,state,detail,ms);
        create index if not exists event_ids on events(id);
        create table if not exists usage(at,role,model,input,output,total,fee,ms,ok);
        create table if not exists prices(model primary key,a,b);
        update runs set status='已中断',note='进程退出，请重新运行' where status='运行中';
        """)
    def execute(i,req):
        def emit(*event):
            with conn(path) as db:db.execute("insert into events values(?,?,?,?,?,?,?)",(i,now(),*event))
        def ask(role,msg,text,schema):
            try:
                response=call(role,os.environ["MODEL_URL"],headers={"Authorization":"Bearer "+os.environ["MODEL_KEY"]},json=dict(model=os.environ["MODEL_NAME"],messages=[dict(role="system",content=msg),dict(role="user",content=text)]),timeout=15)
                out=schema.model_validate_json(response.json()["choices"][0]["message"]["content"])
                emit(role,"model","已验证","结构校验通过",0)
                return out
            except Exception:
                emit(role,"fallback","降级","接口或格式异常，改用本地策略",0)
        try:
            res=run(path,req,emit,ask)
            status="待复核";note=""
        except Exception as e:
            status="失败";res=None;note=str(e) if isinstance(e,ValueError) else "流程执行异常，请核对数据后重试"
            emit("Supervisor","stop","失败",note,0)
        with conn(path) as db:db.execute("update runs set status=?,result=?,note=? where id=?",(status,json.dumps(res,ensure_ascii=False),note,i))
    @api.get("/api/v4")
    def init():
        ensure_data()
        with conn(path) as db:
            tables=[dict(key=k,title=v[0],n=db.execute(f"select count(*) from {k}").fetchone()[0]) for k,v in TABLES.items()]
            batches=db.execute("select * from sources order by rowid desc").fetchall()
            recent=[dict(id=i,created=d,req=json.loads(q),status=st) for i,d,q,st in db.execute("select id,created,req,status from runs order by rowid desc limit 100")]
            amounts=db.execute("select substr(day,1,7),sum(paid-refund-cost-fee-ship),sum(paid-refund) from orders group by 1 order by 1").fetchall()
            extra=[db.execute("select count(*) from orders where refund>0").fetchone()[0],db.execute("select count(distinct vendor) from offers").fetchone()[0]]
        return dict(tables=tables,batches=batches,recent=recent,months=amounts,extra=extra)
    @api.get("/api/v4/table")
    def paged(k:str="orders",source:str="demo",q:str="",page:int=0):
        ensure_data()
        try:
            with conn(path) as db:return browse(db,k,source,q[:80],min(1000000,page))
        except ValueError as e:raise HTTPException(400,str(e))
    @api.get("/v4/template")
    def template():
        return output("orders",[HEAD,["TEST001","2026-10-20","天猫","南京仓","P001",2,120,0,60,5,4],["TEST002","2026-11-20","京东","苏州仓","P002",1,80,10,42,4,6]])
    @api.post("/api/v4/import")
    def load(file:UploadFile):
        ensure_data()
        try:
            with conn(path) as db:return dict(id=upload(db,file.filename,file.file.read(15000001)))
        except sqlite3.IntegrityError:raise HTTPException(400,"同一文件订单号重复，已回滚")
        except (ValueError,csv.Error):raise HTTPException(400,"请核对 UTF-8 格式、模板列名、日期、件数及金额。仅支持 15 MB 内的订单 CSV")
    @api.post("/api/v4/start")
    def start(req:Request):
        ensure_data()
        if req.kind=="buy" and req.source!="demo":
            from supply import ready
            with conn(path) as db:
                if not ready(db,req.source):raise HTTPException(400,"采购需要关联订单、库存和报价")
        if req.smart and not a.model:raise HTTPException(400,"请先连接模型")
        i=uuid.uuid4().hex
        with conn(path) as db:db.execute("insert into runs values(?,?,?,'运行中','null','')",(i,now(),req.model_dump_json()))
        pool.submit(execute,i,req.model_dump())
        return dict(id=i)
    @api.get("/api/v4/run/{i}")
    def detail(i:str):
        with conn(path) as db:
            row=db.execute("select created,req,status,result,note from runs where id=?",(i,)).fetchone()
            if not row:raise HTTPException(404,"记录不存在")
            logs=db.execute("select at,role,tool,state,detail,ms from events where id=? order by rowid",(i,)).fetchall()
        d,q,st,res,note=row
        return dict(id=i,created=d,req=json.loads(q),status=st,result=json.loads(res),note=note,logs=logs)
    def run_decision(i,params):
        ensure_data()
        with conn(path) as db:
            row=db.execute("select status from runs where id=?",(i,)).fetchone()
            if not row:
                db.execute("insert into runs values(?,?,?,'运行中','null','')",(i,now(),json.dumps(params,ensure_ascii=False)))
            elif row[0]=="已中断":
                db.execute("delete from events where id=?",(i,))
                db.execute("update runs set status='运行中',note='' where id=?",(i,))
            else:return detail(i)
        execute(i,params)
        return detail(i)
    a.run_decision=run_decision
    @api.post("/api/v4/review/{i}")
    def review(i:str,b:dict):
        st="已通过" if b.get("approve") is True else "已退回"
        note=str(b.get("note","")).strip()[:200]
        if st=="已退回" and not note:raise HTTPException(400,"请填写退回原因")
        with conn(path) as db:
            if not db.execute("update runs set status=?,note=? where id=? and status='待复核'",(st,note,i)).rowcount:raise HTTPException(409,"已处理或尚未完成")
            db.execute("insert into events values(?,?,?,?,?,?,?)",(i,now(),"人工","review",st,note,0))
        return detail(i)
    @api.get("/v4/export/{i}")
    def export(i:str):
        j=detail(i);r=j["result"]
        if not r:raise HTTPException(409,"暂无结果")
        money=lambda x:Decimal(x)/100
        if j["req"]["kind"]=="buy":
            rows=[["审批","处理","SKU","商品","缺口","供应商","采购量","单价元","运费元","交期天","金额元"]]
            for x in r["chosen"]:rows.append([j["status"],"建议",x["sku"],x["name"],x["gap"],x["vendor"],x["qty"],money(x["unit"]),money(x["fee"]),x["lead"],money(x["total"])])
            for x in r["held"]:rows.append([j["status"],x["why"],x["sku"],x["name"],x["gap"],"","","","","",""])
        else:
            rows=[["审批","基期","本期","平台","实付贡献","退款贡献","成本贡献","平台费贡献","履约费贡献","贡献利润变化（元）"]]
            for x in r["rows"]:rows.append([j["status"],j["req"]["prior"],j["req"]["month"],x["name"],*map(money,x["impact"]),money(x["total"])])
        return output("OfficePilot-"+i[:8],rows)
    @api.get("/api/v4/usage")
    def usage():
        name=os.getenv("MODEL_NAME","")
        with conn(path) as db:
            logs=db.execute("select * from usage order by rowid desc limit 100").fetchall()
            totals=db.execute("select count(*),sum(total),sum(fee),count(fee),count(total),sum(ok) from usage").fetchone()
        return dict(model=name,prices=rates(name),logs=logs,totals=totals)
    @api.post("/api/v4/prices")
    def price(b:dict):
        name=os.getenv("MODEL_NAME","")
        try:
            vals=[float(b[k]) for k in ("input","output")]
            if not name or not all(0<=v<=1e7 for v in vals):raise ValueError()
        except Exception:raise HTTPException(400,"请连接模型并填写两项非负单价")
        with conn(path) as db:db.execute("insert or replace into prices values(?,?,?)",(name,*vals))
        return usage()

