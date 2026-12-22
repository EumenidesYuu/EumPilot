"""Local commerce tools. Monetary arithmetic uses integer fen."""
from collections import defaultdict, Counter
import re
from sales import tool
from decimal import Decimal

def money(fen):
    return f"{Decimal(fen)/100:,.2f}".removesuffix(".00")+" 元"


SCHEMAS={
 "stock":dict(title="库存预警",cols="仓库 SKU 商品规格 现存量 锁定量 交期内在途 近7天销量 采购交期".split(),limit=3,unit="天",rule="安全库存覆盖 ",desc="按仓库和规格估算缺口，生成补货清单。"),
 "recon":dict(title="自动对账",cols="平台 店铺 订单号 实付金额 退款金额 平台费用".split(),limit=0,unit="分",rule="允许单笔差额不超过 ",desc="比对订单与平台流水，找出少收、重复和漏单。")}
BILL=dict(cols="平台 店铺 订单号 流水号 入账净额".split())
ALL={**SCHEMAS,"bill":BILL}
ALIASES={"仓库":["仓库名称","仓库编码"],"SKU":["商品编码","商家编码","sku","SKU编码"],"商品规格":["商品名称","规格名称"],"现存量":["实际库存","在库数量","账面库存"],"锁定量":["占用库存","锁定库存"],"近7天销量":["近七天销量","7日销量"],"采购交期":["交期(天)","采购交期(天)","采购交期（天）"],"店铺":["店铺名称"],"订单号":["平台订单号","商家订单号"],"实付金额":["买家实付","实付"],"平台费用":["平台佣金","手续费"],"流水号":["交易流水号","结算流水号"],"入账净额":["结算净额","净入账金额"]}
def sample(k):
    if k=="stock":
        rows=[["南京仓","BX-01","瓦楞纸箱 · 小号",38,12,10,84,4],["南京仓","BX-02","瓦楞纸箱 · 中号",20,20,0,35,2],["杭州仓","BX-01","瓦楞纸箱 · 小号",140,20,0,42,4],["南京仓","LB-03","热敏标签 · 80mm",12,2,60,56,3],["苏州仓","BG-04","封口袋 · 大号",300,0,0,0,5],["苏州仓","TP-05","封箱带 · 48mm",50,8,0,55,5]]
    else:
        rows=[]
        for no,(p,shop,order,flows) in enumerate([
            ("天猫","华东店",(120,20,5),[110,-15]),("京东","办公店",(200,0,10),[180]),("抖音","包装店",(90,10,2),[80]),("拼多多","直销店",(50,0,1),[]),("天猫","华东店",None,[38]),("京东","办公店",(100,0,4),[96,96]),("抖音","包装店",(160,0,4),[156])],1):
            key=[p,shop,f"DD-{no:04}"]
            if k=="recon" and order: rows.append(key+list(order))
            if k=="bill":
                for j,val in enumerate(flows):rows.append(key+[f"LS-{no}"+str(0 if no==6 else j),val])
    return [ALL[k]["cols"],*rows]

def normalize(k,grid):
    from office import clean,cents
    if not isinstance(grid,list) or not 1<=len(grid)<=500:raise ValueError("每表限 1 至 500 行")
    out=[];seen=set()
    for n,line in enumerate(grid,2):
        try:
            if not isinstance(line,list) or len(line)!=len(ALL[k]["cols"]):raise ValueError("字段数量不匹配")
            row=list(map(clean,line))
            if not any(row):continue
            for name,v in zip(ALL[k]["cols"],row):
                if not v or v.startswith("="):raise ValueError(name+" 请填具体值，零值请填 0")
            if k=="stock":
                key=tuple(row[:2])
                if key in seen:raise ValueError("同仓 SKU 重复，请先按规格汇总")
                seen.add(key)
                if any(not re.fullmatch("[0-9]{1,8}",v) for v in row[3:]):raise ValueError("数量和交期须为非负整数")
                data=[*row[:3],*map(int,row[3:])]
                if data[4]>data[3]:raise ValueError("锁定量大于现存量，请核对库存")
            else:
                for code in row[2:(4 if k=="bill" else 3)]:
                    if re.fullmatch(r"\d+\.0+|\d+(\.\d+)?[eE][+-]?\d+",code):raise ValueError("编号请按文本导入")
                if k=="bill":
                    val=row[4]
                    data=[*row[:4],-cents(val[1:]) if val.startswith("-") else cents(val)]
                else:
                    data=[*row[:3],*map(cents,row[3:])]
                    if data[4]>data[3]:raise ValueError("退款超过实付，请核实口径")
            out.append([n,*data])
        except ValueError as e:
            raise ValueError({"stock":"库存","recon":"订单","bill":"流水"}[k]+f"表第 {n} 行，{e}") from e
    if not out:raise ValueError("没有有效记录")
    return out

