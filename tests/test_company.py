import os,sys,secrets,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
here=Path(tempfile.mkdtemp(dir=ROOT/'work'))
os.environ.update(OFFICE_DATA=str(here/'data'),OP21_TEST_DB=str(here/'tenant.db'),
    PYTHON_DOTENV_DISABLED='1',MODEL_URL='',MODEL_NAME='',MODEL_KEY='',FEISHU_WEBHOOK='')
import server
from fastapi.testclient import TestClient
from concurrent.futures import ThreadPoolExecutor
from service.storage import migrate,engine
from sqlalchemy import text
def client():return TestClient(server.app,headers={'x-office':'1'})
admin,finance,operator,other=[client() for _ in range(4)]
root='/api/workspace/'
queue='/api/company/reviews'
def test_migrations():
    migrate()
    with engine.connect() as db:
        assert db.execute(text('select version_num from alembic_version')).scalar()=='3001'

def test_workflow():
    cred=dict(name='测试管理',password=secrets.token_urlsafe(18))
    assert admin.get('/api/desk').status_code==401
    assert admin.get('/api/creative/jobs').status_code==401
    assert admin.get(queue).status_code==401
    assert admin.post(root+'start',json=cred).status_code==403
    assert admin.post(root+'start',headers={'X-Setup':server.app.state.setup15},json=cred).status_code==200
    for name,role,cl in [('财务甲','财务',finance),('运营甲','运营',operator),('运营乙','运营',other)]:
        b=dict(name=name,password=secrets.token_urlsafe(16))
        assert admin.post(root+'member',json=dict(b,role=role)).status_code==200
        if cl==finance:finance_login=b
        assert cl.post(root+'login',json=b).status_code==200
    assert len(admin.get(root+'admin').json()['members'])==4
    assert admin.get('/api/creative/config').status_code==200
    for member in (operator,finance):
        for path in ('products','jobs','jobs/x/assets/source'):
            assert member.get('/api/creative/'+path).status_code==403
        assert member.post('/api/creative/jobs',data={}).status_code==403
    assert finance.post(queue,json={'source':'demo'}).status_code==403
    assert operator.post(queue,json={'source':'demo','smart':True}).status_code==403
    assert operator.post(queue,json={'source':'customer'}).status_code==403
    item=operator.post(queue,json={'source':'demo'}).json()['id']
    url=queue+'/'+item
    assert other.get(url).status_code==404
    assert not other.get(queue).json()['items']
    assert operator.get(url).json()['status']=='排队中'
    assert server.reviews.run_one()
    assert finance.get(url).json()['payload']['total']['margin']==11466648
    v={'decision':'通过','note':'已复算'}
    assert operator.post(url,json=v).status_code==403
    assert finance.post(url,json=dict(v,note='  ')).status_code==400
    with ThreadPoolExecutor(2) as pool:
        res=list(pool.map(lambda cl:cl.post(url,json=v).status_code,[finance,admin]))
    assert sorted(res)==[200,409]
    assert operator.get(url).json()['note']=='已复算'
    k=admin.post(queue,json={'source':'demo','focus':'stock'}).json()['id']
    assert server.reviews.run_one()
    assert admin.post(queue+'/'+k,json=v).status_code==409
    assert finance.post(queue+'/'+k,json=dict(v,decision='退回')).status_code==200
    assert admin.post(root+'toggle',json={'name':'财务甲','enabled':False}).status_code==200
    assert finance.get(queue).status_code==401
    team='/api/company/team'
    r=server.reviews
    import json
    assert operator.get(team).status_code==403
    assert operator.get('/api/monitor').status_code==403
    batch='u16_'+'f'*28
    with r.warehouse.conn(r.ops.path) as db:
        db.execute('insert into sources values(?,?,?,?,?)',(batch,'合并店群',2,'2026-10-01','2026-11-25'))
        db.execute('insert into import16 values(?,?)',(batch,json.dumps(dict(shops={'甲店':[],'乙店':[]}))))
        for shop,day,paid in [('甲店','2026-10-01',5000),('乙店','2026-11-25',90000)]:
            db.execute('insert into uploads values(?,?,?,?,?,?,?,?,?,?,?,?)',
                (batch,json.dumps([shop,'渠道','1']),day,'渠道','WH','SKU',1,paid,0,100,0,0))
    stores=admin.get(team).json()['stores']
    first=next(key for key,label in stores if label.startswith('甲店'))
    def assign(name,keys):
        return admin.post(team,json=dict(name=name,department='华东',stores=keys)).status_code
    assert assign('运营甲',[batch])==400
    assert assign('运营甲',[first])==200
    assert operator.post(queue,json={'source':batch}).status_code==403
    assert other.post(queue,json={'source':first}).status_code==403
    key=operator.post(queue,json={'source':first}).json()['id']
    url=queue+'/'+key
    assert r.run_one()
    report=operator.get(url).json()['payload']
    assert report['total']['margin']==4900 and report['last']=='2026-10-01'
    assert '乙店' not in str(report)
    assert assign('运营甲',[])==200
    assert operator.get(url).status_code==404
    assert admin.post(root+'toggle',json={'name':'财务甲','enabled':True}).status_code==200
    assert finance.post(root+'login',json=finance_login).status_code==200
    assert finance.post(url,json=v).status_code==409
    assert assign('财务甲',[first])==200
    assert finance.post(url,json=v).status_code==200
    assert assign('财务甲',[])==200
    assert finance.get(url).status_code==404

