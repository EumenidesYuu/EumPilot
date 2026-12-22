"""Offline acceptance benchmark. Run in a new process, never against the user's workspace."""
import os
import sys
import json
import sqlite3
import statistics
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for key in list(os.environ):
    if key.startswith(("MODEL_", "OP21_", "OP22_", "FEISHU_", "DASHSCOPE_", "LANGCHAIN_", "LANGSMITH_", "CREATIVE_")):
        del os.environ[key]
tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(OFFICE_DATA=tmp.name, PYTHON_DOTENV_DISABLED="1")
sys.path.insert(0, str(ROOT / "backend/engine"))
from fastapi.testclient import TestClient
from app import app
import ops

client = TestClient(app, headers={"x-office":"1"})
client.get("/api/bi").raise_for_status()
cases = []
with sqlite3.connect(ops.path) as db:
    for month in ("2026-06","2026-08","2026-11"):
        for label, formula in [("贡献利润","sum(paid-refund-cost-fee-ship)"),("净销售额","sum(paid-refund)"),("订单数","count(*)")]:
            value = db.execute(f"select {formula} from orders where day like ?",(month+"%",)).fetchone()[0]
            assert value is not None and value != 0
            cases.append((month.replace("-","年")+"月"+label,200,"rows",[[value]]))
cases.extend([("2026年11月利润",200,"choices",["profit"]),("2025年10月销售额",200,"rows",[])])
for q in ["净利润","2026年13月销售额","各省份销量","销售额和销量","平台销量前200"]:
    cases.append((q,400,"status",400))

results = []
for question, status, field, expected in cases:
    samples = []
    for _ in range(3):
        start = time.perf_counter()
        response = client.post("/api/bi/ask",json={"question":question})
        samples.append(round((time.perf_counter()-start)*1000,2))
        actual = response.status_code if field=="status" else response.json().get(field)
        if response.status_code != status or actual != expected:
            raise AssertionError((question,response.status_code,actual,expected))
    results.append(dict(question=question,field=field,expected=expected,actual=actual,ms=samples))

base = "/api/creative/jobs"
r = client.post(base,data=dict(name="原色牛皮纸袋",sku="OP0014",days=7,video="false",mode="local"))
r.raise_for_status()
for _ in range(600):
    job = client.get(base+"/"+r.json()["id"]).json()
    if job["status"] in ("done","failed"):
        break
    time.sleep(.05)
assert job["status"]=="done" and job["result"]["quality"]["passed"]
trace = [{k:v[k] for k in ("stage","model","ms")} for v in job["result"]["trace"]]
assert len(trace)>=5 and "poster" in job["assets"]
median = statistics.median(x for row in results for x in row["ms"])
report = dict(cases=results,median_ms=round(median,2),trace=trace)
print(json.dumps(report,ensure_ascii=False,indent=2))
if "--save" in sys.argv:
    (ROOT/"docs/benchmark.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")

