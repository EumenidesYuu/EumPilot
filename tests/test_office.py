from pathlib import Path
import os,tempfile,io
os.environ["OFFICE_DATA"]=tempfile.mkdtemp(dir=Path(__file__).parent,prefix="test-db-")
import app
from sales import validate, HEADER
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from docx import Document
import pytest
c=TestClient(app.app,headers={"x-office":"1"})
def test_demo(monkeypatch):
    a=c.post("/api/tasks").json()
    assert a["status"]=="待审批" and a["result"]["delta"]==-6300000
    url="/api/tasks/"+a["id"]
    assert c.post(url+"/send").status_code==409
    for kind in ["xlsx","docx"]:
        data=io.BytesIO(c.get("/download/"+a["id"]+"/"+kind).content)
        if kind=="xlsx": assert load_workbook(data).active["D8"].value==-63000
        else: assert "63,000" in Document(data).paragraphs[2].text
    assert c.post(url+"/approve").json()["status"]=="已通过"
    assert c.post(url+"/reject").status_code==409
    monkeypatch.setattr(app,"enabled",True)
    def timeout(*a,**kw): raise TimeoutError()
    monkeypatch.setattr(app.httpx,"post",timeout)
    assert c.post(url+"/send").json()["status"]=="待核实"
    assert c.post(url+"/send").status_code==409
    assert c.post(url+"/reset",data={"note":"未送达"}).status_code==200
    class Ok:
        def raise_for_status(self): pass
        def json(self): return {"code":0}
    monkeypatch.setattr(app.httpx,"post",lambda *a,**kw:Ok())
    assert c.post(url+"/send").json()["status"]=="已发送"
    assert c.post(url+"/send").status_code==409

def test_upload():
    data=(",".join(HEADER)+"\n一部,100,90\n二部,100,89\n三部,0,5").encode()
    a=c.post("/api/tasks",files={"file":("a.csv",data)},data={"instruction":"找出销售额下降超过10%的部门"}).json()
    assert "1 个。二部。" in a["summary"]
    assert c.post("/api/tasks/"+a["id"]+"/reject",data={"note":"更新表格"}).json()["status"]=="已退回"
    assert c.post("/api/tasks",data={"instruction":"直接发送"}).status_code==400

@pytest.mark.parametrize("rows",[[["合计",1,1]],[["A",1,2],["A",2,3]],[["A","=1+2",1]],[["A",0.001,1]]])
def test_inputs(rows):
    with pytest.raises(ValueError): validate([HEADER]+rows)

def test_fallback(monkeypatch):
    monkeypatch.setattr(app,"model",True)
    monkeypatch.setenv("MODEL_NAME","mock")
    monkeypatch.setenv("MODEL_URL","https://example.invalid")
    monkeypatch.setenv("MODEL_KEY","test")
    monkeypatch.setattr(app.httpx,"post",lambda *a,**kw: (_ for _ in ()).throw(TimeoutError()))
    a=c.post("/api/tasks",data={"ai":"true"}).json()
    assert "本地模板" in a["logs"][-1]

def test_resume(monkeypatch):
    orig=app.analyze
    async def bad(*args): raise ValueError()
    monkeypatch.setattr(app,"analyze",bad)
    assert c.post("/api/tasks").status_code==500
    i=c.get("/api/tasks").json()["tasks"][0]["id"]
    monkeypatch.setattr(app,"analyze",orig)
    assert c.post(f"/api/tasks/{i}/resume").json()["status"]=="待审批"