def test_recovery():
    r=server.reviews
    with engine.begin() as db:
        for i in (1,3):
            db.execute(r.jobs.insert().values(id=str(i),owner='admin',title='中断',created=r.stamp(),status='分析中',payload={}))
            db.execute(r.work.insert().values(id=str(i),store='demo',attempts=i,plan=dict(args={'source':'demo'},shop=None)))
    r.recover()
    assert r.run_one()
    with engine.connect() as db:
        assert dict(db.execute(text("select id,status from reviews where id in ('1','3')")).all())=={'1':'待复核','3':'失败'}

def test_binding(monkeypatch):
    import pytest
    monkeypatch.setenv('OP22_LAN_IP','0.0.0.0')
    with pytest.raises(ValueError):server.binding(False)
    monkeypatch.setenv('OP22_LAN_IP','192.168.1.10')
    monkeypatch.setenv('OP22_CERT','')
    monkeypatch.setenv('OP22_KEY','')
    with pytest.raises(ValueError):server.binding(False)

def test_feed_and_tracking(monkeypatch):
    from service import feeds,tracking
    import warehouse
    from datetime import date,timedelta
    r=server.reviews
    folder=r.ops.path.parent/'feeds23'/'直营店'
    folder.mkdir(parents=True)
    def export(name,start,cost):
        rows=[','.join(warehouse.HEAD)]
        for i in range(7):
            day=str(date.fromisoformat(start)+timedelta(days=i))
            rows.append(f'{day},{day},天猫,华东,A,1,100,10,{cost},2,3')
        (folder/name).write_text('\n'.join(rows),'utf8')
    export('jan.ready.csv','2026-01-01',90)
    export('copy.ready.csv','2026-01-01',90)
    (folder/'bad.ready.csv').write_text('无效列\n错误','utf8')
    (folder/'unfinished.csv').write_text('ignore','utf8')
    feeds.scan()
    feeds.seen.clear()
    feeds.scan()
    route='/api/company/track'
    assert operator.get(route).status_code==403
    files=admin.get(route).json()['files']
    assert len(files)==2 and sum(bool(f['job']) for f in files)==1
    key=next(f['job'] for f in files if f['job'])
    assert r.run_one()
    assert not r.run_one()
    url=queue+'/'+key
    assert finance.get(url).status_code==404
    report=admin.get(url).json()['payload']
    assert report['decision']['risk']=='亏损' and report['total']['margin']==-3500
    action=dict(measure='核对并调整成本',goal=7000)
    assert operator.post(route+'/'+key,json=action).status_code==403
    assert admin.post(route+'/'+key,json=action).status_code==409
    verdict=dict(decision='通过',note='已核对')
    assert admin.post(url,json=verdict).is_success
    assert admin.get(url).json()['trackable']
    with monkeypatch.context() as m:
        m.setattr(r,'stamp',lambda:'2026-01-08 09:00:00')
        assert admin.post(route+'/'+key,json=action).is_success
        assert admin.post(route+'/'+key,json=action).status_code==409
    assert not admin.get(url).json()['trackable']
    export('later.ready.csv','2026-01-09',80)
    feeds.scan()
    assert r.run_one()
    assert admin.get(route).json()['records'][0]['result'] is None
    second=next(f['job'] for f in admin.get(route).json()['files'] if f['job'] and f['job']!=key)
    assert admin.post(queue+'/'+second,json=verdict).is_success
    outcome=admin.get(route).json()['records'][0]['result']
    assert outcome['delta']==7000 and outcome['met']
    assert tracking.compare(report,report,'2026-01-08',0) is None

