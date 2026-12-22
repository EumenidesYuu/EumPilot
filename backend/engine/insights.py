"""Read-only, auditable drill-down over one completed task."""
import re
from decimal import Decimal

def query(s,text,done):
    if (s.get("spec") or {}).get("kind") in ("stock","recon","sku"):
        import commerce
        return commerce.query(s,text,done)
    v=s["view"]
    k=(s.get("spec") or {}).get("kind","sales")
    items=list(enumerate(v["rows"]))
    if not items:raise ValueError("没有分析结果")
    base={"sales":3,"expense":4,"debt":6}[k]
    if k=="sales" and re.search("上周",text):base=2
    if k=="sales" and re.search("变化|下降|增长|差额|减少",text):base=4
    if k=="debt" and "已收" in text:base=5
    picks=[]
    for i,x in items:
        row=x["values"]
        if any(str(row[j]) and str(row[j]) in text for j in ([1] if k=="sales" else [1,2])):
            picks.append((i,x))
    title=[]
    if picks:
        longest=max(len(str(x["values"][1])) for _,x in picks)
        items=[(i,x) for i,x in picks if len(str(x["values"][1]))==longest or (k!="sales" and x["values"][2] and x["values"][2] in text)]
        title.append("名称或编号匹配")
    filters=[
        ("未跟进|待跟进","未跟进",lambda i,x:x["flag"] and str(i) not in done),
        ("异常|核查项|超线|催办","核查项",lambda i,x:bool(x["flag"]))
    ]
    if k=="expense":filters.extend([("重复","重复票号",lambda i,x:"重复" in x["flag"]),("缺失|缺少|无票","缺少票号",lambda i,x:"缺少" in x["flag"]),("超额","超额",lambda i,x:"单笔超额" in x["flag"])])
    if k=="debt":filters.extend([("逾期","逾期",lambda i,x:"逾期 " in x["values"][-1]),("未结清","未结清",lambda i,x:x["values"][6]>0)])
    if k=="sales":filters.extend([("下降|减少","销售下降",lambda i,x:x["values"][4]<0),("增长|增加","销售增长",lambda i,x:x["values"][4]>0)])
    for pattern,label,fn in filters:
        if re.search(pattern,text):
            items=[(i,x) for i,x in items if fn(i,x)]
            title.append(label)
    match=re.search(r"(?:前|top\s*)(\d{1,3}|[一二三四五六七八九十])",text,re.I)
    if match or re.search("最高|最大|最多|最低|最少",text):
        z=match[1] if match else "1"
        n=int(z) if z.isdigit() else "一二三四五六七八九十".index(z)+1
        asc=bool(re.search("最低|最少|下降|减少",text))
        items=sorted(items,key=lambda pair:pair[1]["values"][base],reverse=not asc)[:n]
        title.append(f'{v["cols"][base]}{"升序" if asc else "降序"}前 {n} 项')
    if not title and not re.search("合计|总额|总计|所有|全部",text):
        raise ValueError("请使用部门、票号、客户名或下方推荐问题。当前只查本报告的金额和记录。")
    total=sum((Decimal(str(x["values"][base])) for i,x in items),Decimal(0))
    lead=items[0][1]["values"] if items else None
    msg=f'{len(items)} 条记录，{v["cols"][base]}合计 {total:,.2f} 元。'
    if lead:msg+=f'首条为{lead[1]}，{v["cols"][base]} {lead[base]:,.2f} 元。'
    return {"indices":[i for i,x in items],"answer":msg,"criteria":" · ".join(title) or "全部记录"}

