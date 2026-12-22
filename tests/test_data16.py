from test_office import c
import pytest,io,json
from openpyxl import Workbook
from fastapi.testclient import TestClient
import reasoning16 as engine
import warehouse,ops
from datetime import date

row=['q1','2026-10-10','甲平台','甲仓','甲货',1,100,20,30,10,5]
def send(rows,**options):
    data={'shop':'测试一店',**options}
    raw='\n'.join(','.join(map(str,r)) for r in [warehouse.HEAD,*rows]).encode('gb18030')
    return c.post('/api/data16',files={'file':('orders.csv',raw)},data=data)

def commit(rows,**kwargs):
    first=send(rows,**kwargs).json()
    r=send(rows,confirm=first['token'],**kwargs)
    assert r.status_code==200,r.text
    return r.json()['id']


def test_incremental16():
    key=commit([row,row])
    assert c.get('/api/data16/'+key).json()['repeated']==1
    after=row.copy()
    after[7]=30
    preview=send([after],base=key).json()
    assert preview['changed']==1 and preview['diff'][0]['fields']==['退款']
    assert send([after],base=key,confirm=preview['token']).status_code==400
    assert send([after],base=key,shop='其他',confirm=preview['token'],replace=True).status_code==400
    key2=commit([after],base=key,replace=True)
    assert key!=key2
    third=commit([row],shop='测试二店',base=key2)
    assert commit([row],shop='测试二店',base=third)==third
    for k,total in [(key,3500),(key2,2500),(third,6000)]:
        r=c.post('/api/reason16/batch/'+k,json={}).json()
        assert r['total']['margin']==total
        s=c.post('/api/probe',json=dict(source=k,day=row[1],platform='')).json()
        assert s['profit']==total


def test_xlsx16():
    w=Workbook()
    s=w.active
    s.append(['非表头说明'])
    s.append(list(reversed(warehouse.HEAD)))
    s.append(list(reversed(row)))
    f=io.BytesIO()
    w.save(f)
    r=c.post('/api/data16',files={'file':('test.xlsx',f.getvalue())},data={'shop':'二店'}).json()
    assert r['line']==2 and r['mapping']==list(reversed(range(11))) and r['n']==1


def test_reject16():
    broken=row.copy()
    broken[8]=''
    changed=row.copy()
    changed[7]=50
    assert send([broken]).json()['invalid']==1
    assert send([row,changed]).json()['invalid']==1
    assert send([row],mapping=json.dumps([1]*11)).json()['warning']
    assert send([row],base='demo').status_code==400
    assert send([row],confirm='wrong').status_code==400


@pytest.mark.parametrize('mode',['ok','malformed','timeout','disabled'])
def test_reason16(monkeypatch,mode):
    for k in ['MODEL_URL','MODEL_NAME','MODEL_KEY']:monkeypatch.setenv(k,'stub')
    sent=[]
    def fake(role,prompt,flags,cls):
        sent.append(json.dumps(flags,ensure_ascii=False))
        if mode=='timeout':raise TimeoutError()
        if mode=='malformed':return cls(pick='unknown',reason='refund')
        pick=['shop','refund_test'][len(sent)-1]
        return cls(pick=pick,reason='refund')
    monkeypatch.setattr(engine.council,'model',fake)
    rows=[dict(shop='店名'+str(i),sku='货号'+str(j),day='2026-09-01',paid=8800,cost=5000,refund=1000+i*500+j*100)
          for i in range(2) for j in range(2)]
    r=engine.analyse(rows,engine.Ask(smart=mode!='disabled'),['shop','sku'])
    assert '店名' not in str(sent) and '货号' not in str(sent) and '8800' not in str(sent)
    assert r['calls']==len(sent)
    if mode=='ok':
        assert len(sent)==2 and r['steps'][1]['name']=='货号1'
        assert r['steps'][1]['total']['n']==1
    elif mode=='disabled':assert not sent and not r['fallback']
    else:assert r['fallback'] and len(sent)==1


def test_mysql16(monkeypatch):
    class Local:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def cursor(self):return self
        def execute(self,sql,*args):
            assert 'READ ONLY' in sql or ('completed' in sql and 'customer' not in sql and sql.startswith('SELECT'))
        def fetchall(self):return [(1,date(2026,1,1),'渠道',1,'店',1,'品类',100,30,5)]
        def rollback(self):pass
    monkeypatch.setattr(engine.pymysql,'connect',lambda **k:Local())
    r=c.post('/api/reason16/mysql',json={'user':'example','password':'example'}).json()
    assert r['total']['margin']==6500 and r['calls']==0
    assert c.post('/api/reason16/mysql',json={'user':'test','password':'test','sql':'sql'}).status_code==422