def test_second_opinion(monkeypatch):
    from service import decision
    import copy
    report=dict(total=dict(n=10,margin=-200,refund=100,paid=500),prior=dict(margin=200),
        drivers=[dict(field='goods',impact=-400)],deep=dict(calls=3,fallback=False,challenge=dict(n=6)),
        partial=False,series=[dict(values={'n':10})])
    def fake(role,prompt,flags,cls):
        assert flags['without_refunds_loss'] and 'paid' not in flags
        return cls(pick='mix')
    monkeypatch.setattr(decision.council,'model',fake)
    assert decision.assess(copy.deepcopy(report),True)['model']
    monkeypatch.setattr(decision.council,'model',lambda *args:decision.Choice(pick='sales'))
    result=decision.assess(report,True)
    assert not result['model'] and report['deep']['fallback'] and result['delta']==-400
    report['partial']=True
    assert not decision.assess(report,False)['eligible']

def test_authorized_agent(monkeypatch):
    import os,json,hashlib,warehouse
    endpoint='/api/intake24'
    route='/api/company/cases'
    push=client()
    secret=secrets.token_urlsafe(32)
    headers={'Content-Type':'text/csv','Authorization':'Bearer '+secret}
    raw=('\n'.join([','.join(warehouse.HEAD)]+[f'{i},2026-02-0{i},天猫,仓库,S{i},1,100,20,90,2,3' for i in range(1,8)])).encode()
    monkeypatch.delenv('OP24_SOURCES',raising=False)
    assert push.post(endpoint,headers=headers,content=raw).status_code==404
    monkeypatch.setenv('OP24_SOURCES',json.dumps({hashlib.sha256(secret.encode()).hexdigest():dict(shop='直营店',platform='天猫')}))
    assert push.post(endpoint,content=raw).status_code==401
    assert push.post(endpoint,headers=headers,content=raw.replace('天猫'.encode(),b'other')).status_code==422
    resp=push.post(endpoint,headers=headers,content=raw)
    assert resp.status_code==200,resp.text
    key=resp.json()['id']
    assert push.post(endpoint,headers=headers,content=raw).json()['id']==key
    assert push.get(route,headers=headers).status_code==401
    assert server.reviews.run_one()
    assert not server.reviews.run_one()
    assert admin.post(queue+'/'+key,json={'decision':'通过','note':'已核对'}).is_success
    def task(cl):
        return next((x for x in cl.get(route).json()['items'] if x['id']==key),None)
    case=task(admin)
    assert case['state']=='待授权' and not task(operator)
    url=route+'/'+key
    assert admin.get(url+'/memory').json()['records'][0]['result']['delta']==7000
    assert operator.get(url+'/memory').status_code==403
    grant=dict(op='授权',owner='运营甲',version=1,goal=2000)
    assert admin.post(url,json=grant).status_code==403
    def assign(name,allowed=True):
        assert admin.post('/api/company/team',json=dict(name=name,department='电商',stores=[case['store']] if allowed else [])).is_success
    assign('运营甲')
    batch=admin.get(queue+'/'+key).json()['payload']['source']
    with warehouse.conn(server.reviews.ops.path) as db:
        db.execute('update uploads set refund=refund+1 where batch=?',(batch,))
    assert admin.post(url,json=grant).status_code==409
    assert task(admin)['state']=='待授权'
    with warehouse.conn(server.reviews.ops.path) as db:
        db.execute('update uploads set refund=refund-1 where batch=?',(batch,))
    assert admin.post(url,json=grant).is_success
    assert admin.post(url,json=grant).status_code==409
    assert not admin.get(queue+'/'+key).json()['trackable']
    assert admin.post('/api/company/track/'+key,json=dict(measure='跳过验收',goal=0)).status_code==409
    assert len(task(operator)['details']['lines'])==7
    assert not task(other) and not task(finance)
    assign('运营甲',False)
    submit=dict(op='提交',version=2,note='逐单核对并修正售后记录')
    assert not task(operator) and operator.post(url,json=submit).status_code==404
    assign('运营甲')
    assert operator.post(url,json=submit).is_success
    check=dict(op='验收',version=3,note='核对通过')
    assert operator.post(url,json=check).status_code==403
    assign('财务甲')
    assert finance.post(url,json=dict(check,op='退回')).is_success
    assert operator.post(url,json=dict(submit,version=4)).is_success
    with ThreadPoolExecutor(2) as pool:
        codes=list(pool.map(lambda cl:cl.post(url,json=dict(check,version=5)).status_code,[admin,finance]))
    assert sorted(codes)==[200,409]
    assert admin.post(url,json=dict(check,version=5)).status_code==409
    assert task(operator)['state']=='已跟踪'
    events = task(admin)['details']['events']
    assert [e['op'] for e in events] == ['授权','提交','退回','提交','验收']
    if os.getenv('OFFICE_REPLAY') == '1':
        print('七条模拟订单 → 待授权 → ' + ' → '.join(e['op'] for e in events))
        print('并发验收 HTTP', sorted(codes), '最终状态', task(operator)['state'])
    entries=admin.get('/api/company/track').json()['records']
    assert sum(x['id']==key for x in entries)==1