@tool
def stock_alert(records:list[list],limit:int)->dict:
    """Calculate per-warehouse replenishment using seven days of unit sales."""
    rows=[];total=0
    for n,wh,sku,name,qty,locked,transit,sales,days in records:
        avail=qty-locked
        target=(sales*(days+limit)+6)//7
        gap=max(0,target-avail-transit)
        total+=gap
        flag="缺货" if avail==0 and sales else "需补货" if gap else "在途待核" if avail<target else "无动销" if not sales and qty else ""
        proof=f"库存表第 {n} 行 · {wh} / {sku}。可用 {qty} − {locked} = {avail} 件。目标向上取整（{sales} ÷ 7 ×（交期 {days} + 安全 {limit} 天））= {target} 件。扣除可用 {avail} 件和交期内在途 {transit} 件后，缺口 {gap} 件。"
        action=f"建议补 {gap} 件，先核实采购批量和到货日。" if gap else "请核查在途到货日及能否调拨。" if sales else "近 7 天无销量，请核查是否停销或缺少销售数据。"
        rows.append(dict(values=[n,wh,sku,name,avail,transit,target,gap],flag=flag,proof=proof,draft=f"{wh} {sku} {name}，{action}" if flag else ""))
    rows.sort(key=lambda x:(x["flag"]!="缺货",-x["values"][-1],not x["flag"]))
    needs=sum(r["values"][-1]>0 for r in rows)
    return dict(cols="来源行 仓库 SKU 商品规格 可用 在途 目标 建议补货".split(),rows=rows,metrics=[["当前缺货",str(sum(x["flag"]=="缺货" for x in rows))+" 项"],["需采购",f"{needs} 项"],["建议补货",f"{total:,} 件"]],summary=f"检查 {len(rows)} 个仓库与 SKU 组合，按近 7 天日均销量、采购交期和 {limit} 天安全库存计算，{needs} 项共需补 {total:,} 件。已扣除锁定量，仅计入交期内预计到货。未考虑促销和起订量，请采购复核。")

@tool
def reconcile(records:dict,limit:int)->dict:
    """Reconcile ERP orders and signed settlement entries by platform, store and order ID."""
    from office import amount
    left=defaultdict(list);right=defaultdict(list);flows=Counter()
    for r in records["orders"]:left[tuple(r[1:4])].append(r)
    for r in records["bill"]:
        right[tuple(r[1:4])].append(r);flows[r[1],r[2],r[4]]+=1
    rows=[];absolute=0;net=0;matched=0;compared=0
    for key in dict.fromkeys([*left,*right]):
        a,b=left[key],right[key]
        dup=any(flows[r[1],r[2],r[4]]>1 for r in b)
        expected=a[0][4]-a[0][5]-a[0][6] if len(a)==1 else None
        actual=sum(r[5] for r in b) if b and not dup else None
        diff=None
        flags=[]
        if len(a)>1:flags.append("重复订单")
        if dup:flags.append("重复流水")
        if not a:flags.append("仅流水")
        if not b:flags.append("仅订单")
        if not flags:
            diff=actual-expected;compared+=1;net+=diff;absolute+=abs(diff)
            if abs(diff)>limit:flags.append("少收" if diff<0 else "多收")
            else:matched+=1
        ref=lambda arr: "、".join(str(r[0]) for r in arr) or "—"
        src=f"订单 {ref(a)} / 流水 {ref(b)}"
        proof=src+"。"+"；".join(f"实付 {money(r[4])} − 退款 {money(r[5])} − 费用 {money(r[6])}" for r in a)+"。"+"；".join(f"{r[4]} 入账 {money(r[5])}" for r in b)
        proof+=f"。净入账减应收为 {money(diff)}，容差 {limit} 分。" if diff is not None else "。单边或重复记录不计入可比差额。"
        val=lambda x:amount(x) if x is not None else "—"
        action="请核对结算周期、退款和扣费。" if diff is not None else "请回查两表原始记录及流水唯一性。"
        flag="、".join(flags)
        rows.append(dict(values=[src,*key,val(expected),val(actual),val(diff)],flag=flag,proof=proof,draft=" / ".join(key)+" "+flag+(" "+money(abs(diff)) if diff is not None else "")+"，"+action if flag else ""))
    rows.sort(key=lambda x:(not x["flag"],x["flag"]))
    return dict(cols=["来源行","平台","店铺","订单号","应收（元）","净入账（元）","差额（元）"],rows=rows,metrics=[["核对通过",f"{matched} / {len(rows)}"],["待复核",f"{len(rows)-matched} 笔"],["绝对差额合计",money(absolute)]],summary=f"{len(records['orders'])} 行订单与 {len(records['bill'])} 行流水按平台、店铺和订单号匹配。{compared} 笔可比，净差额 {money(net)}，绝对差额合计 {money(absolute)}（含容差内差异）。单边和重复项共 {len(rows)-compared} 笔，单独复核。")

def query(s,text,done):
    if not text:raise ValueError("请输入查询内容")
    rows=s["view"]["rows"]
    q=text.strip()
    def hit(i,r):
        if q=="待跟进":return r["flag"] and str(i) not in done
        if q=="需采购" and s["spec"]["kind"]=="stock":return r["values"][-1]>0
        if q=="核对通过" and s["spec"]["kind"]=="recon":return not r["flag"]
        return q.lower() in " ".join(map(str,[r["flag"],*r["values"]])).lower()
    ids=[i for i,r in enumerate(rows) if hit(i,r)]
    msg=f"找到 {len(ids)} 项"
    if s["spec"]["kind"]=="stock":msg+=f"，建议补货 {sum(rows[i]['values'][-1] for i in ids)} 件"
    return dict(indices=ids,criteria=q,answer=msg)

