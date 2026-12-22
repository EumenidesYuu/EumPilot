import re,io,asyncio,office,mvp
from fastapi import HTTPException
from fastapi.responses import Response

def install(a,get):
    @a.app.get("/api/pilot/report/{i}")
    def report(i:str):
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill
        j=get(i);book=Workbook();ws=book.active;ws.title="执行汇总"
        ws.append(["任务","源文件","状态","工具","耗时 ms","核查数","结果","任务 ID"])
        for t in j["steps"]:
            name=t.get("title") or office.SCHEMAS[t["kind"]]["title"];status=t["state"]
            if t.get("title"):
                if status=="已完成":
                    table=book.create_sheet(name)
                    if t["kind"]=="bi":
                        r=t["snapshot"];m=r["metric"]
                        table.append(r["labels"]+[m["name"]+"（"+m["unit"]+"）"])
                        for row in r["rows"]:table.append([office.safe(x) for x in row[:-1]]+[row[-1]/(100 if m["unit"]=="元" else 1)])
                    else:
                        import ops
                        with ops.conn(ops.path) as db:
                            status,raw=db.execute("select status,result from runs where id=?",(t["id"],)).fetchone()
                        r=ops.json.loads(raw)
                        if t["kind"]=="buy":
                            table.append(["SKU","供应商","数量","含运费（元）"])
                            for x in r["chosen"]:table.append([office.safe(x["sku"]),office.safe(x["vendor"]),x["qty"],x["total"]/100])
                        else:
                            table.append(["平台","贡献利润变化（元）"])
                            for x in r["rows"]:table.append([office.safe(x["name"]),x["total"]/100])
                ws.append([office.safe(v) for v in [name,t["source"],status,t["tool"],t.get("ms"),t.get("flags"),t.get("summary") or t.get("error"),t["id"]]])
                continue
            if status=="已完成":
                case=mvp.view(a.detail(t["id"]));status=case["status"]
                view=case["view"];table=book.create_sheet(name)
                table.append(view["cols"]+["核查结果","依据"])
                for row in view["rows"]:
                    table.append([office.safe(v) for v in row["values"]+[row["flag"] or "正常",row.get("proof") or row["draft"]]])
            ws.append([office.safe(v) for v in [name,t.get("source",j["source"]),status,t["tool"],t.get("ms"),t.get("flags"),t.get("summary") or t.get("error"),t["id"]]])
        for sheet in book:
            sheet.freeze_panes="B2";sheet.auto_filter.ref=sheet.dimensions
            for col in sheet.columns:
                col[0].font=Font(bold=True,color="FFFFFF")
                col[0].fill=PatternFill("solid",fgColor="125449")
                sheet.column_dimensions[col[0].column_letter].width=85 if col[0].value in ("依据","结果") else 23
        buf=io.BytesIO();book.save(buf)
        return Response(buf.getvalue(),headers={"Content-Disposition":"attachment; filename=report-"+i[:8]+".xlsx"},media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    with a.connect() as db:db.execute("create table if not exists pilot_chat(job text,q text,answer text,ref text)")
    @a.app.get("/api/pilot/chat/{i}")
    def chat(i:str):
        with a.connect() as db:
            return [dict(q=q,answer=r,ref=f) for q,r,f in db.execute("select q,answer,ref from pilot_chat where job=? order by rowid desc limit 20",(i,))][::-1]
    @a.app.post("/api/pilot/chat/{i}")
    def ask(i:str,b:dict):
        try:q=office.clean(b.get("q"))
        except ValueError:raise HTTPException(400,"请将问题控制在 160 字以内")
        steps={t["kind"]:t for t in get(i)["steps"] if t["state"]=="已完成"}
        prior=chat(i)
        days=re.search(r"(?<![0-9.-])([0-9]{1,3})\s*天",q)
        if re.search("库存|补货|缺货|在途",q):k="stock"
        elif re.search("少收|多收|对账|流水|差额|重复订单",q):k="recon"
        elif re.search("商品|规格|sku|匹配",q,re.I):k="sku"
        elif re.search("销售|下降|下滑|降幅",q):k="sales"
        elif days and prior and steps.get("stock",{}).get("id")==prior[-1]["ref"]:k="stock"
        else:raise HTTPException(400,"可问安全库存试算、少收订单、SKU 冲突或销售下降的部门。")
        if k not in steps:raise HTTPException(400,"本次计划没有相应报告，请先运行"+office.SCHEMAS[k]["title"])
        t=steps[k];case=mvp.view(a.detail(t["id"]));rows=case["view"]["rows"];ans=t["summary"]
        if k=="stock" and days:
            n=int(days[1])
            if n>365:raise HTTPException(400,"安全库存按 0 至 365 天试算")
            sp,records,_,_=mvp.new_spec({**t["body"],"limit":n})
            result=asyncio.run(office.finance(sp,records))
            old=sum(x["values"][-1] for x in rows)
            new=sum(x["values"][-1] for x in result["rows"])
            ans=f"试算 · 安全天数从 {case['spec']['limit']} 天调到 {n} 天，建议补货从 {old} 件变为 {new} 件，变化 {new-old:+} 件。原报告未修改。"
        elif k=="stock" and "补货" in q:
            pick=sorted([r["values"] for r in rows if r["values"][-1]],key=lambda v:-v[-1])
            ans="补货量前三项　"+"、".join(f"{v[1]} {v[2]} {v[-1]} 件" for v in pick[:3]) if pick else "没有补货缺口。"
        elif k=="recon":
            tag=next((v for v in ["少收","多收","重复","仅流水","仅订单"] if v in q),"")
            pick=[x for x in rows if x["flag"] and tag in x["flag"]]
            ans=f"共 {len(pick)} 笔。"+"；".join(" / ".join(x["values"][1:4])+" "+x["flag"]+(f" {abs(x['values'][-1])} 元" if x["values"][-1]!="—" else "") for x in pick[:5])
        elif k=="sku":
            pick=[r for r in rows if r["flag"] and ("冲突" not in q or "冲突" in r["flag"])]
            ans=f"共 {len(pick)} 项需核实。"+"；".join(" ".join(r["values"][1:5])+" · "+r["flag"] for r in pick[:5])
        elif k=="sales" and re.search("下降|下滑|降幅",q):
            pick=sorted([x["values"] for x in rows if x["values"][4]<0],key=lambda v:v[4])
            ans=f"{len(pick)} 个部门下降，按下降金额排序。"+"；".join(f"{v[1]} 减少 {-v[4]} 元（{v[5]}）" for v in pick[:5])
        with a.connect() as db:db.execute("insert into pilot_chat values(?,?,?,?)",(i,q,ans,t["id"]))
        return chat(i)