def test_joint_reconciliation():
    from service import collaboration as joint
    import pytest
    r=server.reviews
    key=admin.post(queue,json={'source':'demo','budget':0}).json()['id']
    assert r.run_one()
    report=admin.get(queue+'/'+key).json()['payload']
    j=report['joint']
    assert j['version']==25 and j['operations']['channels']>1
    assert j['inventory']['count']==report['stock']['count']>0
    assert j['purchase']['spent']==0 and j['purchase']['count']==j['purchase']['held']
    report['total']['paid']+=1
    with pytest.raises(joint.Disagreement):joint.investigate(report,None)
    assert admin.post(queue,json={'source':'demo','budget':-1}).status_code==422

def test_conflicting_recommendations():
    from service import collaboration as joint
    alerts=joint.inventory({k:(k,1,0) for k in 'ABCD'},{k:56 for k in 'ABCD'})
    offers=joint.sourcing([(k,'低单价',50,20,50,1) for k in 'ABCD']+
        [(k,'含运更优',100,1,10,2) for k in 'ABCD']+[('A','超期',1,1,0,4)])
    ledger={'A':[8,10000,0,600],'B':[7,10000,0,-1],'C':[8,10000,1000,2000],'D':[5,5000,0,200]}
    buy=joint.reconcile(alerts,offers,ledger,True,610)
    assert buy['spent']==610 and buy['held']==3
    a,b,c,d=buy['lines']
    assert a['vendor']=='含运更优' and a['qty']==6 and a['late']
    assert '利润' in b['hold'] and '退款' in c['hold'] and '预算' in d['hold']
    assert joint.reconcile(alerts,offers,ledger,False,None)['spent']==0
    assert joint.reconcile(alerts,{},ledger,True,None)['held']==4

