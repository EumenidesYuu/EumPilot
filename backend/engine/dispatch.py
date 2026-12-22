"""Planning and tool adapters for the single OfficePilot assistant."""
import re,os,json,uuid
from datetime import date,timedelta
from planning import parse_limits,FIELDS
from typing import Literal
from pydantic import BaseModel,Field,ConfigDict,ValidationError
from fastapi import HTTPException
import ops,bi,team,office
from metrics_bi import METRICS
from warehouse import conn

EXTRA={"bi":"智能问数","buy":"采购比价","profit":"利润归因"}
TOOLS={"bi":"Text2SQL","buy":"compare_quotes","profit":"attribute_profit"}
class Item(BaseModel):
    model_config=ConfigDict(extra="forbid")
    kind:Literal["bi","profit","buy","stock","sales","sku","expense","recon","debt"]
    question:str=Field("",max_length=160)
    metric:str=Field("",max_length=24)
    prior:str=Field("2026-10",pattern=r"^20\d\d-(0[1-9]|1[0-2])$")
    month:str=Field("2026-11",pattern=r"^20\d\d-(0[1-9]|1[0-2])$")
    budget:int=Field(20000,ge=0,le=10000000)
    safety:int=Field(5,ge=0,le=60)
    deadline:int=Field(7,ge=1,le=30)
    policy:Literal["cost","speed"]="cost"
    linked:bool=False
    limit:int=Field(0,ge=0,le=999999999)
class Bundle(BaseModel):
    model_config=ConfigDict(extra="forbid")
    items:list[Item]=Field(min_length=1,max_length=9)
    source:str=Field("demo",max_length=80)

def parse_months(text):
    today=date.today().replace(day=1)
    months=[]
    year=today.year
    for token in re.finditer(r'(?:(\d{4})[年/-])?(\d{1,2})月|(\d{4})-(\d{2})|上上个月|上个月|上月|本月|这个月',text):
        if token[2] or token[4]:
            year=int(token[1] or token[3] or year)
            m=date(year,int(token[2] or token[4]),1)
        else:
            m=today
            for _ in range(token[0].count("上")):m=(m-timedelta(days=1)).replace(day=1)
        months.append(m)
    if not months:
        raise ValueError("请指定分析月份，例如「分析2026年11月利润变化」，默认与上月比较。")
    if len(months)>2 or (len(months)==2 and months[0]==months[1]):
        raise ValueError("请指定一个分析月或两个不同的月份。")
    last=max(months)
    prev=min(months) if min(months)<last else (last-timedelta(days=1)).replace(day=1)
    return prev.isoformat()[:7],last.isoformat()[:7]

