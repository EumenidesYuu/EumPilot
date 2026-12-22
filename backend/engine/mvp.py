import commerce,sku
import os, re, json, io, csv, uuid, time, asyncio, httpx, sqlite3, threading
from datetime import date, datetime
from fastapi import HTTPException, File, Form, UploadFile
from fastapi.responses import Response
from office import SCHEMAS, sample, sheet, normalize, suggest, sales_view, finance, fingerprint, report, clean

def describe(s):
    if "spec" not in s or not s["spec"]: return s
    return s["spec"]

def view(s):
    if s.get("result") and s.get("summary"):
        s["view"]=sales_view(s) if s["result"].get("items") else s["result"]
    return s

def problem(e):
    raise HTTPException(400,str(e) if type(e)==ValueError else "表格解析失败，请检查工作表、格式或文件编码")

def new_spec(body):
    k=body.get("kind")
    if not isinstance(k,str) or k not in SCHEMAS:raise ValueError("请选择流程")
    rule=SCHEMAS[k]
    title=clean(body.get("title")) or rule["title"]
    raw=str(body.get("limit"))
    if not re.fullmatch(r"[0-9]{1,9}",raw):raise ValueError("请输入非负整数阈值")
    lim=int(raw)
    if k=="sales" and lim>100:raise ValueError("降幅不能超过 100%")
    asof=date.fromisoformat(body["asof"]).isoformat() if k=="debt" else ""
    grid=body.get("grid")
    records=normalize(k,grid)
    src=clean(body.get("source")) or "手工录入"
    digest=fingerprint(grid)
    parent=body.get("parent") or ""
    spec=dict(kind=k,title=title,limit=lim,asof=asof,grid=grid,sheet=clean(body.get("sheet")),digest=digest,parent=parent,
              fields=[clean(v) for v in body.get("fields",[])][:len(rule["cols"])],instruction=clean(body.get("instruction")))
    original=body.get("original") or grid
    if len(original)!=len(grid):raise ValueError("源数据行数不一致")
    spec["changes"]=[dict(line=i,field=rule["cols"][j],before=clean(before),after=clean(after))
        for i,(old,new) in enumerate(zip(original,grid),2) for j,(before,after) in enumerate(zip(old,new)) if before!=after]
    if k=="sku":
        if lim>100:raise ValueError("相似度上限 100%")
        master=body.get("master")
        records={"items":records,"master":sku.parse(master,True)}
        spec.update(master=master,digest=fingerprint([grid,master]))
        initial=body.get("originalMaster") or master
        spec["changes"]+=[dict(line=i,field="主档 · "+sku.MASTER[j],before=clean(a),after=clean(b))
            for i,(old,new) in enumerate(zip(initial,master),2) for j,(a,b) in enumerate(zip(old,new)) if a!=b]
    if k=="stock" and lim>365:raise ValueError("安全天数不能超过 365")
    if k=="recon":
        bill=body.get("bill")
        records={"orders":records,"bill":normalize("bill",bill)}
        spec.update(bill=bill,billFields=[clean(v) for v in body.get("billFields",[])][:5],
                    billSource=clean(body.get("billSource")) or "平台流水",billSheet=clean(body.get("billSheet")),
                    digest=fingerprint([grid,bill]))
        oldbill=body.get("originalBill") or bill
        if len(oldbill)!=len(bill):raise ValueError("流水行数不一致")
        spec["changes"]+=[dict(line=i,field="流水 · "+commerce.BILL["cols"][j],before=clean(a),after=clean(b))
            for i,(old,new) in enumerate(zip(oldbill,bill),2) for j,(a,b) in enumerate(zip(old,new)) if a!=b]
    return spec,records,src,rule["rule"]+raw+rule["unit"]+(" · 截至 "+asof if asof else "")

