"""Shared-state supervisor with guarded delegation and exact financial checks."""
from typing import TypedDict,Literal
from pydantic import BaseModel,ConfigDict,Field
from datetime import date,timedelta
from warehouse import conn,table
from collections import defaultdict
import math,time,json

class Request(BaseModel):
    model_config=ConfigDict(extra="forbid")
    kind:Literal["buy","profit"]
    source:str="demo"
    month:str="2026-11"
    prior:str="2026-10"
    budget:int=Field(default=50000,ge=0,le=10000000)
    safety:int=Field(default=5,ge=0,le=60)
    deadline:int=Field(default=7,ge=1,le=30)
    policy:Literal["cost","speed"]="cost"
    smart:bool=False
    instruction:str=Field(default="",max_length=160)

class Routing(BaseModel):
    first:Literal["forecast","inventory","audit"]
    reason:str=Field(max_length=120)
class Sourcing(BaseModel):
    tie:Literal["cost","reliability"]
    reason:str=Field(max_length=120)

class Allocation(BaseModel):
    strategy:Literal["coverage","volume"]
    reason:str=Field(max_length=120)
class Investigation(BaseModel):
    focus:Literal["wh","sku"]
    reason:str=Field(max_length=120)
class State(TypedDict,total=False):
    inputs:dict
    forecast:dict
    inventory:dict
    buy:dict
    audit:dict
    analysis:dict
    breakdown:dict
    verdict:dict
    result:dict
    route:str
    cycles:int

def forecast(db,batch="demo"):
    if batch!="demo":
        from supply import ready
        if not ready(db,batch):raise ValueError("采购需要联动批次")
        end=date.fromisoformat(db.execute("select last from sources where id=?",(batch,)).fetchone()[0])
        return {sku:4*w+m for sku,w,m in db.execute("""select sku,sum(case when day>=? then qty else 0 end),sum(qty)
          from uploads where batch=? and day>=? and refund=0 group by sku""",(str(end-timedelta(days=6)),batch,str(end-timedelta(days=27))))}

    # 50% last week, 50% trailing four weeks, rational numerator / 56.
    return {sku:4*w+m for sku,w,m in db.execute("""select sku,sum(case when day>='2026-11-24' then qty else 0 end),sum(qty)
        from orders where day>='2026-11-03' and refund=0 group by sku""")}
def inventory(db,batch="demo"):
    if batch!="demo":
        return {s:[name,total-lock,transit] for s,name,total,lock,transit in db.execute("select sku,name,total,locked,transit from s5_stock where batch=?",(batch,))}

    return {s:[name,total-lock,transit] for s,name,total,lock,transit in db.execute("select * from stock")}
def source(db,state,priority):
    req=state["inputs"];fc=state["forecast"];inv=state["inventory"]
    offers=defaultdict(list)
    quote_rows=db.execute("select sku,vendor,price,moq,freight,lead,NULL from s5_quotes where batch=? order by sku,vendor",(req["source"],)) if req.get("source","demo")!="demo" else db.execute("""select o.*,v.rate from offers o join
        (select vendor,avg(delay=0) rate from purchases group by vendor) v using(vendor)""")
    for s,v,price,moq,freight,lead,rate in quote_rows:
        offers[s].append([v,price,moq,freight,lead,rate])
    proposals=[];blocked=[]
    selection=set(req.get("selected_skus",[]))
    if "selected_skus" in req and not selection:
        raise ValueError("商品范围为空，采购已停止")
    for s,demand in fc.items():
        if selection and s not in selection:continue
        name,avail,transit=inv[s]
        # Fixed coverage horizon for all quotes, so a longer lead cannot change the requested quantity.
        target=(demand*(req["safety"]+req["deadline"])+55)//56
        gap=target-avail-transit
        if gap<=0:continue
        options=[]
        for v,price,moq,fee,lead,rate in offers[s]:
            qty=max(moq,gap)
            options.append(dict(vendor=v,unit=price,moq=moq,fee=fee,lead=lead,rate=round(rate*100,1) if rate is not None else None,qty=qty,total=qty*price+fee,eligible=lead<=req["deadline"]))
        options.sort(key=lambda x:(not x["eligible"],x["lead"] if req["policy"]=="speed" else x["total"],-(x["rate"] or 0) if priority=="reliability" else x["total"],x["total"],x["lead"]))
        row=dict(sku=s,name=name,available=avail,transit=transit,daily=round(demand/56,3),numerator=demand,target=target,gap=gap,cover=round(56*avail/demand,2),options=options)
        best=options[0]
        if best["eligible"]:proposals.append({**row,**best})
        else:blocked.append({**row,"why":"交期不满足"})
    proposals.sort(key=lambda r:(r["cover"],-r["daily"],r["sku"]))
    return dict(chosen=proposals,held=blocked,total=sum(r["total"] for r in proposals))
