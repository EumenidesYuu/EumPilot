"""OfficePilot business tools. Amounts use integer fen throughout."""
import csv, io, zipfile, re, json, hashlib
from datetime import date,datetime,timedelta
from collections import Counter,defaultdict
from decimal import Decimal,InvalidOperation
from sales import DEMO,validate,tool,tool_client,narrative,money

SCHEMAS={
 "sales":dict(title="销售周报",cols=["部门","上周销售额","本周销售额"],limit=10,unit="%",rule="环比降幅超过",desc="按部门比较两周销售，标记降幅超线的部门。"),
 "expense":dict(title="报销核查",cols=["申请人","发票号码","费用类型","报销金额"],limit=2000,unit="元",rule="单笔金额超过",desc="核对重复票号、缺失票号和大额报销。"),
 "debt":dict(title="应收催办",cols=["客户","账单编号","到期日","应收金额","已收金额"],limit=7,unit="天",rule="未结清且逾期超过",desc="计算未收余额与逾期天数，起草催款消息。")
}
ALIASES={
 "部门":["部门名称","团队","分部","区域","销售部门"],"上周销售额":["上周","上周金额","上周业绩","上期销售额","上期"],
 "本周销售额":["本周","本周金额","本周业绩","本期销售额","本期"],"申请人":["姓名","报销人","员工","员工姓名"],
 "发票号码":["票号","发票号","发票编号"],"费用类型":["费用类别","项目","类别","报销类别","类型"],"报销金额":["金额","费用金额","价税合计"],
 "客户":["客户名","客户名称","公司名称","往来单位"],"账单编号":["账单号","订单号","单据编号","合同号"],
 "到期日":["到期日期","应收日期","约定回款日","付款截止日"],"应收金额":["应收","账单金额","总金额"],"已收金额":["实收","已收","回款金额","实收金额"]
}
import commerce,sku
SCHEMAS['sku']=sku.RULE
SCHEMAS.update(commerce.SCHEMAS)
ALIASES.update(commerce.ALIASES)

def sample(kind):
    if kind=="sku":return [sku.RULE["cols"],*sku.EXAMPLE]
    if kind in commerce.ALL:return commerce.sample(kind)
    if kind=="sales":return DEMO
    if kind=="expense":
        return [SCHEMAS[kind]["cols"],["周宁","FP-2401","差旅",1360],["徐悦","FP-2402","交通",180],["陈舟","FP-2401","差旅",1360],["贺安","","办公",260],["吴迪","FP-2405","会务",3500],["李雪","FP-2406","餐饮",380],["宋远","FP-2407","交通",76]]
    return [SCHEMAS[kind]["cols"]]+[[a,"AR-10"+str(i),(date.today()-timedelta(days=d)).isoformat(),m,r] for i,(a,d,m,r) in enumerate([("青禾商贸",37,35600,11000),("新桐科技",12,21000,0),("青禾商贸",4,3500,0),("原点设计",-7,11900,5000),("山岚文化",46,8100,8100),("云朵传媒",8,12400,8700)],1)]

def clean(v):
    if isinstance(v,datetime):return v.date().isoformat()
    if v is None:return ""
    s=str(v).strip()
    if len(s)>160 or re.search(r'[\x00-\x08\x0b-\x1f]',s):raise ValueError("单元格包含超长文本或控制字符")
    return s

def sheet(filename,data,page=0):
    if not 0<len(data)<=2_000_000:raise ValueError("请上传不超过 2 MB 的非空文件")
    if filename.lower().endswith(".csv"):
        try:text=data.decode("utf-8-sig")
        except UnicodeError:text=data.decode("gb18030")
        pages=["CSV"]
        entries=csv.reader(io.StringIO(text))
        wb=None
    elif filename.lower().endswith(".xlsx"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist())>15_000_000:raise ValueError("表格解压后超过 15 MB")
        from openpyxl import load_workbook
        wb=load_workbook(io.BytesIO(data),read_only=True,data_only=False)
        pages=wb.sheetnames
        ws=wb[pages[page]]
        if (ws.max_row or 0)>501 or (ws.max_column or 0)>40:
            wb.close()
            raise ValueError("每张工作表最多 500 条数据、40 列，请精简后导入")
        entries=ws.iter_rows(values_only=True)
    else:raise ValueError("请使用 XLSX 或 CSV")
    rows=[]
    try:
        for r in entries:
            if len(rows)>500 or len(r)>40: raise ValueError("最多 500 条数据、40 列")
            rows.append([clean(x) for x in r])
    finally:
        if wb:wb.close()
    if len(rows)<2:raise ValueError("首行需为表头，至少需要一条数据")
    return pages,rows

