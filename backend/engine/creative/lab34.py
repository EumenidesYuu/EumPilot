"""One challenger per completed creative. Reuse the original, never rebill A."""
from typing import Literal
from datetime import datetime, timezone
import sqlite3
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field
from warehouse import conn
from .jobs import FILES

class Vote(BaseModel):
    winner: Literal['A','B','neither']
    note: str = Field(min_length=2,max_length=200)

def metrics(job):
    result=job['result']
    trace=result.get('trace',[])
    return dict(id=job['id'],status=job['status'],version=result.get('version'),
                assets=job['assets'],copy=result.get('copy'),quality=result.get('quality'),
                warnings=result.get('warnings',[]),prompts=result.get('prompts',[]),
                ms=sum(x['ms'] for x in trace),revisions=len(result.get('revisions',[])),
                tokens=sum(x.get('usage',{}).get('total_tokens',0) for x in trace),
                models=list(dict.fromkeys(x['model'] for x in trace)))

def install(router,jobs):
    with conn(jobs.path) as db:
        db.execute("""create table if not exists votes34(
            challenger text primary key, baseline text, winner text, note text, actor text, created text)""")
        db.execute("""create index if not exists lab34_base on jobs(json_extract(request,'$.baseline34'))""")

    @router.post('/jobs/{key}/challenge')
    def challenge(key:str):
        with jobs.lock:
            old=jobs.get(key)
            if old['status']!='done' or old['request'].get('baseline34'):
                raise HTTPException(409,'请从已完成的原始任务发起对照')
            with conn(jobs.path) as db:
                row=db.execute("""select id from jobs where json_extract(request,'$.baseline34')=?
                    and status not in ('failed','cancelled') order by rowid desc limit 1""",(key,)).fetchone()
            if row:return jobs.get(row[0])
            image=jobs.root/key/FILES['source']
            if not image.is_file():raise HTTPException(409,'原图不存在')
            return jobs.submit(dict(old['request'],baseline34=key),old['product'],image)

    def pair(key):
        b=jobs.get(key)
        base=b['request'].get('baseline34')
        if not base:raise HTTPException(409,'需要对照任务')
        return jobs.get(base),b

    @router.get('/jobs/{key}/comparison')
    def compare(key:str):
        a,b=pair(key)
        with conn(jobs.path) as db:
            db.row_factory=sqlite3.Row
            vote=db.execute('select * from votes34 where challenger=?',(key,)).fetchone()
        return dict(A=metrics(a),B=metrics(b),mode=a['request']['mode'],sku=a['request']['sku'],
                    vote=dict(vote) if vote else None)

    @router.post('/jobs/{key}/vote')
    def vote(key:str,body:Vote,request:Request):
        with jobs.lock:
            a,b=pair(key)
            if b['status']!='done' or len(body.note.strip())<2:raise HTTPException(409,'请完成制作并填写理由')
            if body.winner!='neither' and not (a if body.winner=='A' else b)['result']['quality']['passed']:
                raise HTTPException(409,'该方案质检未通过，请先修订或选择均不采用')
            with conn(jobs.path) as db:
                if not db.execute('insert or ignore into votes34 values(?,?,?,?,?,?)',
                    (key,a['id'],body.winner,body.note.strip(),request.state.actor,
                     datetime.now(timezone.utc).isoformat())).rowcount:
                    raise HTTPException(409,'本组已经评审')
            request.state.event='创意评审 · '+key[:12]+' · '+body.winner
        return compare(key)
