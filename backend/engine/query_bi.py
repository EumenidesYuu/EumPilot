"""Compile a metric + approved dimensions into a bound SQLite SELECT."""
import sqlite3,time,re
from collections import deque
from contextlib import closing
import sqlglot
from sqlglot import exp

ALIAS={"orders":"o","uploads":"o","stock":"s","customers":"c"}
EDGES=[("orders","sku","stock","sku"),("orders","customer","customers","id")]
DIMS={"平台":["o.platform"],"仓库":["o.wh"],"月份":["substr(o.day,1,7)"],
      "商品":["o.sku","s.name"],"SKU":["o.sku"],"区域":["c.region"],"客户类型":["c.kind"]}
LABEL={"o.platform":"平台","o.wh":"仓库","substr(o.day,1,7)":"月份","o.sku":"SKU","s.name":"商品名称","c.region":"客户区域","c.kind":"客户类型"}
ALLOWED="Select From Table Identifier TableAlias Column Alias Sum Count Avg Mul Div Having GT Sub Where And EQ GTE LT Placeholder Group Order Ordered Limit Literal Join Substring".split()

def join_path(anchor,target):
    todo=deque([(anchor,[])]);seen={anchor}
    while todo:
        current,path=todo.popleft()
        if current==target:return path
        for a,b,c,d in EDGES:
            if a==current and c not in seen:
                seen.add(c);todo.append((c,path+[(a,b,c,d)]))
    raise ValueError("该数据源没有关联维表，请改按平台、仓库、月份或 SKU 查询")

def link(path,source,formula,dims,filters):
    anchor="orders" if source=="demo" else "uploads"
    columns=list(dict.fromkeys(x for k in dims for x in DIMS[k]))
    if anchor=="uploads" and "s.name" in columns:columns.remove("s.name")
    tables={anchor:[]};joins=[]
    refs=re.findall(r'\b([osc])\.(\w+)'," ".join([formula,*columns,*filters]))
    for alias,col in refs:
        table={"o":anchor,"s":"stock","c":"customers"}[alias]
        if table not in tables:
            for a,b,c,d in join_path(anchor,table):
                if c in tables:continue
                joins.append(f"JOIN {c} AS {ALIAS[c]} ON {ALIAS[a]}.{b} = {ALIAS[c]}.{d}")
                tables[c]=[d];tables[a].append(b)
        tables[table].append(col)
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        for t,cols in tables.items():
            tables[t]=list(dict.fromkeys(cols))
            if set(cols)-{r[1] for r in db.execute(f"PRAGMA table_info({t})")}:
                raise ValueError("表结构已变化，请更新字段目录")
    return anchor,columns,tables,joins

def compile_query(path,source,metric,dims,filters,n,asc):
    table,cols,tables,joins=link(path,source,metric.formula,dims,filters)
    sql=["SELECT "+", ".join(cols+[metric.formula+" AS value"]),f"FROM {table} AS o",*joins]
    if filters:sql.append("WHERE "+" AND ".join(filters))
    if cols:
        sql.append("GROUP BY "+", ".join(cols))
    if metric.key=="refund_share":
        sql.append("HAVING SUM(o.paid) > 0")
    if cols:
        order=cols if dims==["月份"] and not n else ["value "+("ASC" if asc else "DESC"),*cols]
        sql.append("ORDER BY "+", ".join(order))
    sql.append("LIMIT "+str(n or (100 if cols else 1)))
    return "\n".join(sql),tables,joins,[LABEL[c] for c in cols]

def validate(sql,expected,tables):
    if not isinstance(sql,str) or len(sql)>3000 or any(s in sql for s in (";","--","/*","\x00")):
        raise ValueError("仅允许单条只读查询")
    try:
        trees=sqlglot.parse(sql,read="sqlite")
        if len(trees)!=1 or not isinstance(trees[0],exp.Select):raise ValueError()
        tree=trees[0]
        if any(type(x).__name__ not in ALLOWED for x in tree.walk()):raise ValueError()
        if not 1<=int(tree.args["limit"].expression.this)<=100:raise ValueError()
        if any(t.name not in tables or t.db or t.catalog for t in tree.find_all(exp.Table)):raise ValueError()
        cols={ALIAS[t]:fields for t,fields in tables.items()}
        for c in tree.find_all(exp.Column):
            if not c.table and c.name=="value":continue
            if c.name not in cols.get(c.table,[]):raise ValueError()
        # Enforce exact metric, join, grouping, parameter order and batch scope.
        if tree!=sqlglot.parse_one(expected,read="sqlite"):raise ValueError()
    except Exception as exc:
        raise ValueError("SQL 结构或权限与已确认的查询范围不符") from exc
    return expected

def execute(path,sql,args,tables):
    deadline=time.monotonic()+4
    def authorize(action,a,b,*_):
        ok=(action==sqlite3.SQLITE_SELECT or
            action==sqlite3.SQLITE_READ and a in tables and b in tables[a] or
            action==sqlite3.SQLITE_FUNCTION and b in ("sum","count","avg","substr"))
        return sqlite3.SQLITE_OK if ok else sqlite3.SQLITE_DENY
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        db.set_authorizer(authorize)
        db.set_progress_handler(lambda: int(time.monotonic()>deadline),2000)
        return db.execute(sql,args).fetchall()

