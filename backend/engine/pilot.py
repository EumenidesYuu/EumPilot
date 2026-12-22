"""OfficePilot coordinator. Whitelisted planning, persisted steps, local inbox."""
from pathlib import Path
from datetime import datetime
import io,json,os,time,uuid,re,threading,hashlib,sqlite3
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException,UploadFile,Form
from fastapi.responses import Response
import httpx
import dispatch,recovery
import office,mvp,sku,commerce
from pydantic import BaseModel,Field,ConfigDict
from typing import Literal
TOOLS=dict(sales="compare_sales + totals",stock="stock_alert",recon="reconcile",sku="match_sku",expense="audit_expenses",debt="receivables")
LABELS=dict(stock="库存表",recon="ERP订单",bill="平台流水",sales="销售周报",sku="平台商品",master="SKU主档",expense="报销单",debt="应收账款")
PAIR={"recon":"bill","sku":"master"}
PAT=dict(stock="库存|补货|缺货",sales="销售|业绩|环比",recon="对账|核账|核对.*账|结算|流水",sku="sku|商品匹配|匹配商品|商品映射|商品对齐",expense="报销|发票",debt="应收|催款|逾期")
class Step(BaseModel):
    model_config=ConfigDict(extra="forbid")
    kind:Literal["sales","stock","recon","sku","expense","debt"]
    limit:int|None=Field(None,ge=0,le=999999999,strict=True)
class Plan(BaseModel):
    steps:list[Step]=Field(min_length=1,max_length=6)
def plan(a,text,smart):
    steps=[];mode="本地规划"
    if smart and a.model:
        try:
            msg="只返回 JSON "+'{"steps":[{"kind":"stock","limit":3}]}。按用户请求选择一个或多个流程。库存 stock 安全天数、对账 recon 容差分、销售 sales 降幅百分数、商品匹配 sku 相似度百分数、报销 expense 单笔元、应收 debt 逾期天数。未指定的阈值填null。经营总览选销售、库存和对账。不支持的任务返回空数组。'
            import ops
            resp=ops.call("计划",os.environ["MODEL_URL"],headers={"Authorization":"Bearer "+os.environ["MODEL_KEY"]},json=dict(model=os.environ["MODEL_NAME"],messages=[dict(role="system",content=msg),dict(role="user",content=text)]),timeout=18)
            resp.raise_for_status()
            steps=Plan.model_validate_json(resp.json()["choices"][0]["message"]["content"]).steps
            mode="模型规划 · 结构校验通过"
        except Exception:mode="模型不可用或格式异常 · 已回退本地规划"
    if not steps:
        keys=[k for k,r in PAT.items() if re.search(r,text,re.I)]
        if re.search("经营|业务总览|全流程",text):keys=list(dict.fromkeys(["sales","stock","recon"]+keys))
        for k in keys:
            unit=office.SCHEMAS[k]["unit"]
            clause=next((part for part in re.split("[，,；。]",text) if re.search(PAT[k],part,re.I)),text)
            match=re.search(r"(?<![\d.])(\d{1,9})\s*"+unit,clause)
            steps.append(Step(kind=k,limit=int(match[1]) if match else None))
    if not steps:raise ValueError("想核查哪些数据？请说明库存、销售、对账或商品匹配等任务。")
    values={s.kind:s.limit if s.limit is not None else office.SCHEMAS[s.kind]["limit"] for s in steps}
    return dict(mode=mode,limits=values)
def demo(k):
    if k=="master":return [sku.MASTER,*sku.CATALOG]
    if k=="sku":return [sku.RULE["cols"],*sku.EXAMPLE]
    return office.sample(k)
def workbook():
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill
    book=Workbook();book.remove(book.active)
    for k,label in LABELS.items():
        ws=book.create_sheet(label)
        for row in demo(k):ws.append(row)
        for col in ws.columns:
            col[0].font=Font(bold=True,color="FFFFFF")
            col[0].fill=PatternFill("solid",fgColor="165349")
            ws.column_dimensions[col[0].column_letter].width=24
        ws.freeze_panes="B2"
    buf=io.BytesIO();book.save(buf);return buf.getvalue()