def test_local_loss_and_scope():
    from service import feeds
    import warehouse
    r=server.reviews
    rows=[','.join(warehouse.HEAD)]
    for i in range(1,8):
        for sku,cost in [('X',110),('Y',40)]:
            rows.append(f'{sku}{i},2026-03-0{i},渠道,仓库,{sku},1,100,0,{cost},0,0')
    key=feeds.consume('分组测试','demo.csv',chr(10).join(rows).encode())['job']
    assert r.run_one()
    url=queue+'/'+key
    payload=admin.get(url).json()['payload']
    assert payload['decision']['risk']=='局部亏损' and payload['total']['margin']>0
    assert payload['joint']['finance']['worst']==[dict(sku='X',n=7,margin=-7000)]
    assert payload['joint']['inventory'] is None and payload['joint']['purchase'] is None
    assert operator.get(url).status_code==404
    assert admin.post(url,json=dict(decision='通过',note='复核')).is_success
    assert any(x['id']==key and x['risk']=='局部亏损' for x in admin.get('/api/company/cases').json()['items'])

def test_block_mismatch(monkeypatch):
    from service import collaboration as joint
    r=server.reviews
    key=admin.post(queue,json={'source':'demo'}).json()['id']
    def mismatch(*args):raise joint.Disagreement()
    monkeypatch.setattr(r,'investigate',mismatch)
    assert r.run_one()
    url=queue+'/'+key
    assert admin.get(url).json()['status']=='失败'
    assert finance.post(url,json=dict(decision='通过',note='测试')).status_code==409

def test_coordination_model(monkeypatch):
    from service import collaboration as joint
    report={'total':{'margin':-90},'decision':{'eligible':True,'risk':'亏损','check':'整店复查'},
        'deep':{'calls':4,'fallback':False}}
    def mock(role,prompt,flags,cls):
        assert flags==dict(options=['review','margin','stock'],loss=True,refund_risk=False,held=True)
        return cls(priority='stock')
    monkeypatch.setattr(joint.council,'model',mock)
    summary,model=joint.coordinate(report,[(1,'SKU',8)],dict(count=1,held=1),True)
    assert model and '库存' in summary and report['deep']['calls']==5
    monkeypatch.setattr(joint.council,'model',lambda *a:joint.Agenda(priority='purchase'))
    report['deep']['calls']=4
    assert joint.coordinate(report,[1],None,True)==('整店复查',False)
    assert report['deep']['fallback']

def test_linked_joint_batch():
    import supply
    r=server.reviews
    for days in [7,28]:
        tabs={supply.TITLES[k]:[v] for k,v in supply.FIELDS.items()}
        tabs['订单']+=[[str(i),f'2026-04-{i:02}','平台','仓','X',1,100,0,20,3,1] for i in range(1,days+1)]
        tabs['库存'].append(['X','示例商品',1,0,0])
        tabs['报价']+=[['X','甲',8,10,1,1],['X','乙',10,1,2,2]]
        batch=supply.ingest(r.ops.path,tabs,'联动验收',confirm='watch')['id']
        key=admin.post(queue,json=dict(source=batch,days=7,budget=6200)).json()['id']
        assert r.run_one()
        url=queue+'/'+key
        report=admin.get(url).json()['payload']
        assert finance.get(url).status_code==404
        stock=report['joint']['inventory']
        buy=report['joint']['purchase']
        assert stock['days']==days and stock['count']==1
        if days==7:
            assert buy['spent']==0 and '28 天' in buy['lines'][0]['hold']
        else:
            line=buy['lines'][0]
            assert line['vendor']=='乙' and line['qty']==6 and buy['spent']==6200