def rules(text,patterns):
    out={};unknown=[]
    text=re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))","",text)
    pieces=re.split(r'[，,；;。\n]|然后|接着|并且|并(?=查|分析|做|核|按|给|生成|对|匹配|检查|制定|规划|为|采购|比价|统计)|再(?=查|分析|做|核|按|给|生成|对|匹配|检查|制定|规划|为|采购|比价|只|统计)',text)
    def add(k,**kw):
        if k not in out:out[k]=Item(kind=k,**kw)
        elif k=='bi' and out[k].question!=kw['question']:raise ValueError("一次计划支持一个问数问题，请合并条件或分开提问")
    purchase_pattern = "采购|比价|供应商|补货建议|补货计划|补货方案"
    if re.search("预算|交期|到货",text):
        purchase_pattern += "|补货"
    buy=bool(re.search(purchase_pattern,text))
    if re.search("利润|赚钱|挣钱|亏钱|亏损|归因",text) and bi.daily_scope(text):
        raise ValueError(bi.DAILY_HINT)
    if re.search("亏钱|亏损",text):
        raise ValueError("请指定月份并查询「各平台贡献利润」，负值表示该口径下亏损。")
    for raw in pieces:
        p=re.sub(r'^(?:先|再|同时|另外|顺便|最后|并|然后|帮我)+','',raw.strip()).strip()
        if not p:continue
        p=bi.normalize_question(p)
        isbuy=re.search(purchase_pattern,p)
        isprofit=re.search("归因|利润.*(?:下降|减少|变化|下滑|增长|对比|环比|分析|原因|为什么)|(?:对比|分析|为什么).*利润",p)
        isbi=any(t in p.lower() for m in METRICS for t in m.terms) or "利润" in p or "问数" in p
        if isprofit and not re.search("排名|排行|最高|最低|前[一二三四五六七八九十0-9]",p):
            if re.search("抖音|抖店|天猫|京东|1688|拼多多|净利|毛利|利润率|本周|上周|同比|季度|最近|过去",p):
                raise ValueError("利润归因仅支持全部平台的两个月贡献利润。单平台可问「抖音按月贡献利润」。")
            prior,month=parse_months(p)
            add("profit",prior=prior,month=month,question=p)
        elif isbi and not (isbuy and not re.search(r'前[一二三四五六七八九十\d]|最高|查询',p)):
            question=re.split(r'并|再|然后|为这些|给这些',p)[0].replace("智能问数","").replace("问数","").strip(" ：:")
            add("bi",question=question,metric="profit" if "贡献利润" in question else "")
        if isbuy:add("buy",question=p)
        matched=False
        for k,pat in patterns.items():
            if k=="sales" and (isbi or isprofit) and "周报" not in p:continue
            if k=="sku" and (isbi or isbuy) and not re.search("匹配|映射",p):continue
            if k=="stock" and buy and (isbuy or "安全库存" in p) and not re.search("预警|检查库存|查库存",p):continue
            if re.search(pat,p,re.I) or (k in ("sales","stock","recon") and re.search("经营总览|业务总览|全流程|经营复盘",p)):
                spec=office.SCHEMAS[k]
                v=re.search(r'(?<![\d.])(\d{1,9})\s*'+re.escape(spec["unit"]),p)
                add(k,limit=int(v[1]) if v else spec["limit"]);matched=True
        if not (matched or isprofit or isbi or isbuy or (buy and re.search("预算|交期|安全库存|天内|到货|交货|送达|优先|元",p))):
            unknown.append(p)
    if "buy" in out:
        if "成本优先" in text and re.search("交期优先|最快|尽快",text):
            raise ValueError("请只选择一个采购优先条件，成本优先或交期优先。")
        item=out["buy"]
        for key,value in parse_limits(text).items():
            setattr(item,key,value)
        item.policy="speed" if re.search("交期优先|最快|尽快",text) else "cost"
        item.linked=bool(re.search("这些|上述|这批|这几|仅对|只给|按排名|为它们|针对它们",text))
        if item.budget>10000000 or not 0<=item.safety<=60 or not 1<=item.deadline<=30:
            raise ValueError("预算上限 1000 万元，安全库存 0–60 天，交期 1–30 天")
    return list(out.values()),unknown

def compose(a,text,smart,patterns):
    if not text:raise ValueError("请填写需要处理的任务")
    mode="本地规划"
    items,unknown=rules(text,patterns)
    purchase = next((i for i in items if i.kind=="buy"),None)
    defaults = [label for key,label in FIELDS.items() if key not in purchase.model_fields_set] if purchase else []
    if smart and a.model:
        try:
            msg='仅输出 JSON {"items":[{"kind":"bi","question":"各商品销量前5"},{"kind":"buy","linked":true,"budget":20000}]}。只选择明确要求的步骤，每类最多一次。bi 订单汇总或排行，question 保留筛选条件。profit 两月贡献利润归因，prior/month 格式 YYYY-MM。buy 采购预算元、safety 安全天数、deadline 交期天数，明确要求仅采购上一步商品才 linked。其余 stock库存预警、sales销售周报、recon对账、sku匹配、expense报销、debt应收均用limit阈值。不得下单、发送或替用户审批。'
            r=ops.call("统一规划",os.environ["MODEL_URL"],headers={"Authorization":"Bearer "+os.environ["MODEL_KEY"]},json=dict(model=os.environ["MODEL_NAME"],messages=[dict(role="system",content=msg),dict(role="user",content=text)]),timeout=15)
            proposed=Bundle.model_validate_json(r.json()["choices"][0]["message"]["content"]).items
            # Explicitly parsed constraints take precedence over a model suggestion.
            fixed={i.kind:i for i in items}
            if any(i.kind in ("buy","profit") and i.kind not in fixed for i in proposed):raise ValueError()
            if len(set(i.kind for i in proposed))!=len(proposed) or not set(fixed).issubset({i.kind for i in proposed}):raise ValueError()
            items=[fixed.get(i.kind,i) for i in proposed]
            for it in items:
                if it.kind not in EXTRA and "limit" not in it.model_fields_set:it.limit=office.SCHEMAS[it.kind]["limit"]
            mode="模型规划 · 本地约束校验"
        except Exception:mode="模型不可用或计划不完整 · 本地规划"
    if not items:raise ValueError("请说明要查的指标、采购需求、利润变化或要核查的表格")
    if "buy" in [i.kind for i in items] and re.search("这些|上述|这批|这几|仅对|只给|按排名|为它们|针对它们",text):
        for item in items:
            if item.kind=="buy":item.linked=True
    if any(i.linked for i in items):items.sort(key=lambda i:i.kind!="bi")
    return dict(items=[i.model_dump() for i in items],mode=mode,unknown=unknown,defaults=defaults)