def payload(k,limit,source,content,instruction):
    def read(key):
        label=LABELS[key]
        if content is None:table=demo(key)
        else:
            pages,table=office.sheet(source,content)
            if source.lower().endswith(".xlsx"):
                if label not in pages and (len(pages)>1 or k in PAIR):raise ValueError("缺少工作表「"+label+"」")
                if label in pages:
                    idx=pages.index(label)
                    if idx:_,table=office.sheet(source,content,idx)
                else:label=pages[0]
            elif k in PAIR:raise ValueError("双表任务请用 Excel 工作簿")
            else:label="CSV"
        head=table[0]
        fields=sku.MASTER if key=="master" else commerce.BILL["cols"] if key=="bill" else office.SCHEMAS[key]["cols"]
        idx=[head.index(x) if x in head else -1 for x in fields] if key=="master" else office.suggest(key,head)
        for j,x in enumerate(idx):
            if x<0 or head.count(head[x])>1:raise ValueError(label+" 请检查列「"+fields[j]+"」")
        return [[str(row[i]) if i<len(row) else "" for i in idx] for row in table[1:]],[head[i] for i in idx],label
    grid,fields,sheet=read(k)
    b=dict(kind=k,limit=limit,grid=grid,fields=fields,sheet=sheet,source=source,instruction=instruction,asof=datetime.now().date().isoformat())
    if k in PAIR:
        extra,cols,name=read(PAIR[k])
        if k=="sku":b.update(master=extra,masterFields=cols,masterSheet=name)
        else:b.update(bill=extra,billFields=cols,billSheet=name,billSource=source)
    mvp.new_spec(b)
    return b
