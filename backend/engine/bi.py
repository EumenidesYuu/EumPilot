"""OfficePilot local ChatBI service."""
import os,json,re,sqlite3,uuid
from datetime import date,timedelta
from fastapi import HTTPException
from pydantic import BaseModel,Field,ConfigDict
import ops
from warehouse import conn
from metrics_bi import METRICS,BY_KEY,retrieve
from query_bi import compile_query,validate,execute

class Ask(BaseModel):
    model_config=ConfigDict(extra="forbid")
    question:str=Field(min_length=1,max_length=200)
    source:str=Field(default="demo",max_length=80)
    metric:str=Field(default="",max_length=32)
    smart:bool=False

def period(q):
    q=q.replace('从高到低','降序').replace('从低到高','升序')
    if re.search(r'同比|环比|最近|过去|昨天|今年|去年|季度|本周|上周|今天|前天|近\d|为什么|原因|趋势变化|下降|增长|[日号]|[至到]|半年|本年|全年|本季度',q):
        raise ValueError("这里支持单月或全部数据的汇总。比较两个月请使用「利润变化归因」")
    months=re.findall(r'(?:(\d{4})[年/-])?(\d{1,2})月|(\d{4})-(\d{2})(?!\d)|上上个月|上个月|上月|本月|这个月|当月',q)
    if len(months)>1:raise ValueError("请指定单个月份，或用「按月」查看各月数据")
    m=re.search(r'(?:(\d{4})[年/-])?(\d{1,2})月|(\d{4})-(\d{2})(?!\d)',q)
    if m:
        try:start=date(int(m[1] or m[3] or date.today().year),int(m[2] or m[4]),1)
        except ValueError:raise ValueError("月份不正确")
    elif months:
        start=date.today().replace(day=1)
        for _ in range(2 if "上上个月" in q else int("上" in q)):start=(start-timedelta(days=1)).replace(day=1)
    elif re.search(r'\d{4}年|月(?!份)|年|周|天内',q.replace("按月","").replace("每月","").replace("各月","")):
        raise ValueError("请使用 2026年11月 这样的月份，或输入「按月」")
    else:return None
    if not 2000<=start.year<=2100:raise ValueError("仅支持 2000 到 2100 年")
    return [start.isoformat(),(start.replace(day=28)+timedelta(days=4)).replace(day=1).isoformat()]

DAILY_HINT="按日核查请打开「经营日报」，确认数据日期后查看各平台表现。月度归因不能代替指定日分析。"

def daily_scope(q):
    return re.search(r'昨天|昨日|前天|今天|今日|当日|近\d+天|\d+月\d+(?![\d月])|\d+[日号]|\d{4}[-/]\d{1,2}[-/]\d{1,2}',q)

def normalize_question(q):
    return q.replace("最赚钱","贡献利润最高").replace("最挣钱","贡献利润最高")