def prepare(bundle,text,source,blob,payload,tools):
    kinds=[i.kind for i in bundle.items]
    if len(kinds)!=len(set(kinds)):raise ValueError("每种任务在同一计划中只能出现一次")
    if bundle.source!="demo":
        ops.ensure_data()
        with conn(ops.path) as db:
            row=db.execute("select name from sources where id=?",(bundle.source,)).fetchone()
            if not row:raise ValueError("所选批次不存在")
            if "buy" in kinds:
                from supply import ready
                if not ready(db,bundle.source):raise ValueError("采购需要三表联动批次，请在数据中心导入库存和报价")
        orders=row[0]
    else:orders="模拟订单"
    steps=[]
    for i in bundle.items:
        k=i.kind
        step=dict(id=uuid.uuid4().hex,kind=k,tool=TOOLS.get(k,tools.get(k)),state="待执行",limit=i.limit,config=i.model_dump(),source=source)
        if k not in EXTRA:
            try:step["body"]=payload(k,i.limit,source,blob,text)
            except Exception as e:step["issue"]=str(e) if isinstance(e,ValueError) else "无法读取工作簿"
        else:
            step["source"]="模拟库存与报价" if k=="buy" and bundle.source=="demo" else orders
            step["title"]=EXTRA[k]
            if k=="bi":
                if not i.question.strip():raise ValueError("请填写问数问题")
                if "利润" in i.question and "贡献利润" not in i.question and i.metric!="profit":raise ValueError("请先确认贡献利润口径")
                step["body"]=bi.Ask(question=i.question,metric=i.metric,source=bundle.source).model_dump()
            else:
                if k=="profit" and i.month<=i.prior:raise ValueError("分析月份必须晚于对比月份")
                if k=="buy" and i.linked:
                    prev=next((s for s in steps if s["kind"]=="bi"),None)
                    if not prev:raise ValueError("限定商品采购需要先查询订单的商品排名")
                    step["depends"]=prev["id"]
                step["body"]=team.Request(kind=k,instruction=i.question or text,source=bundle.source,budget=i.budget,safety=i.safety,deadline=i.deadline,policy=i.policy,month=i.month,prior=i.prior).model_dump()
        steps.append(step)
    return steps

def value(v,unit):
    if unit=="%":return f"{v:.2f}%"
    return f"¥{v/100:,.2f}" if unit=="元" else f"{v:,} {unit}"

def perform(a,step,steps):
    ops.ensure_data()
    k=step["kind"];params=step["body"].copy()
    if k=="bi":
        result=bi.plan(bi.Ask(**params),ops.path)
        if "clarify" in result:raise ValueError(result["clarify"]+"，请修改问句后重试")
        rows=result["rows"];m=result["metric"]
        summary="、".join(" ".join(map(str,row[:-1]))+" "+value(row[-1],m["unit"]) for row in rows[:3])
        step.update(snapshot=result,summary=" · ".join(result["scope"])+" "+m["name"]+"　"+(summary or "没有匹配的订单"),logs=[result["mode"],*result["joins"],result["sql"]],flags=0)
    else:
        if step.get("depends"):
            parent=next(x for x in steps if x["id"]==step["depends"])
            if parent["state"]!="已完成":raise ValueError("前置问数失败，已阻止采购。请同时重试两项")
            r=parent["snapshot"]
            if "SKU" not in r["labels"] or set(r["labels"])-{"SKU","商品名称"}:raise ValueError("请按商品或 SKU 单独分组，无法用平台或地区决定采购范围")
            ids=[row[r["labels"].index("SKU")] for row in r["rows"]]
            if not ids:raise ValueError("问数没有返回商品，已阻止采购")
            params["selected_skus"]=ids
        j=a.run_decision(step["id"],params)
        if j["status"] not in ("待复核","已通过","已退回"):raise ValueError(j["note"] or "决策任务未完成")
        r=j["result"]
        if k=="buy":
            step["stats"]=dict(total=r["total"],chosen=len(r["chosen"]),held=len(r["held"]))
            scope=f"限查询返回的 {len(params['selected_skus'])} 个 SKU，" if "selected_skus" in params else "按批次近期销量，"
            summary=scope+f"建议采购 {len(r['chosen'])} 项，含运费 ¥{r['total']/100:,.2f}，暂缓 {len(r['held'])} 项。未下单。"
        else:
            step["stats"]=dict(delta=r["delta"])
            summary=f"{params['prior']} → {params['month']} 贡献利润变化 ¥{r['delta']/100:+,.2f}，重点核对 {r['channel']}。"
        step.update(summary=summary,flags=len(r.get("held",[])),logs=[" · ".join(map(str,e[1:5])) for e in j["logs"]])
    step["state"]="已完成"