def replan(buy,budget):
    chosen=[];held=list(buy["held"]);remain=budget
    for row in buy["chosen"]:
        # Try a lower landed cost before deferring the line.
        options=[x for x in row["options"] if x["eligible"] and x["total"]<=remain]
        if options:
            alt=options[0];chosen.append({**row,**alt});remain-=alt["total"]
        else:held.append({**row,"why":"剩余预算不足"})
    return dict(chosen=chosen,held=held,total=budget-remain,original=buy["total"])
def period(db,req,key):
    name,where,args=table("orders",req["source"])
    d=date.fromisoformat(req[key]+"-01")
    end=(d.replace(day=28)+timedelta(days=4)).replace(day=1)
    sql=f"""select platform,count(*),sum(paid),sum(refund),sum(cost),sum(fee),sum(ship)
        from {name} where {where} and day>=? and day<? group by platform"""
    rows={r[0]:list(r[1:]) for r in db.execute(sql,args+[d.isoformat(),end.isoformat()])}
    if not rows:raise ValueError(req[key]+" 没有订单，请选择有数据的月份")
    return rows
def audit(db,req):
    if req["prior"]>=req["month"]:raise ValueError("对比月份应早于分析月份")
    old,new=[period(db,req,k) for k in ("prior","month")]
    def total(rows):return [sum(z) for z in zip(*rows.values())]
    a,b=total(old),total(new)
    profit=lambda x:x[1]-sum(x[2:])
    return dict(old=old,new=new,a=a,b=b,previous=profit(a),current=profit(b),delta=profit(b)-profit(a))
def attribute(data):
    def impact(x,y):return [y[1]-x[1]]+[x[j]-y[j] for j in range(2,6)]
    rows=[]
    for key in sorted(set(data["new"])|set(data["old"])):
        a=data["old"].get(key,[0]*6);b=data["new"].get(key,[0]*6)
        v=impact(a,b)
        rows.append(dict(name=key,impact=v,total=sum(v),before=a,after=b))
    factors=impact(data["a"],data["b"])
    if sum(row["total"] for row in rows)!=data["delta"] or sum(factors)!=data["delta"]:raise ValueError("贡献未平，请复核源数据")
    return dict(rows=sorted(rows,key=lambda x:x["total"]),factors=factors)
