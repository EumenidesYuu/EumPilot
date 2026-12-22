from test_office import c
from query_bi import validate,execute
from warehouse import conn
import ops,pytest,sqlite3

def ask(question,status=200,**kw):
    r=c.post('/api/bi/ask',json=dict(question=question,**kw))
    assert r.status_code==status,r.text
    return r.json()

def test_sales():
    catalog=c.get('/api/bi').json()['metrics']
    assert len(catalog)==11 and any(m['key']=='refund_share' for m in catalog)
    assert ask("2026年11月贡献利润")["rows"]==[[23340071]]
    assert ask("帮我查一下上个月抖音店铺利润最高的三个商品")["choices"]==["profit"]
    assert ask("2026年11月各平台利润",metric="profit")["candidates"][0]["key"]=="profit"
    assert ask("2026年11月利润")["choices"]==["profit"]
    assert ask("2026年11月利润",metric="profit")["rows"]==[[23340071]]
    assert ask("2026年11月抖音贡献利润最高的三个商品")['limit']==3
    r=ask("2026年11月抖音贡献利润前三的商品")
    assert len(r['rows'])==3 and len(r['joins'])==1
    assert r["candidates"][0]["key"]=="profit"
    with conn(ops.path) as db:
        assert r["rows"][0][2]==db.execute("select sum(paid-refund-cost-fee-ship) from orders where platform='抖音' and day like '2026-11%' and sku=?",(r['rows'][0][0],)).fetchone()[0]
    assert len(ask("按月销售额")['rows'])==6
    assert len(ask("各仓库订单数")['rows'])==3
    assert ask("订单量")['rows']==[[30000]]
    assert len(ask("各地区商品销量前5")['joins'])==2
    assert ask("2026年11月各平台净销售额")['metric']['key']=='net'
    assert not ask("2025年10月销售额")['rows']
    for m in c.get('/api/bi').json()['metrics']:
        assert ask(m['name'])['metric']['key']==m['key']
@pytest.mark.parametrize("q",["2026年13月销售额","2026年11月淘宝销售额","净利润","销售额和销量","平台销量前200","各省份销量","2026年10月和11月订单数"])
def test_ambiguous(q):ask(q,400)
def test_isolation():
    data=c.get('/v4/template').content
    def upload(raw):return c.post('/api/v4/import',files={'file':('t.csv',raw)}).json()['id']
    a,b=upload(data),upload(data.replace(b',120,',b',220,'))
    assert a!=b
    assert ask('销售额',source=a)['rows']==[[20000]]
    assert ask('销售额',source=b)['rows']==[[30000]]
    assert not ask('各商品销量',source=b)['joins']
    ask("各地区销售额",400,source=b)
    ask('销量',400,source="nosource")
def test_guard():
    r=ask("2026年11月各平台贡献利润")
    s=r['sql']
    for sql in ['DELETE FROM orders','SELECT * FROM usage',s+'; SELECT 1',s.replace("o.cost","o.fee"),s.replace("100","101"),s.replace("orders","uploads"),s.replace("o.day >= ?","1=1")]:
        with pytest.raises(ValueError):validate(sql,s,r['tables'])
    with pytest.raises(sqlite3.DatabaseError):execute(ops.path,"SELECT model FROM usage",[],r['tables'])
def test_model(monkeypatch):
    for k in ['MODEL_NAME','MODEL_URL','MODEL_KEY']:monkeypatch.setenv(k,'mock')
    q="各平台销售额";sql=ask(q)['sql']
    class Reply:
        def raise_for_status(self):pass
        def json(self):return dict(choices=[dict(message=dict(content=sql))])
    monkeypatch.setattr(ops.httpx,"post",lambda *a,**kw:Reply())
    assert "结构一致" in ask(q,smart=True)['mode']
    sql="DELETE FROM orders"
    assert "未通过" in ask(q,smart=True)['mode']
    assert ask("订单数")['rows']==[[30000]]

