import asyncio, csv, io, json, re, zipfile
from decimal import Decimal, InvalidOperation
from threading import Lock

# Register callables at import time. Construct the MCP runtime only after registration.
_tools=[]
_server=None
_server_lock=Lock()
def tool(fn):
    _tools.append(fn)
    return fn

def get_server():
    global _server
    with _server_lock:
        if _server is None:
            from mcp.server import MCPServer
            runtime=MCPServer("sales")
            for fn in _tools:runtime.tool()(fn)
            _server=runtime
        return _server

def tool_client():
    from mcp import Client
    return Client(get_server())

HEADER = ["部门","上周销售额","本周销售额"]
DEMO = [HEADER,["华东一区",368000,426000],["华南区",382000,297000],
        ["华北区",256000,268000],["华东二区",248000,196000],
        ["西南区",139000,157000],["华中区",122000,108000]]

def read_sheet(name, data):
    if not data or len(data)>2_000_000:
        raise ValueError("请上传 2 MB 以内的非空表格")
    if name.lower().endswith(".csv"):
        return list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
    if not name.lower().endswith(".xlsx"):
        raise ValueError("仅支持 UTF-8 CSV 和 XLSX")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist())>12_000_000:
            raise ValueError("工作簿解压后超过限制")
    from openpyxl import load_workbook
    wb=load_workbook(io.BytesIO(data),read_only=True,data_only=False)
    try:
        return list(wb.worksheets[0].iter_rows(max_row=103,max_col=4,values_only=True))
    finally:
        wb.close()

def validate(sheet):
    lines=[list(r) for r in sheet if any(x is not None and str(x).strip() for x in r)]
    if not lines or lines[0][:3]!=HEADER:
        raise ValueError("请按模板填写前三列，金额单位为元")
    if not 2<=len(lines)<=101:
        raise ValueError("请提供 1 至 100 个部门")
    rows={}
    for line in lines[1:]:
        name=str(line[0] or "").strip()
        if not re.fullmatch(r"[\w（）()·][\w（）()· -]{0,29}",name) or name in rows or name in ("合计","总计"):
            raise ValueError("请检查部门名称，去掉合计行或重复部门")
        try:
            a,b=(Decimal(str(v)) for v in line[1:3])
            if any(not v.is_finite() or not 0<=v<=10**11 or v.as_tuple().exponent < -2 for v in (a,b)):
                raise ValueError()
        except (InvalidOperation,ValueError):
            raise ValueError(f"{name} 金额应为非负数值，最多两位小数，公式请粘贴为值")
        rows[name]=[int(a*100),int(b*100)]
    return rows

@tool
def compare_sales(records:dict[str,list[int]]) -> dict:
    """Compare weekly department sales in integer cents."""
    items=[dict(name=k,previous=a,current=b,delta=b-a) for k,(a,b) in records.items()]
    return {"items":sorted(items,key=lambda x:-x["current"])}

@tool
def totals(records:dict[str,list[int]]) -> dict:
    """Sum each period separately, in cents."""
    return dict(previous=sum(a for a,b in records.values()),current=sum(b for a,b in records.values()))

async def analyze(rows):
    async with tool_client() as client:
        async def call(name):
            result=await client.call_tool(name,{"records":rows})
            return json.loads(result.content[0].text)
        by_dept,total=await asyncio.gather(call("compare_sales"),call("totals"))
    diff=total["current"]-total["previous"]
    if sum(x["delta"] for x in by_dept["items"])!=diff:
        raise ValueError("合计不一致")
    return dict(**by_dept,**total,delta=diff)

def money(cents):
    return f"{cents/100:,.2f}".removesuffix(".00")+" 元"

def narrative(r,focus):
    delta=r["delta"]
    change=("下降" if delta<0 else "增长")+money(abs(delta)) if delta else "持平"
    lines=[f'本周销售额 {money(r["current"])}，较上周{change}。']
    for direction,label in [(-1,"下降"),(1,"增长")]:
        group=[x for x in r["items"] if x["delta"]*direction>0]
        if group and (direction<0 or focus!="下降"):
            top=max(group,key=lambda x:abs(x["delta"]))
            lines.append(f'{len(group)} 个部门{label}，合计{label} {money(abs(sum(x["delta"] for x in group)))}，其中{top["name"]}{label}最多（{money(abs(top["delta"]))}）。')
    if not any(x["delta"]<0 for x in r["items"]):
        lines.append("没有销售额下降的部门。")
    return "".join(lines)

def export(s,kind):
    buf=io.BytesIO()
    r=s["result"]
    rows=[HEADER+["差额（元）","环比"]]
    for x in r["items"]+[dict(r,name="合计")]:
        rows.append([x["name"],x["previous"]/100,x["current"]/100,x["delta"]/100,
                     f'{x["delta"]/x["previous"]:+.1%}' if x["previous"] else "无基数"])
    if kind=="xlsx":
        from openpyxl import Workbook, load_workbook
        from openpyxl.styles import Font, PatternFill
        w=Workbook()
        page=w.active
        page.title="销售对比"
        for i,row in enumerate(rows):
            page.append(row)
            if not i:
                for c in page[1]:
                    c.fill=PatternFill("solid",fgColor="125949")
                    c.font=Font(color="FFFFFF",bold=True)
        for k in "ABCDE": page.column_dimensions[k].width=22
        page.freeze_panes="B2"
        w.save(buf)
    else:
        from docx import Document
        from docx.oxml.ns import qn
        from docx.shared import Pt
        w=Document()
        style=w.styles["Normal"]
        style.font.name="Microsoft YaHei"
        style.font.size=Pt(10)
        style.element.rPr.rFonts.set(qn("w:eastAsia"),"微软雅黑")
        w.add_heading("部门销售周报",0)
        w.add_paragraph(s["source"]+"  /  "+s["created"]+"  /  "+s["id"])
        w.add_paragraph(s["summary"])
        table=w.add_table(rows=0,cols=5)
        table.style="Table Grid"
        for row in rows:
            for c,v in zip(table.add_row().cells,row): c.text=str(v)
        w.add_paragraph("数据仅支持销售变化分析，具体业务原因需结合订单、客单价及退货情况核实。")
        if s.get("advice"): w.add_paragraph("模型建议（待核实）\n"+s["advice"])
        w.save(buf)
    return buf.getvalue()

if __name__=="__main__":
    get_server().run()