def install(a):
    app,connect=a.app,a.connect
    create_lock=threading.Lock()
    with connect() as db:
        db.execute("""create table if not exists catalog(
            id text primary key,kind text,title text,parent text,rev integer,digest text,alerts integer,reviewed text)""")
        db.execute("create unique index if not exists only_revision on catalog(parent) where parent<>''")
        db.execute("create table if not exists follows (id text, line integer, note text, changed text,primary key(id,line))")

    @app.get("/api/desk")
    def desk():
        with connect() as db:
            db.row_factory=sqlite3.Row
            rows=db.execute("""select t.*,coalesce(c.title,'销售周报') title,coalesce(c.kind,'sales') kind,
            coalesce(c.rev,1) rev,c.alerts,c.parent,c.reviewed,c.digest,
            (select id from catalog where parent=t.id) child,
            (select count(*) from follows f where f.id=t.id) done
            from tasks t left join catalog c on t.id=c.id order by t.rowid desc""").fetchall()
        return dict(tasks=[dict(r) for r in rows],schemas=SCHEMAS,model=a.model,modelName=os.getenv("MODEL_NAME","") if a.model else "",feishu=a.enabled,today=date.today().isoformat())

    @app.get("/api/case/{i}")
    def case(i:str):
        s=view(a.detail(i))
        with connect() as db:
            s["done"]={r[0]:dict(note=r[1],changed=r[2]) for r in db.execute("select line,note,changed from follows where id=?",(i,))}
        return s

    @app.post("/api/case/{i}/ask")
    def ask(i:str,b:dict):
        from insights import query
        s=case(i)
        if "view" not in s:raise HTTPException(409,"尚未完成")
        try:return query(s,clean(b.get("q")),s["done"])
        except ValueError as e:problem(e)

    @app.get("/follow.xlsx")
    def open_book():
        from office import safe
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill
        book=Workbook()
        ws=book.active
        ws.title="未处理核查项"
        ws.append(["任务名称","数据源","创建时间","任务 ID","来源行","对象","核查项","跟进草稿"])
        for item in desk()["tasks"]:
            if item["status"] not in ("已通过","已发送","发送失败","待核实") or not item["alerts"]:continue
            current=case(item["id"])
            for idx,x in enumerate(current["view"]["rows"]):
                if x["flag"] and idx not in current["done"]:
                    ws.append([safe(v) for v in [item["title"],item["source"],item["created"],item["id"],x["values"][0],(" / ".join(x["values"][1:4]) if item["kind"] in commerce.SCHEMAS else x["values"][1]),x["flag"],x["draft"]]])
        for cell,width in zip(ws[1],[26,24,24,36,12,24,36,98]):
            ws.column_dimensions[cell.column_letter].width=width
            cell.font=Font(color="FFFFFF",bold=True)
            cell.fill=PatternFill("solid",fgColor="105A49")
        ws.freeze_panes="B2"
        ws.auto_filter.ref=ws.dimensions
        buf=io.BytesIO()
        book.save(buf)
        return Response(buf.getvalue(),media_type="application/octet-stream",headers={"Content-Disposition":"attachment; filename=follow-up.xlsx"})

    @app.post("/api/case/{i}/follow")
    def follow(i:str,b:dict):
        s=case(i)
        line=b.get("line")
        if s["status"] not in ("已通过","已发送","待核实","发送失败") or type(line)!=int or line<0 or line>=len(s["view"]["rows"]) or not s["view"]["rows"][line]["flag"]:
            raise HTTPException(409,"仅能跟进已通过的异常记录")
        with connect() as db:
            if b.get("done") is True:
                try: note=clean(b.get("note"))
                except ValueError as e: problem(e)
                if not note:raise HTTPException(400,"请填写跟进结果")
                db.execute("insert or replace into follows values(?,?,?,?)",(i,line,note,datetime.now().isoformat(timespec="seconds")))
            else: db.execute("delete from follows where id=? and line=?",(i,line))
        return case(i)

    @app.get("/template/{kind}")
    def template(kind:str):
        if kind!="bill" and kind not in SCHEMAS:raise HTTPException(404)
        f=io.StringIO()
        csv.writer(f).writerows(sample(kind))
        return Response(f.getvalue().encode("utf-8-sig"),media_type="text/csv",headers={"Content-Disposition":f'attachment; filename="{kind}.csv"'})

    @app.post("/api/preview")
    def preview(kind:str=Form(...),page:int=Form(0),file:UploadFile|None=File(None)):
        if kind!="bill" and kind not in SCHEMAS:raise HTTPException(400,"请选择流程")
        try:
            if file:
                pages,table=sheet(file.filename,file.file.read(2000001),page)
                source=clean(file.filename)
            else:
                source="示例数据"
                pages=["示例表"]
                table=[[str(v) for v in row] for row in sample(kind)]
            return dict(source=source,pages=pages,table=table,mapping=suggest(kind,table[0]),cols=(commerce.BILL if kind=="bill" else SCHEMAS[kind])["cols"])
        except Exception as e:problem(e)

    @app.post("/api/prepare")
    def prepare(body:dict):
        try:
            spec,records,src,focus=new_spec(body)
        except (ValueError,TypeError,KeyError) as e:problem(e)
        with connect() as db:
            old=db.execute("select id from catalog where digest=? and kind=? order by rowid desc limit 1",(spec["digest"],spec["kind"])).fetchone()
        return dict(count=sum(map(len,records.values())) if isinstance(records,dict) else len(records),rule=focus,duplicate=old[0] if old else "")

    @app.post("/api/run")
    def submit(body:dict):return submit_core(body)

    def submit_core(body,task_id=None):
        try:
            spec,records,src,focus=new_spec(body)
        except (ValueError,TypeError,KeyError) as e:problem(e)
        k=spec["kind"]
        ai=body.get("ai") is True
        if ai and not a.model:raise HTTPException(400,"请先在服务连接中配置模型")
        i=task_id or uuid.uuid4().hex
        created=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with create_lock,connect() as db:
            parent=spec["parent"]
            rev=1
            if parent:
                if a.status(parent)!="已退回":raise HTTPException(409,"仅退回的任务能修订")
                old=db.execute("select rev,kind from catalog where id=?",(parent,)).fetchone()
                if old and old[1]!=k:raise HTTPException(400,"修订版不能改变任务类型")
                rev=(old[0] if old else 1)+1
                if db.execute("select 1 from catalog where parent=?",(parent,)).fetchone():raise HTTPException(409,"已有修订版，请从任务记录打开")
            db.execute("insert into tasks values(?,?,?,?)",(i,created,src,"处理中"))
            db.execute("insert into catalog values(?,?,?,?,?,?,null,null)",(i,k,spec["title"],parent,rev,spec["digest"]))
        rows={r[1]:r[2:] for r in records} if k=="sales" else {"records":records}
        state=dict(id=i,source=src,created=created,rows=rows,focus=focus,use_ai=ai,threshold=spec["limit"] if k=="sales" else None,spec=spec)
        return view(a.run(i,state))

    a.pilot_submit=submit_core

    @app.post("/api/model")
    def set_model(body:dict):
        if body.get("disconnect"):
            a.model=False
            for k in ("MODEL_URL","MODEL_NAME","MODEL_KEY"):os.environ.pop(k,None)
            return {"ok":True}
        url=str(body.get("url","")).strip()
        key=str(body.get("key","")).strip()
        name=str(body.get("name","")).strip()
        local=re.fullmatch(r"http://(?:127\.0\.0\.1|localhost)(?::\d+)?/[\w./-]*chat/completions",url)
        if not (local or re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::\d+)?/[\w./-]*chat/completions",url)) or not name or (not key and not local):
            raise HTTPException(400,"请检查完整接口地址、模型名和密钥。仅本地接口可使用 HTTP 或留空密钥")
        import ops
        if ops.deepseek(url):
            key=re.sub(r"^Bearer\s+","",key.strip("\ufeff\u200b ").strip(),flags=re.I).strip()
            if not re.fullmatch(r"sk-[A-Za-z0-9_-]+",key):
                raise HTTPException(400,"密钥格式不正确，请只粘贴以 sk- 开头的 API Key，不含引号或说明文字")
        try:
            key=key or "local"
            resp=ops.call("连接测试",url,headers={"Authorization":"Bearer "+key},json={"model":name,"messages":[{"role":"user","content":"please reply OK"}]},timeout=18)
            resp.raise_for_status()
            if not resp.json()["choices"][0]["message"]["content"].strip(): raise ValueError()
        except Exception as exc:
            raise HTTPException(400,ops.connection_error(exc)+"。原配置未变更。") from None
        os.environ.update(MODEL_URL=url,MODEL_NAME=name,MODEL_KEY=key)
        a.model=True
        return {"ok":True}

    @app.post("/api/interpret")
    def interpret(body:dict):
        try:text=clean(body.get("instruction"))
        except ValueError as e:problem(e)
        if not text:raise HTTPException(400,"请描述任务")
        if body.get("ai") is True:
            if not a.model:raise HTTPException(400,"未配置模型")
            try:
                msg="仅输出 JSON，结构为 {\"kind\":\"sales或expense或debt或stock或recon\",\"limit\":整数或null}。stock库存按安全天数，recon对账按容差分，销售周报按降幅百分数，报销核查按单笔金额元，应收催办按逾期天数。无相应阈值返回null。无关任务kind填unknown。不执行其他操作。"
                import ops
                ans=ops.call("意图",os.environ["MODEL_URL"],headers={"Authorization":"Bearer "+os.environ["MODEL_KEY"]},json={"model":os.environ["MODEL_NAME"],"messages":[{"role":"system","content":msg},{"role":"user","content":text}]},timeout=25)
                ans.raise_for_status()
                parsed=json.loads(ans.json()["choices"][0]["message"]["content"])
                kind,n=parsed["kind"],parsed.get("limit")
            except Exception:raise HTTPException(400,"模型未能解析，请切回本地规则或直接选择流程")
        else:
            hits=[k for k,pattern in {"stock":"库存|缺货|补货","recon":"对账|核账|平台流水","sales":"销售|业绩|降幅|环比","expense":"发票|报销|票号|差旅","debt":"账款|应收|逾期|催款|欠款|催收|回款"}.items() if re.search(pattern,text)]
            if "stock" in hits and "sales" in hits:hits.remove("sales")
            if len(hits)!=1:raise HTTPException(400,"请指定一个任务，如「核查重复发票和超过 2000 元的报销」")
            kind=hits[0]
            value=re.search(r"(?<![\d.])([0-9]+)\s*"+{"stock":"天","recon":"分","sales":"[%％]","debt":"天","expense":"元"}[kind],text)
            n=int(value[1]) if value else None
        if not isinstance(kind,str) or kind not in SCHEMAS or n is not None and (type(n)!=int or n<0 or n>(100 if kind=="sales" else 999999999)):
            raise HTTPException(400,"任务类型或阈值不适用，请手动选择")
        return {"kind":kind,"limit":SCHEMAS[kind]["limit"] if n is None else n}