def now():return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
def install(a):
    app=a.app
    pool=ThreadPoolExecutor(1,thread_name_prefix="pilot")
    inbox=a.DATA/"inbox"
    for k in TOOLS:(inbox/k).mkdir(parents=True,exist_ok=True)
    with a.connect() as db:
        db.execute("create table if not exists pilot_runs(id text primary key, payload text, uniq text unique)")
        db.execute("create table if not exists preferences(k text primary key,v text)")
    def pref(key,default=""):
        with a.connect() as db:
            x=db.execute("select v from preferences where k=?",(key,)).fetchone()
        return x[0] if x else default
    def save(job):
        with a.connect() as db:db.execute("update pilot_runs set payload=? where id=?",(json.dumps(job,ensure_ascii=False),job["id"]))
    def jobs(n=30,ident=None):
        with a.connect() as db:
            rows=db.execute("select payload from pilot_runs where id=?",(ident,)) if ident else db.execute("select payload from pilot_runs order by rowid desc limit ?",(n,))
            return [json.loads(r[0]) for r in rows]
    def get(i):
        rows=jobs(ident=i)
        if not rows:raise HTTPException(404,"未找到计划")
        return rows[0]
    import answers
    answers.install(a,get)
    with a.connect() as db:
        db.execute("create table if not exists pilot_pins(job_id text primary key, label text not null)")
    @app.get("/api/pilot/pins")
    def pins():
        with a.connect() as db:
            return [dict(id=i,name=n) for i,n in db.execute("select job_id,label from pilot_pins join pilot_runs on id=job_id order by pilot_pins.rowid desc")]
    @app.post("/api/pilot/pins/{i}")
    def pin(i:str,b:dict):
        j=get(i)
        label=b.get("name")
        if not j.get("ended") or not isinstance(label,str) or not 1<=len(label.strip())<=40:
            raise HTTPException(400,"请为已结束的计划填写 1 至 40 字名称")
        with a.connect() as db:
            if b.get("remove") is True:
                db.execute("delete from pilot_pins where job_id=?",(i,))
            else:
                db.execute("insert or replace into pilot_pins values(?,?)",(i,label.strip()))
        return pins()
    def execute(job):
        job["status"]="执行中";save(job)
        for index,step in enumerate(job["steps"]):
            if step["state"] in ("已完成","失败"):continue
            step.update(state="执行中",error="",started=now());save(job)
            t=time.monotonic()
            try:
                if "body" not in step:raise ValueError(step["issue"])
                if step["kind"] in dispatch.EXTRA:dispatch.perform(a,step,job["steps"])
                else:
                    with a.connect() as db: prior=db.execute("select status from tasks where id=?",(step["id"],)).fetchone()
                    if prior and prior[0]=="中断":
                        result=a.run(step["id"],None)
                    elif prior:result=mvp.view(a.detail(step["id"]))
                    else:result=a.pilot_submit(step["body"],step["id"])
                    view=result["view"]
                    step.update(state="已完成",summary=view["summary"],flags=sum(bool(x["flag"]) for x in view["rows"]),logs=result["logs"])
            except Exception as e:
                step.update(state="失败",error=str(e) if isinstance(e,ValueError) else str(e.detail) if isinstance(e,HTTPException) else "工具运行异常，请检查任务记录")
            step["ms"]=round((time.monotonic()-t)*1000)
            if job.get("guided") and any(t["state"]=="待执行" for t in job["steps"][index+1:]):
                recovery.pause(job,step,now)
                save(job)
                return
            save(job)
        ok=[x for x in job["steps"] if x["state"]=="已完成"]
        job.update(status="已完成" if len(ok)==len(job["steps"]) else "部分完成" if ok else "失败",ended=now(),summary=f"已生成 {len(ok)} / {len(job['steps'])} 份报告，共 {sum(x['flags'] for x in ok)} 条待核查。"+("未完成的流程未计入汇总。" if len(ok)<len(job["steps"]) else "请逐份审批。"))
        if job.get("combined"):
            job["summary"]=f"已完成 {len(ok)} / {len(job['steps'])} 项。"+(" ".join(x["summary"] for x in ok if x["kind"] in dispatch.EXTRA))+" 各来源独立统计，审批请进入对应报告。"
        save(job)
    def launch(limits,source,blob,text,mode,uniq=None):
        if not limits or not isinstance(limits,dict) or any(k not in TOOLS for k in limits):raise ValueError("请选择有效流程")
        job=dict(id=uuid.uuid4().hex,created=now(),status="排队中",instruction=text,source=source,mode=mode,steps=[])
        for k,n in limits.items():
            step=dict(id=uuid.uuid4().hex,kind=k,tool=TOOLS[k],state="待执行",limit=n)
            try:step["body"]=payload(k,n,source,blob,text)
            except Exception as e:step["issue"]=str(e) if isinstance(e,ValueError) else "文件无法读取，请检查模板和格式"
            job["steps"].append(step)
        with a.connect() as db:
            if not db.execute("insert or ignore into pilot_runs values(?,?,?)",(job["id"],json.dumps(job,ensure_ascii=False),uniq)).rowcount:return None
        pool.submit(execute,job)
        return job["id"]
    def public(job):
        for step in job["steps"]:step.pop("body",None)
        if job.get("ended") and job["status"]!="已终止":job["recovery"]=recovery.plan(job)
        return job
    @app.post("/api/pilot/advance/{i}")
    def advance(i:str,b:dict):
        action=b.get("action")
        if action not in ("next","all","stop"):raise HTTPException(400,"请选择继续或终止")
        with a.connect() as db:
            db.execute("begin immediate")
            row=db.execute("select payload from pilot_runs where id=?",(i,)).fetchone()
            if not row:raise HTTPException(404,"未找到计划")
            job=json.loads(row[0])
            if job["status"]!="等待确认" or not job.get("checkpoint") or job["checkpoint"]!=b.get("checkpoint"):
                raise HTTPException(409,"该步骤已处理，请刷新查看最新状态")
            job.pop("checkpoint")
            job.setdefault("decisions",[]).append(dict(action=action,at=now(),step=job["last_step"]))
            if action=="stop":
                for t in job["steps"]:
                    if t["state"]=="待执行":t["state"]="已跳过"
                job.update(status="已终止",ended=now(),summary="已按要求终止，已完成的报告仍可查看。")
            else:job.update(status="排队中",guided=action=="next")
            db.execute("update pilot_runs set payload=? where id=?",(json.dumps(job,ensure_ascii=False),i))
        if action!="stop":pool.submit(execute,job)
        return dict(id=i)
    @app.get("/pilot.xlsx")
    def template():
        return Response(workbook(),media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers={"Content-Disposition":"attachment; filename=OfficePilot.xlsx"})
    @app.post("/api/pilot/compose")
    def compose(b:dict):
        try:return dispatch.compose(a,office.clean(b.get("text")),b.get("smart") is True,PAT)
        except dispatch.ValidationError:raise HTTPException(400,"请检查金额、月份和任务数量")
        except ValueError as e:raise HTTPException(400,str(e)[:180])
    @app.post("/api/pilot/combined")
    def combined(guided:bool=Form(False),repair:bool=Form(False),checkpoint_key:str=Form(""),parent:str=Form(""),plan:str=Form(...),text:str=Form(...),example:bool=Form(False),file:UploadFile|None=None):
        try:
            if parent and not get(parent).get("ended"):raise ValueError("请等待原计划结束")
            bundle=dispatch.Bundle.model_validate_json(plan)
            text=office.clean(text)
            sheets=any(i.kind in TOOLS for i in bundle.items)
            if sheets and file is None and not example:raise ValueError("请为表格任务选择文件或示例数据")
            source=office.clean(file.filename) if file else "示例数据"
            blob=file.file.read(2000001) if file else None
            uniq=None
            if repair:
                if not parent or not re.fullmatch("[0-9a-f]{32}",checkpoint_key):raise ValueError("修复请求无效")
                uniq="repair:"+parent+":"+checkpoint_key
                steps=recovery.restore(get(parent),bundle,text,source,blob,payload,TOOLS)
            else:steps=dispatch.prepare(bundle,text,source,blob,payload,TOOLS)
            job=dict(id=uuid.uuid4().hex,created=now(),status="排队中",instruction=text,
                     source=" / ".join(dict.fromkeys(s["source"] for s in steps)),mode="局部修复" if repair else "统一执行计划",guided=guided,steps=steps,combined=True,batch=bundle.source,parent=parent)
            with a.connect() as db:
                if not db.execute("insert or ignore into pilot_runs values(?,?,?)",(job["id"],json.dumps(job,ensure_ascii=False),uniq)).rowcount:
                    return dict(id=db.execute("select id from pilot_runs where uniq=?",(uniq,)).fetchone()[0])
            pool.submit(execute,job)
            return dict(id=job["id"])
        except dispatch.ValidationError:raise HTTPException(400,"请核对任务参数、月份及预算范围")
        except ValueError as e:raise HTTPException(400,str(e))
    @app.post("/api/pilot/plan")
    def make(b:dict):
        try:return plan(a,office.clean(b.get("text")),b.get("smart") is True)
        except ValueError as e:raise HTTPException(400,str(e))
    @app.post("/api/pilot/run")
    def run(limits:str=Form(...),text:str=Form(...),mode:str=Form(...),example:bool=Form(False),file:UploadFile|None=None):
        try:
            if file is None and not example:raise ValueError("请选择文件或示例数据")
            return dict(id=launch(json.loads(limits),office.clean(file.filename) if file else "示例数据",file.file.read(2000001) if file else None,office.clean(text),office.clean(mode)))
        except ValueError as e:raise HTTPException(400,str(e))
    @app.get("/api/pilot/job/{i}")
    def job(i:str):return public(get(i))
    @app.get("/api/pilot/board")
    def board():
        series={}
        with a.connect() as db:
            recent=db.execute("""select c.kind,t.id,t.status,t.source,t.created from catalog c join tasks t on t.id=c.id
              where t.status not in ('中断','处理中','已退回') order by t.rowid desc""")
            for k,i,status,source,created in recent:
                if k not in series:series[k]=dict(id=i,status=status,source=source,created=created)
        for k,x in series.items():
            v=mvp.view(a.detail(x["id"]))["view"]
            x["metrics"]=v["metrics"]
            x["flags"]=dict(__import__('collections').Counter(row["flag"] or "正常" for row in v["rows"]))
            if k=="sales":x["sales"]=[row["values"][1:4] for row in v["rows"]][:10]
            if k=="stock":x["stock"]=[[r["values"][1]+"/"+r["values"][2],r["values"][-1]] for r in v["rows"] if r["values"][-1]][:8]
        return series
    @app.get("/api/pilot")
    def state():
        return dict(theme=pref("theme","pine"),compact={"1":True,"0":False}.get(pref("compact")),watch=pref("watch")=="1",path=str(inbox),recent=[{**{k:x[k] for k in ("id","created","status","instruction","source","mode")},"steps":[{"kind":t["kind"]} for t in x["steps"]]} for x in jobs()],labels=LABELS,scan=scan_state)
    @app.post("/api/pilot/pref")
    def setting(b:dict):
        with a.connect() as db:
            if type(b.get("compact"))==bool:
                db.execute("insert or replace into preferences values('compact',?)",("1" if b["compact"] else "0",))
            if b.get("theme") in ("pine","pop"):db.execute("insert or replace into preferences values('theme',?)",(b["theme"],))
            if type(b.get("watch"))==bool:db.execute("insert or replace into preferences values('watch',?)",("1" if b["watch"] else "0",))
        return dict(ok=True)
    @app.post("/api/pilot/open")
    def open_folder():
        if os.name!="nt":raise HTTPException(400,"请复制目录路径")
        os.startfile(str(inbox))
        return dict(ok=True)
    stable={};scan_state=dict(at="",error="")
    def scan():
        if pref("watch")!="1":return
        scan_state.update(at=now(),error="")
        for k in TOOLS:
            folder=inbox/k
            if folder.is_symlink() or folder.resolve().parent!=inbox.resolve():continue
            for path in folder.iterdir():
                if path.name.startswith(("~",".")) or path.suffix.lower() not in (".xlsx",".csv") or path.is_symlink() or not path.is_file():continue
                st=path.stat();key=(st.st_mtime_ns,st.st_size)
                if st.st_size>2000000:scan_state["error"]=path.name+" 超过 2 MB";continue
                if stable.get(path)==(key,True):continue
                if stable.get(path)!=(key,False):stable[path]=(key,False);continue
                data=path.read_bytes()
                if path.stat().st_mtime_ns!=key[0] or pref("watch")!="1":continue
                launch({k:office.SCHEMAS[k]["limit"]},path.name,data,"自动检查 "+office.SCHEMAS[k]["title"],"文件监听",k+hashlib.sha256(data).hexdigest())
                stable[path]=(key,True)
    a.pilot_scan=scan
    stop=threading.Event()
    def watch():
        while not stop.wait(3):
            try:scan()
            except Exception:scan_state.update(error="文件暂不可读，稍后重试")
    def start():
        with a.connect() as db:
            pending=db.execute("select payload from pilot_runs where json_extract(payload,'$.status') in ('排队中','执行中') order by rowid").fetchall()
        for row in pending:
            x=json.loads(row[0])
            if x["status"] in ("排队中","执行中"):pool.submit(execute,x)
        threading.Thread(target=watch,daemon=True).start()
    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def life(application):
        stop.clear()
        start()
        try:yield
        finally:stop.set()
    app.router.lifespan_context=life
