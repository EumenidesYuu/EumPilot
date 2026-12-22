import re,unicodedata
from collections import Counter
from difflib import SequenceMatcher
from sales import tool
RULE=dict(title="商品匹配",cols=["平台","商品编号","商品名称","规格"],limit=85,unit="%",rule="候选相似度下限 ",desc="核对商品名称和规格，匹配内部 SKU。")
MASTER=["SKU","标准名称","规格"]
EXAMPLE=[["天猫","A01","热敏标签纸","80 mm"],["京东","B02","包装纸箱","小号"],["抖音","C03","封箱胶带","45mm"],["天猫","A04","封口袋","大号"],["京东","B05","缓冲袋","中号"]]
CATALOG=[["LB-03","热敏标签纸","80mm"],["BX-01","瓦楞纸箱","小号"],["TP-05","封箱胶带","48mm"],["BG-04","封口袋","大号"],["BG-07","封口袋","大号"],["BG-09","缓冲袋","中号"]]
def norm(t):
    return re.sub(r"[\s·，,]+","",unicodedata.normalize("NFKC",t).casefold()).replace("毫米","mm").replace("×","x")
def parse(grid,master=False):
    from office import clean
    if not isinstance(grid,list) or not 1<=len(grid)<=500:raise ValueError("每张商品表限 1 至 500 行")
    seen=set();out=[]
    for i,row in enumerate(grid,2):
        if not isinstance(row,list) or len(row)!=(3 if master else 4):raise ValueError("商品字段数量有误")
        vals=list(map(clean,row))
        if not any(vals):continue
        key=tuple(vals[:1 if master else 2])
        if key in seen or any(not norm(v) or v.startswith("=") for v in vals):
            raise ValueError(("SKU 主档" if master else "平台商品")+f"第 {i} 行有空值、公式或重复编号")
        seen.add(key);out.append([i,*vals])
    if not out:raise ValueError("商品表无数据")
    return out
@tool
def match_sku(records:dict,limit:int)->dict:
    """Rank same-spec catalogue candidates. Do not write to the ERP."""
    choices=[(r,norm(r[2]),norm(r[3])) for r in records["master"]]
    rows=[];counts=Counter()
    for line,platform,code,name,spec in records["items"]:
        n,v=norm(name),norm(spec)
        same=[];conflict=[]
        for r,t,u in choices:
            if u!=v:
                if n==t:conflict.append(r[1]+" "+r[3])
                continue
            if re.findall(r"\d+(?:\.\d+)?",n)!=re.findall(r"\d+(?:\.\d+)?",t):continue
            score=SequenceMatcher(None,n,t,autojunk=False).ratio()
            same.append((score,r))
        same.sort(key=lambda pair:-pair[0])
        best,r=same[0] if same else (0,None)
        exact=r and norm(r[2])==n
        close=len(same)>1 and best-same[1][0]<.05
        flag=("规格冲突" if conflict else "无匹配") if not r or best*100<limit else "多候选" if close else "" if exact else "名称待核"
        counts[flag]+=1
        picked=r[1] if not flag else "—"
        proof=f"平台表第 {line} 行。名称和规格经全半角、空格与单位归一化。"
        proof+=" 同规格候选 "+"；".join(f"主档第 {x[0]} 行 {x[1]} {x[2]} {x[3]}（{s:.1%}）" for s,x in same[:3]) if same else " 无同规格候选。"
        if conflict:proof+="。同名异规格 "+"、".join(conflict[:3])
        proof+="。仅唯一明确匹配给出 SKU，近似项需确认。"
        rows.append(dict(values=[line,platform,code,name,spec,picked,f"{best:.1%}" if r else "—"],flag=flag,proof=proof,draft=f"请为 {platform} {code} {name} {spec} 复核主档并记录正确 SKU。" if flag else ""))
    pending=len(rows)-counts[""]
    return dict(cols=["来源行","平台","商品编号","商品名称","规格","匹配 SKU","同规格最高相似度"],rows=rows,metrics=[["明确匹配",str(counts[""])+" 项"],["需人工复核",str(pending)+" 项"],["规格冲突",str(counts["规格冲突"])+" 项"]],summary=f"比对 {len(rows)} 个平台商品与 {len(choices)} 条主档。明确匹配 {counts['']} 项，待核实 {pending} 项。名称相似度用于候选排序，规格冲突、近似名称及多候选不自动绑定。")