def plan(req,path):
    if daily_scope(req.question):
        raise ValueError(DAILY_HINT)
    q=re.sub(r'\s+','',normalize_question(req.question.lower())).replace("抖店","抖音").replace("抖音小店","抖音")
    if not q:raise ValueError("请填写问题")
    if re.search("订单退款率|退款订单|退款笔数|件数退款率|退款单量",q):
        raise ValueError("仅支持退款金额占实付金额的比例，请查询「退款金额占比」")
    check=q.replace("退款金额占比","").replace("退款额占比","")
    if re.search(r'净利|毛利|利润率|转化率|占比|同比|环比|平均(?!订单金额)|中位|不含|去掉|排除|除了|不包括|大于|小于|超过|[><=;]|明细|商家|店铺名|用户数|去重',check):
        raise ValueError("该口径或筛选条件暂不支持。请在指标目录中选择一个指标，按单月或全部订单汇总")
    matches,hits=retrieve(q)
    result=dict(candidates=hits,trace=uuid.uuid4().hex[:12])
    if len(matches)>1 or ("利润" in q and matches and "profit" not in matches):
        raise ValueError("一次请选择一个指标，避免混用统计口径")
    if "利润" in q and req.metric and req.metric!="profit":
        raise ValueError("利润口径不匹配")
    if req.metric and req.metric not in BY_KEY:raise ValueError("未知指标")
    if not req.metric and not matches:
        choices=["profit"] if "利润" in q else [m["key"] for m in hits] or list(BY_KEY)
        return dict(**result,clarify="这里的利润是否指贡献利润？没有净利润或毛利润口径。" if "利润" in q else "请确认要统计的指标",choices=choices)
    key=req.metric or matches[0]
    if matches and key!=matches[0]:raise ValueError("指定的指标与问题不一致")
    # Retrieve the confirmed document again when clarification changed the query.
    if not hits or hits[0]["key"]!=key:
        _,hits=retrieve(BY_KEY[key].name)
        result["candidates"]=hits
    if not hits or hits[0]["key"]!=key:
        raise ValueError("指标检索未命中已确认口径，请检查指标目录")
    metric=BY_KEY[hits[0]["key"]]
    interval=period(q)
    filters={};scope=[];dims=[]
    if req.source!="demo":
        with conn(path) as db:
            if not db.execute("select 1 from sources where id=?",(req.source,)).fetchone():raise ValueError("导入批次不存在")
        filters["o.batch = ?"]=req.source
    if interval:
        filters["o.day >= ?"],filters["o.day < ?"]=interval
    scope.append(interval[0][:7] if interval else "全部日期")
    rest=q.replace("从高到低","降序").replace("从低到高","升序")
    for f,names,dim in [("platform",["抖音","京东","天猫","拼多多","1688"],"平台"),
                        ("wh",["南京仓","杭州仓","苏州仓"],"仓库"),
                        ("region",["江浙沪","华北","华南","西南","华中"],"区域"),
                        ("kind",["企业","零售"],"客户类型")]:
        selected=[v for v in names if v in q]
        if len(selected)>1:raise ValueError("一次只支持一个"+dim+"筛选值，或按"+dim+"分组")
        if selected:
            v=selected[0];filters[("c." if f in ("kind","region") else "o.")+f+" = ?"]=v
            rest=rest.replace(v,"");scope.append(v)
    for w in sorted(metric.terms,key=len,reverse=True):rest=rest.replace(w,"")
    if metric.key=="profit":rest=rest.replace("利润","")
    rest=re.sub(r'(\d{4}[年/-])?\d{1,2}月|\d{4}-\d{2}|上上个月|上个月|上月|本月|这个月|当月','',rest)
    if re.search("各平台|渠道|平台",rest):dims.append("平台")
    if re.search("仓库|各仓|分仓|哪个仓",rest):dims.append("仓库")
    if re.search("各月|按月|每月|月份|趋势",rest):dims.append("月份")
    if re.search("商品|产品|sku|品名",rest) or "商品利润" in q:dims.append("商品" if "sku" not in rest else "SKU")
    if re.search("区域|地区",rest):dims.append("区域")
    if re.search("客户类型|客户类别",rest):dims.append("客户类型")
    numbers={"一":1,"二":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10,"两":2}
    rank=re.search(r'(?:前|后|top|倒数|最[高低多少]的?)(\d+|[一二三四五六七八九十两])',rest)
    n=(numbers.get(rank[1]) or int(rank[1])) if rank else (1 if re.search("最高|最低|最多|最少",rest) else None)
    if n is not None and not dims and "商品" in q:dims.append("商品")
    if n is not None and (not dims or not 1<=n<=100):raise ValueError("排名需指定商品、平台等分组，条数为 1 到 100")
    asc=bool(re.search("最低|最少|升序|从低到高|倒数|后[一二三四五六七八九十两0-9]",rest))
    if rank:rest=rest.replace(rank[0],"")
    rest=re.sub(r'各仓库|各平台|各地区|各区域|各商品|各客户类型|各月份|全部日期|所有|全部|哪个|哪些|哪种|每个|各个|客户类型|客户类别|客户|商品|产品|sku|品名|平台|渠道|仓库|各仓|分仓|哪个仓|各月|按月|每月|月份|趋势|区域|地区|最高|最低|最多|最少|升序|降序|排行|排名|店铺|订单|数据|情况|请问|请|帮我|给我|看看|看下|查看|查询|查一下|查下|查|一下|计算|汇总|统计|总计|合计|多少|分别|按照|按|分组|分布|展示|显示|列出|排序|从高到低|从低到高|[总为我有的吗呢是家个款种件笔单名位元？?。，,、！!：:]+','',rest)
    rest=rest.replace("各","")
    if rest:raise ValueError("未识别的条件「"+rest[:24]+"」，请核对筛选值或改用示例问法")
    expected,tables,joins,labels=compile_query(path,req.source,metric,dims,filters,n,asc)
    mode="本地编译"
    if req.smart:
        if not all(os.getenv(k) for k in ("MODEL_KEY","MODEL_URL","MODEL_NAME")):raise ValueError("请先配置模型，或取消模型生成")
        spec=dict(question=req.question,metric=metric.doc(),candidates=hits,tables=tables,joins=joins,
                  clauses=expected.splitlines()[1:],dimensions=labels)
        try:
            reply=ops.call("智能问数",os.environ["MODEL_URL"],headers={"Authorization":"Bearer "+os.environ["MODEL_KEY"]},
                json=dict(model=os.environ["MODEL_NAME"],messages=[
                dict(role="system",content="用 SQLite 生成单条参数化 SELECT。按 dimensions 和 GROUP BY 顺序输出维度，再输出 metric.formula AS value。严格使用 clauses 中的子句和别名。仅返回 SQL，无分号。"),
                dict(role="user",content=json.dumps(spec,ensure_ascii=False))]),timeout=18)
            candidate=reply.json()["choices"][0]["message"]["content"].strip()
            validate(candidate,expected,tables)
            mode="模型生成 · 结构一致"
        except ValueError:mode="模型输出未通过 · 本地重新生成"
        except Exception:mode="模型不可用 · 本地重新生成"
    sql=validate(expected,expected,tables)
    args=list(filters.values())
    rows=execute(path,sql,args,tables)
    if not labels and (not rows or rows[0][-1] is None or metric.key=="orders" and not rows[0][-1]):rows=[]
    return dict(**result,metric=metric.doc(),scope=scope,labels=labels,tables=tables,joins=joins,
                sql=sql,args=args,rows=rows,mode=mode,limit=n or (100 if labels else 1),asc=asc)

def install(api):
    @api.get("/api/bi")
    def catalog():
        ops.ensure_data()
        with conn(ops.path) as db:
            return dict(metrics=[m.doc() for m in METRICS],batches=db.execute("select id,name,first,last from sources order by rowid desc").fetchall())
    @api.post("/api/bi/ask")
    def ask(req:Ask):
        ops.ensure_data()
        try:return plan(req,ops.path)
        except ValueError as e:raise HTTPException(400,str(e)) from e
        except sqlite3.Error as e:raise HTTPException(400,"只读查询未完成，请缩小时间范围并核对数据源") from e