def test_dashboard_scope():
    url='/api/company/dashboard'
    assert client().get(url).status_code==401
    assert operator.get(url).status_code==403
    assert finance.get(url).status_code==403
    assert admin.get(url+'?period=missing').status_code==400
    data=admin.get(url+'?period=2026-01-09/2026-01-15').json()
    assert len(data['stores'])==1 and data['stores'][0]['shop']=='直营店'
    assert data['totals']['margin']==sum(x['margin'] for x in data['series'])==3500
    assert data['outcomes'][0]['delta']==7000 and data['outcomes'][0]['met']
    assert data['totals']['delta'] is None
    assert '2026-11-17/2026-11-30' not in data['periods']

def test_dashboard_revisions():
    from service.dashboard import rollup
    from types import SimpleNamespace
    def report(shop,margin,key):
        line=dict(n=1,net=1000,margin=margin,refund=0)
        payload=dict(first='2026-01-01',last='2026-01-01',source='u16_test',total=line,
            series=[dict(day='2026-01-01',values=line.copy())],prior=dict(margin=100))
        return SimpleNamespace(plan=dict(shop=shop),payload=payload,id=key,changed='now')
    rows=[report('A',200,'latest'),report('A',50,'old'),report('B',-90,'B'),
        report('C',600,'incomplete'),report('D',100,'mismatch'),report(None,500,'batch')]
    rows[3].payload['series'][0]['values']=None
    rows[4].payload['series'][0]['values']['margin']=200
    result=rollup(rows,'2026-01-01','2026-01-01')
    assert result['duplicates']==1 and len(result['omitted'])==2
    assert [s['id'] for s in result['stores']]==['latest','B']
    assert result['totals']['margin']==110 and result['totals']['delta']==-90

def test_financial_receipt(monkeypatch):
    from service import proof27
    route='/api/company/dashboard?period=2026-01-09/2026-01-15'
    item=admin.get(route).json()['outcomes'][0]
    endpoint='/api/company/proof27/'+item['baseline']+'/'+item['id']
    assert finance.post(endpoint,json={}).status_code==403
    assert admin.post(endpoint,json={}).status_code==409
    monkeypatch.setattr(proof27,'connected',lambda:True)
    entries=[]
    for key in ('baseline','id'):
        payload=admin.get(queue+'/'+item[key]).json()['payload']
        for pt in payload['series']:
            entries.append(dict(day=pt['day'],ref='sample',extra=100 if key=='id' else 0,
                **{k:pt['values'][k] for k in proof27.source.FIELDS}))
    monkeypatch.setattr(proof27.source,'statements',lambda *args:entries)
    out=admin.post(endpoint,json={}).json()
    assert out['normalized']==6300 and out['unitChange']>0
    assert out['ok'] and out['gross']==7000 and out['extraChange']==700 and out['net']==6300
    assert admin.get(route).json()['outcomes'][0]['proof']['net']==6300
    entries[0]['fee']+=1
    out=admin.post(endpoint,json={}).json()
    assert not out['ok'] and 'net' not in out and out['count']==1
    entries.pop()
    assert admin.post(endpoint,json={}).json()['count']==2
    assert not admin.get(route).json()['outcomes'][0]['proof']['ok']

def test_mysql_preview(monkeypatch):
    from service import proof27
    from contextlib import contextmanager
    from datetime import date
    class Cursor:
        def execute(self,sql,args):assert 'v_orders' in sql and args[0]=='验收门店'
        def fetchall(self):return [('a',date(2026,1,1),'平台','仓','商品',1,100,10,60,2,3)]
    @contextmanager
    def reader():yield Cursor()
    monkeypatch.setattr(proof27,'connected',lambda:True)
    monkeypatch.setattr(proof27.source,'reader',reader)
    route='/api/company/source27'
    args=dict(shop='验收门店',last='2026-01-01')
    assert operator.post(route,json=args).status_code==403
    preview=admin.post(route,json=args).json()
    assert preview['margin']==2500 and preview['lines']==1
    assert admin.post(route,json=dict(args,confirm='bad')).status_code==409
    job=admin.post(route,json=dict(args,confirm=preview['digest'])).json()
    assert job==admin.post(route,json=dict(args,confirm=preview['digest'])).json()
    assert server.reviews.run_one()
    assert admin.get(queue+'/'+job['id']).json()['payload']['total']['margin']==2500