def suggest(kind,head):
    def norm(s):return re.sub(r"\s+|[（(]元[）)]","",s)
    return [next((i for i,h in enumerate(head) if norm(h) in [k]+ALIASES.get(k,[])),-1) for k in (commerce.BILL if kind=="bill" else SCHEMAS[kind])["cols"]]

def cents(x):
    try:
        v=Decimal(x)
        if not v.is_finite() or not 0<=v<=10**11 or v.as_tuple().exponent < -2:raise ValueError()
        return int(v*100)
    except (InvalidOperation,ValueError):
        raise ValueError("金额须为非负数字，最多两位小数")

def parse_day(v):
    try:return date.fromisoformat(v.replace("/","-")).isoformat()
    except ValueError:raise ValueError("日期请使用 YYYY-MM-DD")

def normalize(kind,grid):
    if kind=="sku":return sku.parse(grid)
    if kind in commerce.ALL:return commerce.normalize(kind,grid)
    cols=SCHEMAS[kind]["cols"]
    if not isinstance(grid,list) or not 1<=len(grid)<=500: raise ValueError("需要 1 到 500 行记录")
    seen=set()
    records=[]
    errors=[]
    for n,line in enumerate(grid,2):
        try:
            if not isinstance(line,list) or len(line)!=len(cols):raise ValueError("列数不符")
            row=[clean(x) for x in line]
            if not any(row):continue
            for k,v in zip(cols,row):
                if v.startswith("="):raise ValueError(k+"含公式，请粘贴为值")
                if not v and k!="发票号码":raise ValueError(k+"不能为空")
            if kind=="sales":
                vals=validate([cols,row])
                if row[0] in seen:raise ValueError("部门重复，请先合并")
                seen.add(row[0])
                parsed=[row[0],*vals[row[0]]]
            elif kind=="expense":
                parsed=[*row[:3],cents(row[3])]
            else:
                key=row[1].upper()
                if key in seen:raise ValueError("账单编号重复")
                seen.add(key)
                parsed=[row[0],row[1],parse_day(row[2]),cents(row[3]),cents(row[4])]
                if parsed[4]>parsed[3]:raise ValueError("已收金额大于应收金额")
            records.append([n,*parsed])
        except ValueError as e:
            errors.append(f"第 {n} 行 · {e}")
    if errors:raise ValueError("；".join(errors[:5])+(" 等 "+str(len(errors))+" 处" if len(errors)>5 else ""))
    if not records:raise ValueError("没有有效记录")
    return records

