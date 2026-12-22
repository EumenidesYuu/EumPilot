"""Isolated creative API, orchestration and persistence tests. Never call a paid API."""
import json
import threading
import time

from fastapi.testclient import TestClient
from test_office import app, c
from test_data16 import commit, row
from creative import providers, media
from creative.jobs import Jobs
from warehouse import conn

BASE = "/api/creative"
JOBS = BASE + "/jobs"
DEFAULT = dict(name="原色牛皮纸袋", sku="OP0014", days=7, video="false")


def submit(**args):
    r = c.post(JOBS, data={**DEFAULT, **args})
    assert r.status_code == 202, r.text
    return JOBS + "/" + r.json()["id"]


def wait(url, expected="done"):
    for _ in range(300):
        job = c.get(url).json()
        if job["status"] in ("done", "failed", "cancelled"):
            assert job["status"] == expected, job
            return job
        time.sleep(.05)
    raise AssertionError("worker did not finish")


def test_product_context():
    data = c.get(BASE+"/products",params={"days":7}).json()
    p = data["items"][0]
    assert (p["sku"],p["qty"],p["margin"],p["available"]) == ("OP0014",42,69355,46)
    assert "尺寸" in p["strategy"]
    assert c.get(BASE+"/products?source=latest").status_code == 400
    key = commit([row],shop="创意店")
    item = c.get(BASE+"/products?source="+key).json()["items"][0]
    assert item["available"] is None and item["sku"] == "甲货" and item["margin"] == 3500
    assert c.post(JOBS,data={**DEFAULT, "source":key, "sku":"甲货"}).status_code == 400
    r = c.post(JOBS,data={**DEFAULT,"source":key,"sku":"甲货"},
               files={"file":("input.jpg",(app.LEGACY/"creative-sample.jpg").read_bytes())})
    assert wait(JOBS+"/"+r.json()["id"])["product"]["margin"] == 3500


def test_guard(monkeypatch):
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    assert not c.get(BASE+"/config").json()["available"]
    assert TestClient(app.app).post(JOBS,data=DEFAULT).status_code == 403
    assert c.post(JOBS,data={**DEFAULT,"mode":"hybrid"}).status_code == 400
    assert c.post(JOBS,data=DEFAULT, files={"file":("a.jpg",b"fake")}).status_code == 400
    assert c.post(JOBS,data=DEFAULT, files={"file":("b.jpg",b"x"*8388609)}).status_code == 413
    assert c.post(JOBS,data={**DEFAULT,"days":31}).status_code == 400


def test_labeled_sample_and_assets(monkeypatch):
    monkeypatch.setattr(providers,"chat",lambda *args:1/0)
    url=submit()
    job=wait(url)
    result=job["result"]
    assert result["vision"]["origin"]=="demo_label" and "classification" not in result["vision"]
    assert result["vision"]["matches"] and result["quality"]["passed"]
    assert job["progress"]==100 and "video" not in job["assets"]
    assert c.get(job["assets"]["poster"]).content.startswith(b"\x89PNG")
    assert c.get(job["assets"]["report"]).json()["result"] == result
    assert "attachment" in c.get(job["assets"]["copy"]+"?download=1").headers["content-disposition"]
    assert c.get(url+"/assets/creative.db").status_code == 404
    assert c.post(url+"/favorite",json={"favorite":True}).json()["favorite"]
    assert job["id"] in [j["id"] for j in c.get(JOBS+"?favorite=true&q=op0014").json()["items"]]
    new=c.post(url+"/retry").json()
    assert new["id"] != job["id"] and new["request"]["parent"] == job["id"]
    assert wait(JOBS+"/"+new["id"])["product"] == job["product"]
    assert c.post(url+"/delete").status_code == 200
    assert c.get(job["assets"]["poster"]).status_code == 404


def test_model_revision_without_business_data(monkeypatch):
    monkeypatch.setenv("DASHSCOPE_API_KEY","private-fixture")
    calls=[]
    def chat(system,prompt,image=None):
        calls.append(prompt)
        if image:
            data=dict(description="原色牛皮纸袋，带有提手",features=["双提手"],matches=True)
        elif len(calls)==2:
            data=dict(points=["原色纸面","双提手"])
        else:
            data=dict(title="全网最低" if len(calls)==3 else "原色纸袋",body="原色纸面，双提手，包装礼物前请先核对商品规格与尺寸。",cta="查看规格")
        return data, {"total_tokens":10}
    monkeypatch.setattr(providers,"chat",chat)
    job=wait(submit(mode="hybrid"))
    r=job["result"]
    assert len(calls)==4 and "全网最低" in calls[-1]
    assert "69355" not in str(calls) and "OP0014" not in str(calls)
    assert r["quality"]["passed"] and len(r["revisions"])==1
    assert "private-fixture" not in json.dumps(job)


def test_cloud_fallback(monkeypatch):
    monkeypatch.setenv("DASHSCOPE_API_KEY","fixture")
    def down(*args):
        raise providers.ProviderError("模拟离线")
    monkeypatch.setattr(providers,"chat",down)
    monkeypatch.setattr(providers,"generate_image",down)
    monkeypatch.setattr(providers,"generate_video",down)
    job=wait(submit(mode="cloud",video="true"))
    assert len(job["result"]["warnings"])==5
    assert c.get(job["assets"]["video"],headers={"Range":"bytes=0-15"}).status_code==206


def test_cancel_during_render(monkeypatch):
    entered,release=threading.Event(),threading.Event()
    def slow(*args):
        entered.set()
        release.wait(5)
    monkeypatch.setattr(media,"poster",slow)
    url=submit()
    try:
        assert entered.wait(10)
        assert c.post(url+"/retry").status_code==409
        assert c.post(url+"/delete").status_code==409
        assert c.post(url+"/cancel").status_code==200
    finally:
        release.set()
    wait(url,"cancelled")
    assert c.post(url+"/cancel").status_code==409