def test_sync30(monkeypatch):
    from service import sync30 as s
    from datetime import date
    route='/api/company/sync30'
    args=dict(shop='同步测试',enabled=True)
    assert operator.post(route,json=args).status_code==403
    monkeypatch.setattr(s.proof,'connected',lambda:True)
    monkeypatch.setattr(s.source,'sources',lambda:[dict(shop=args['shop'],last='2026-01-01')])
    import contextlib
    rows=[('a',date(2026,1,1),'平台','仓','商品',1,100,10,60,2,3)]
    class Cursor:
        def execute(self,*args):pass
        def fetchall(self):return rows
    @contextlib.contextmanager
    def reader():yield Cursor()
    monkeypatch.setattr(s.source,'reader',reader)
    def tick():
        assert admin.post(route,json=args).status_code==200
        s.tick()
        return admin.get(route).json()[0]['receipt']['message']
    assert '新增 1' in tick()
    assert '新增 0' in tick()
    rows[0]=rows[0][:7]+(15,60,2,3)
    assert '修订 1' in tick()
    rows.append(rows[0])
    assert '重复' in tick()
    assert admin.post(route,json=dict(args,enabled=False)).status_code==200

def test_planner30(monkeypatch):
    from service import planner30 as p
    assert operator.post(queue,json=dict(source='demo',goal='查退款')).status_code==403
    assert admin.post(queue,json=dict(source='demo',goal='查退款',deepseek=False)).status_code==409
    monkeypatch.setattr(p.ds,'credentials',lambda:('test','mock'))
    monkeypatch.setattr(p.ds,'tools',lambda r:[(k,k,lambda:(True,'test',12)) for k in ('cost','sku','refund')])
    def choose(client,model,role,task,state,keys):
        return {k:v[0] for k,v in keys.items()}
    monkeypatch.setattr(p,'ask',choose)
    report=dict(total=dict(margin=10),decision=dict(risk='低',eligible=True),joint={})
    result=p.run(report,'查退款')
    assert result['calls']==5 and len(result['steps'])==3 and '暂缓' in result['priority']
    adapted=p.run(report,'查退款',{'refund':'优先复验'})
    assert adapted['steps'][1]['tool']=='refund' and '优先复验' in adapted['trace'][0]
    def fail(*args):raise ValueError()
    monkeypatch.setattr(p,'ask',fail)
    assert p.run(report,'查退款')['retry']

def test_local_boundary(monkeypatch):
    from service import reason27
    assert operator.post(queue,json=dict(source='demo',local=True)).status_code==403
    monkeypatch.setattr(reason27,'available',lambda:False)
    assert admin.post(queue,json=dict(source='demo',local=True)).status_code==409

def test_snapshot_roundtrip():
    import subprocess,sqlite3,pytest
    snapshot=here/'backup'
    target=here/'restored'
    cli=[sys.executable,'-B',str(ROOT/'backend/maintenance.py')]
    subprocess.run(cli+['backup',str(snapshot)],check=True)
    subprocess.run(cli+['restore',str(snapshot),str(target)],check=True)
    with sqlite3.connect(target/'workspace.db') as copy,sqlite3.connect(here/'tenant.db') as original:
        for table in ('members','reviews','staff22','access22','events','work22','receipts23','actions23','cases24','evidence27','sync30'):
            sql=f'select * from {table} order by 1,2'
            assert copy.execute(sql).fetchall()==original.execute(sql).fetchall()
    with sqlite3.connect(target/'data/operations.db') as db:
        assert db.execute('pragma integrity_check').fetchone()==('ok',)
    from maintenance import restore
    with pytest.raises(FileExistsError):restore(snapshot,target)
    (snapshot/'workspace.jsonl').write_bytes(b'corrupt')
    with pytest.raises(ValueError,match='Checksum'):restore(snapshot,here/'invalid')