def amount(n):return int(n//100) if n%100==0 else n/100
def fingerprint(grid):return hashlib.sha256(json.dumps(grid,ensure_ascii=False).encode()).hexdigest()
def entry(values,flag="",draft=""):
    return {"values":values,"flag":flag,"draft":draft}

@tool
def audit_expenses(records:list[list],limit:int)->dict:
    """Flag missing and repeated invoice numbers and amounts over a review threshold."""
    groups=defaultdict(list)
    for n,_,inv,_,_ in records:
        if inv:groups[inv.upper()].append(n)
    rows=[]
    total=risk=0
    for n,person,inv,cat,cost in records:
        reasons=[]
        if not inv:reasons.append("缺少票号")
        elif len(groups[inv.upper()])>1:reasons.append("重复票号 · 行 "+"/".join(map(str,groups[inv.upper()][:10])))
        if cost>limit*100:reasons.append("单笔超额")
        flag="，".join(reasons)
        total+=cost
        if flag:risk+=cost
        rows.append(entry([n,person,inv,cat,amount(cost)],flag,
            f"{person}，你好，请核对{cat}报销（{money(cost)}）的凭证，核查项为{flag}。谢谢。" if flag else ""))
    count=sum(bool(x["flag"]) for x in rows)
    dup=sum(len(v)>1 for v in groups.values())
    return dict(cols=["来源行",*SCHEMAS["expense"]["cols"]],rows=rows,
        metrics=[["报销总额",money(total)],["待核查金额",money(risk)],["重复票号",f"{dup} 组"]],
        summary=f"共 {len(rows)} 笔报销，合计 {money(total)}。发现 {dup} 组重复票号，共 {count} 笔需要核查，涉及 {money(risk)}。同一行命中多项只统计一次，重复组包含原始报销，金额不能当作损失。")

@tool
def receivables(records:list[list],limit:int,asof:str)->dict:
    """Calculate open balances and ageing as of the specified snapshot date."""
    rows=[]
    opened=late=urgent=0
    for n,client,num,due,full,paid in records:
        rest=full-paid
        days=max(0,(date.fromisoformat(asof)-date.fromisoformat(due)).days) if rest else 0
        opened+=rest
        if days:late+=rest
        flag="需催办" if days>limit else ""
        if flag:urgent+=rest
        label="已结清" if not rest else f"逾期 {days} 天" if days else "未逾期"
        draft=f"{client}，您好！截至 {asof}，账单 {num} 尚有 {money(rest)} 未结清，约定到期日为 {due}。方便确认付款安排吗？如已付款，烦请告知以便核对，谢谢。" if flag else ""
        rows.append(entry([n,client,num,due,amount(full),amount(paid),amount(rest),label],flag,draft))
    count=sum(bool(x["flag"]) for x in rows)
    return dict(cols=["来源行",*SCHEMAS["debt"]["cols"],"未收金额","账龄状态"],rows=rows,
        metrics=[["未收余额",money(opened)],["逾期未收",money(late)],["需催办金额",money(urgent)]],
        summary=f"截至 {asof}，{len(rows)} 笔账单中尚有 {money(opened)}未收。逾期余额 {money(late)}，其中 {count} 笔逾期超过 {limit} 天，应跟进 {money(urgent)}。")

async def finance(spec,records):
    kind=spec["kind"]
    args=dict(records=records,limit=spec["limit"])
    if kind=="debt":args["asof"]=spec["asof"]
    async with tool_client() as client:
        result=await client.call_tool("match_sku" if kind=="sku" else "stock_alert" if kind=="stock" else "reconcile" if kind=="recon" else "receivables" if kind=="debt" else "audit_expenses",args)
        return json.loads(result.content[0].text)

def sales_view(s):
    r=s["result"]
    spec=s.get("spec") or {}
    n=spec.get("limit",s.get("threshold") or 0)
    indexes={row[0]:i for i,row in enumerate(spec.get("grid",[]),2) if row}
    entries=[]
    for i,x in enumerate(r["items"],2):
        a,b,d=x["previous"],x["current"],x["delta"]
        pct=f"{d/a:+.2%}" if a else "无基数"
        alert="降幅超线" if a and -d*100>n*a else ""
        entries.append(entry([indexes.get(x["name"],i) if indexes else "—",x["name"],amount(a),amount(b),amount(d),pct],alert,
          f'{x["name"]}本周销售额 {money(b)}，环比 {pct}。麻烦核对退货、订单量和客单价，反馈变化较大的项目。' if alert else ""))
    return dict(cols=["来源行","部门","上周销售额","本周销售额","差额","环比"],rows=entries,
        metrics=[["本周销售额",money(r["current"])],["环比",f'{r["delta"]/r["previous"]:+.2%}' if r["previous"] else "无基数"],["净变化",money(r["delta"])]],summary=s["summary"])

def safe(v):
    if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")):return "'"+v
    return v

def report(s,kind):
    buf=io.BytesIO()
    view=s["view"]
    spec=s.get("spec") or {}
    title=spec.get("title") or "销售周报"
    rows=view["rows"]
    meta=[["报告",title],["审批状态",s["status"]],["来源",s["source"]],["工作表",spec.get("sheet","—")],["生成时间",s["created"]],["核查规则",s["focus"]],["摘要",s["summary"]],["模型建议（待核实）",s.get("advice","")],["审批备注",s.get("note","")],["任务 ID",s["id"]],["上一版",spec.get("parent","")],["数据摘要 SHA256",spec.get("digest","")]]
    if spec.get("bill"):meta.append(["平台流水来源",spec["billSource"]+" / "+spec["billSheet"]])
    if kind=="xlsx":
        from openpyxl import load_workbook,Workbook
        from openpyxl.styles import Font, PatternFill,Alignment
        book=Workbook()
        book.remove(book.active)
        header=view["cols"]+["核查结果","跟进草稿"]
        lines=[x["values"]+[x["flag"] or "正常",x["draft"]] for x in rows]
        for label,table in [("报告",[["项目","内容"]]+meta),("待跟进",[header]+[r for r in lines if r[-2]!="正常"]),("全部明细",[header]+lines)]:
            ws=book.create_sheet(label)
            for rr in table:ws.append([safe(v) for v in rr])
            ws.freeze_panes="B2"
            if label!="报告":ws.auto_filter.ref=ws.dimensions
            for col in ws.columns:
                width=(86 if col[0].column==2 else 23) if label=="报告" else (58 if col[0].value=="跟进草稿" else 22)
                ws.column_dimensions[col[0].column_letter].width=width
                for c in col:
                    c.alignment=Alignment(wrap_text=True,vertical="center")
                    if c.row==1:
                        c.font=Font(color="FFFFFF",bold=True)
                        c.fill=PatternFill("solid",fgColor="105A49")
                    elif c.row%2==0:c.fill=PatternFill("solid",fgColor="EFF6F3")
        if spec.get("kind") in (*commerce.SCHEMAS,"sku"):
            def extra(label,head,lines):
                ws=book.create_sheet(label)
                for line in [head,*lines]:ws.append([safe(x) for x in line])
                ws.freeze_panes="B2"
                ws.auto_filter.ref=ws.dimensions
                for col in ws.columns:
                    ws.column_dimensions[col[0].column_letter].width=90 if col[0].value=="计算依据" else 23
                    col[0].font=Font(bold=True,color="FFFFFF")
                    col[0].fill=PatternFill("solid",fgColor="105A49")
            extra("计算凭据",["来源行","计算依据"],[[r["values"][0],r["proof"]] for r in rows])
            if spec["kind"]=="sku":extra("SKU主档",sku.MASTER,spec["master"])
            elif spec["kind"]=="stock":
                extra("建议补货",view["cols"],[r["values"] for r in rows if r["values"][-1]>0])
            else:
                extra("流水快照",commerce.BILL["cols"],spec["bill"])
            extra("数据快照",SCHEMAS[spec["kind"]]["cols"],spec["grid"])
        if spec.get("changes"):
            changes=book.create_sheet("修改记录")
            changes.append(["行号","字段","导入值","提交值"])
            for x in spec["changes"]:changes.append([x["line"],x["field"],safe(x["before"]),safe(x["after"])])
            for k in "ABCD":changes.column_dimensions[k].width=25
        book.save(buf)
    else:
        from docx import Document
        from docx.shared import Pt, RGBColor
        from docx.oxml.ns import qn
        doc=Document()
        style=doc.styles["Normal"]
        style.font.name="Microsoft YaHei"
        style.font.size=Pt(10)
        style.element.rPr.rFonts.set(qn("w:eastAsia"),"微软雅黑")
        doc.add_heading(title,0)
        doc.add_paragraph("  ·  ".join([s["status"],s["created"],s["source"]]))
        doc.add_paragraph(s["focus"])
        doc.add_paragraph(s["summary"])
        doc.add_heading("待跟进明细",1)
        if not any(r["flag"] for r in rows):doc.add_paragraph("本次没有超出规则范围的记录。")
        for x in rows:
            if x["flag"]:
                doc.add_paragraph("第 "+str(x["values"][0])+" 行　"+x["flag"]).runs[0].bold=True
                doc.add_paragraph(x["draft"])
                if x.get("proof"):doc.add_paragraph(x["proof"])
        if s.get("advice"):doc.add_paragraph("模型建议（待核实）\n"+s["advice"])
        if s.get("note"):doc.add_paragraph("审批备注　"+s["note"])
        doc.add_paragraph("任务 ID　"+s["id"])
        doc.save(buf)
    return buf.getvalue()