def run(path,params,emit,ask):
    def trace(role,tool,fn,describe):
        def wrapper(st):
            start=time.monotonic()
            emit(role,tool,"运行中","",0)
            out=fn(st)
            emit(role,tool,"完成",describe(out),round((time.monotonic()-start)*1000))
            return out
        return wrapper
    def supervisor(st):
        req=st["inputs"];reason="按工具依赖选择下一步"
        if "result" in st:return {"route":"end"}
        if req["kind"]=="profit":
            next_step="audit" if "audit" not in st else "analysis" if "analysis" not in st else "drill" if "breakdown" not in st else "report"
            if next_step=="analysis":reason="已确认利润"+("下降" if st["audit"]["delta"]<0 else "未下降")+"，核对变化来源"
        elif "inventory" not in st and "forecast" not in st:
            next_step="forecast"
            if req["smart"]:
                choice=ask("主管","仅决定采购时先核库存 inventory 还是先预测销量 forecast。输出 JSON first 和 reason。不得调整预算。",req["instruction"] or "生成采购计划",Routing)
                if choice and choice.first in ("inventory","forecast"):next_step=choice.first;reason="模型建议 · "+choice.reason
                else:reason="规划不可用，按本地依赖执行"
        elif "inventory" not in st:next_step="inventory"
        elif "forecast" not in st:next_step="forecast"
        elif "buy" not in st:next_step="buy"
        elif "verdict" not in st or st.get("cycles",0)>st["verdict"]["round"]:next_step="finance"
        elif not st["verdict"]["ok"]:
            if st.get("cycles",0)>=1:raise ValueError("复核超预算，停止生成申请")
            next_step="replan";reason="超出预算，退回采购重新分配"
        else:next_step="report"
        emit("Supervisor","route","决策",reason+" → "+next_step,0)
        return {"route":next_step}
    def fetch(func,*args):
        with conn(path) as db:return func(db,*args)
    def buyer(st):
        pref="reliability"
        if params["smart"] and params.get("source","demo")=="demo":
            choice=ask("采购","在相同首选条件下，选择以到岸价 cost 或准时率 reliability 作为并列排序规则。输出 JSON tie、reason。",params["instruction"]+" 首选 "+params["policy"],Sourcing)
            if choice:
                pref=choice.tie;emit("采购","tie_break","决策",pref+" · "+choice.reason,0)
        if params.get("source","demo")!="demo":pref="cost"
        return {"buy":fetch(source,st,pref)}
    def financial(st):
        b=st["buy"];req=st["inputs"]
        total=sum(r["qty"]*r["unit"]+r["fee"] for r in b["chosen"])
        if total!=b["total"] or any(r["qty"]<max(r["gap"],r["moq"]) or r["lead"]>req["deadline"] for r in b["chosen"]):raise ValueError("报价与采购约束不一致")
        return {"verdict":{"ok":total<=req["budget"]*100,"round":st.get("cycles",0),"total":total}}
    def negotiate(st):
        request=params["instruction"]
        policy="volume" if any(t in request for t in ("热销优先","销量优先","优先热销","优先保障热销")) else "coverage"
        if params["smart"]:
            decision=ask("主管","财务驳回超预算方案。按用户偏好选择 coverage 可售天数短优先，或 volume 高销量优先。缺省 coverage。仅返回 JSON strategy 和 reason。",request or "按常规优先级重新分配",Allocation)
            if decision:
                policy=decision.strategy
                emit("主管","allocate","决策",policy+" · "+decision.reason,0)
        buy=st["buy"]
        if policy=="volume":buy={**buy,"chosen":sorted(buy["chosen"],key=lambda x:(-x["numerator"],x["cover"],x["sku"]))}
        allocation=replan(buy,params["budget"]*100)
        allocation["priority"]=policy
        return {"buy":allocation,"cycles":1}
    def drill(st):
        channel=st["analysis"]["rows"][0 if st["audit"]["delta"]<0 else -1]["name"]
        field="wh" if "仓" in params["instruction"] else "sku"
        if params["smart"]:
            decision=ask("运营","选择变化贡献最大的平台内的下钻方向。按仓库 wh 或商品 sku。仅返回 JSON focus 和 reason。",params["instruction"] or "分析贡献利润",Investigation)
            if decision:
                field=decision.focus
                emit("运营","focus","决策",field+" · "+decision.reason,0)
        name,where,args=table("orders",params["source"])
        q=f"""select {field},sum(case when substr(day,1,7)=? then paid-refund-cost-fee-ship else 0 end),
            sum(case when substr(day,1,7)=? then paid-refund-cost-fee-ship else 0 end)
            from {name} where {where} and platform=? and substr(day,1,7) in (?,?) group by {field}"""
        months=[params["prior"],params["month"]]
        with conn(path) as db:rows=db.execute(q,months+args+[channel]+months).fetchall()
        rows.sort(key=lambda v:v[2]-v[1],reverse=st["audit"]["delta"]>=0)
        return {"breakdown":{"focus":field,"channel":channel,"detail":rows[:8]}}
    def report(st):
        if params["kind"]=="buy":return {"result":st["buy"]}
        return {"result":{**st["audit"],**st["analysis"],**st["breakdown"]}}
    from langgraph.graph import StateGraph,START,END
    graph=StateGraph(State)
    graph.add_node("supervisor",supervisor);graph.add_edge(START,"supervisor")
    routes={"end":END}
    def add(key,role,tool,fn,describe):
        routes[key]=key
        graph.add_node(key,trace(role,tool,fn,describe));graph.add_edge(key,"supervisor")
    add("forecast","销售","forecast_demand",lambda st:{"forecast":fetch(forecast,params.get("source","demo"))},lambda o:f"近 7 天与 28 天日均销量各占一半，{len(o['forecast'])} 项有销量")
    add("inventory","仓储","available_stock",lambda st:{"inventory":fetch(inventory,params.get("source","demo"))},lambda o:f"核对 {len(o['inventory'])} 个 SKU 的可用与在途库存")
    add("buy","采购","compare_quotes",buyer,lambda o:f"逐项比较可用报价，{len(o['buy']['chosen'])} 项满足交期，{len(o['buy']['held'])} 项待处理")
    add("finance","财务","check_budget",financial,lambda o:f"含运费 ¥{o['verdict']['total']/100:,.2f}，"+("通过预算检查" if o["verdict"]["ok"] else "超出预算"))
    add("replan","采购","reallocate",negotiate,lambda o:f"调整后保留 {len(o['buy']['chosen'])} 项，暂缓 {len(o['buy']['held'])} 项")
    add("audit","财务","verify_periods",lambda st:{"audit":fetch(audit,params)},lambda o:f"两期贡献利润变化 ¥{o['audit']['delta']/100:+,.2f}")
    add("analysis","运营","attribute_profit",lambda st:{"analysis":attribute(st["audit"])},lambda o:f"{len(o['analysis']['rows'])} 个平台与五项金额完成勾稽")
    add("drill","运营","drill_down",drill,lambda o:o["breakdown"]["channel"]+" · "+("商品" if o["breakdown"]["focus"]=="sku" else "仓库")+"贡献明细")
    add("report","复核","assemble_report",report,lambda o:"保存结果与计算依据，等待人工复核")
    graph.add_conditional_edges("supervisor",lambda s:s["route"],routes)
    return graph.compile().invoke({"inputs":params})["result"]