def test_restart_does_not_resubmit(tmp_path):
    jobs = Jobs(tmp_path)
    jobs.close()
    with conn(jobs.path) as db:
        db.execute("insert into jobs(id,status,assets,product,request) values('prev','running','[]','{}','{}')")
    restarted = Jobs(tmp_path)
    assert restarted.get("prev")["status"]=="failed"
    restarted.close()

def test_deepseek_text_only_and_revision(monkeypatch):
    calls=[]
    def chat(system,prompt):
        calls.append(prompt)
        if len(calls)==1:return dict(points=['多规格可选','适合分装面包']),{}
        return dict(title='多规格可选' if len(calls)==2 else '原色纸袋',body='原色纸面，留出手写空间。给朋友准备小礼物时，请先核对尺寸。',cta='核对尺寸'),{}
    monkeypatch.setattr(providers,'ds_pair',lambda:('fixture','deepseek-flash'))
    monkeypatch.setattr(providers,'ds_chat',chat)
    monkeypatch.setattr(providers,'chat',lambda *a:1/0)
    result=wait(submit(mode='deepseek'))['result']
    assert len(calls)==3 and result['quality']['passed']
    assert '多规格可选' not in result['points'] and result['warnings']
    assert 'OP0014' not in str(calls) and '69355' not in str(calls)

def test_lab34():
    original=submit()
    a=wait(original)
    b=c.post(original+'/challenge').json()
    assert c.post(original+'/challenge').json()['id']==b['id']
    key=JOBS+'/'+b['id']
    wait(key)
    pair=c.get(key+'/comparison').json()
    assert pair['A']['copy']!=pair['B']['copy']
    assert pair['A']['prompts']!=pair['B']['prompts']
    assert c.get(a['assets']['source']).content==c.get(pair['B']['assets']['source']).content
    assert c.post(key+'/challenge').status_code==409
    assert c.post(original+'/delete').status_code==409
    body=dict(winner='B',note='更明确的尺寸提醒')
    assert c.post(key+'/vote',json=body).json()['vote']['winner']=='B'
    assert c.post(key+'/vote',json=body).status_code==409
    assert c.post(key+'/delete').status_code==200
    assert c.post(original+'/delete').status_code==200

def test_director35(monkeypatch):
    from creative import fastwan35
    from pathlib import Path
    monkeypatch.setattr(fastwan35,'ready',lambda:True)
    monkeypatch.setattr(providers,'ds_pair',lambda:('fake','deepseek-flash'))
    monkeypatch.setattr(providers,'generate_video',lambda *a,**kw:1/0)
    calls=[]
    def render(prompt,src,dst,check):
        calls.append(prompt)
        Path(dst).write_bytes(b'video fixture')
    monkeypatch.setattr(fastwan35,'render',render)
    assert c.post(JOBS,data={**DEFAULT,'mode':'offline35'}).status_code==400
    offline=wait(submit(mode='offline35',video='true'))
    assert 'kraft paper' in calls[0] and offline['result']['video_model']==fastwan35.MODEL
    def chat(system,prompt):
        if '广告导演' in system:
            return dict(script='先核对礼物尺寸',opening='桌面柔光照明',motion='镜头向右移动',closing='特写纸袋提手'),{}
        raise providers.ProviderError('模拟离线')
    monkeypatch.setattr(providers,'ds_chat',chat)
    result=wait(submit(mode='ds35',video='true'))['result']
    assert '镜头向右移动' in calls[-1] and result['storyboard']['closing']=='特写纸袋提手'
    monkeypatch.setenv('DASHSCOPE_API_KEY','fixture')
    def denied(*args,**kwargs):raise providers.ProviderError('模拟欠费')
    monkeypatch.setattr(providers,'generate_video',denied)
    failed=wait(submit(mode='director',video='true'),expected='failed')
    assert failed['error']=='模拟欠费' and 'video' not in failed['assets']

def test_smooth36(monkeypatch):
    from creative import fastwan35
    monkeypatch.setattr(fastwan35,'ready',lambda:True)
    monkeypatch.setattr(providers,'ds_pair',lambda:('fixture','deepseek-flash'))
    seen=[]
    def render(prompt,source,target,check,smooth,progress):
        progress("视频解码",90)
        seen.append((prompt,smooth))
        target.write_bytes(b'smooth')
        target.with_name('native.mp4').write_bytes(b'native')
    monkeypatch.setattr(fastwan35,'render',render)
    def chat(system,prompt):
        if '广告导演' not in system:raise providers.ProviderError('fixture')
        return dict(script='一起来看细节',opening='镜头俯视商品',motion='向右平稳移动',closing='商品居中定格',
                    camera_prompt='Top down product photography. The camera moves right.'),{}
    monkeypatch.setattr(providers,'ds_chat',chat)
    video=wait(submit(mode='ds35',video='true',quality='smooth'))
    assert seen==[('Top down product photography. The camera moves right.',True)]
    assert c.get(video['assets']['native']).content==b'native'
    assert c.get(video['assets']['video']).content==b'smooth'
    assert '32 fps' in video['result']['video_profile']
    assert c.post(JOBS,data={**DEFAULT,'quality':'invalid'}).status_code==422

def test_progress36():
    from creative.fastwan35 import decode_progress
    assert decode_progress(b'| 1/4 - 1.23s/it') is None
    assert decode_progress(b'sample completed in 63s | 2/40 - 8.57s/it')==('视频解码 · 2/40',85)
    assert decode_progress(b'sample completed in 63s | 0/0 - 0.0it/s') is None
