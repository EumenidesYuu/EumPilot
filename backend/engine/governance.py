"""Local, opt-in access control for the desktop workspace."""
import os,hashlib,hmac,secrets,sqlite3,threading,time,uuid,re
from contextlib import closing
from datetime import datetime
from typing import Literal
from fastapi import HTTPException,Request,Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel,ConfigDict,Field,SecretStr,StrictBool
import warehouse,ops


class Login(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(pattern=r'^[a-zA-Z0-9_\u4e00-\u9fff-]{2,32}$')
    password:SecretStr=Field(min_length=10,max_length=128)


class Member(Login):
    role:Literal['运营','财务']


class Toggle(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str
    enabled:StrictBool


class Rotate(BaseModel):
    model_config=ConfigDict(extra='forbid')
    old:SecretStr=Field(min_length=10,max_length=128)
    new:SecretStr=Field(min_length=10,max_length=128)


class Vote(BaseModel):
    model_config=ConfigDict(extra='forbid')
    task:str=Field(pattern='^[a-f0-9-]{8,40}$')
    action:Literal['approve','reject']
    note:str=Field(min_length=1,max_length=200)


def digest(p,salt):
    return hashlib.pbkdf2_hmac('sha256',p.get_secret_value().encode(),salt,600000)


def install(a):
    api=a.app
    commercial=os.getenv('OP21_SERVER')=='1'
    if commercial:
        from service.storage import workspace as connect
    else:
        path=a.DATA/'workspace.db'
        def connect():return warehouse.conn(path)
        with connect() as db:
            db.executescript("""
            create table if not exists members(name text primary key,role text,salt blob,hash blob,enabled integer);
            create table if not exists events(at text,actor text,action text,result integer);
            """)
    api.state.setup15=(os.getenv('OP21_SETUP') if commercial else None) or secrets.token_urlsafe(32)
    if commercial and len(api.state.setup15)<24:raise ValueError('初始化口令至少 24 位')
    sessions={}
    failures={}
    lock=threading.RLock()
    cookie='office_'+secrets.token_hex(8)
    prefix='/api/workspace/'
    public={prefix+x for x in ('session','login','start')}
    def audit(name,action,code):
        with connect() as db:
            db.execute('insert into events(at,actor,action,result) values(?,?,?,?)',(datetime.now().isoformat(' ',timespec='seconds'),name,action,code))

    @api.middleware('http')
    async def access(req:Request,call_next):
        p=req.url.path
        if p=='/' or p.startswith('/static/') or (commercial and p in ('/workbench','/console.js','/console.css','/healthz','/readyz')):
            return await call_next(req)
        with connect() as db:
            active=bool(db.execute('select 1 from members limit 1').fetchone())
            token=req.cookies.get(cookie,'')
            with lock:
                name,expiry=sessions.get(token,('',0))
            member=db.execute('select name,role from members where name=? and enabled=1',(name,)).fetchone() if expiry>time.monotonic() else None
        user,role=member or ('','')
        req.state.actor=user
        req.state.role=role
        req.state.active=active
        post=req.method=='POST'
        allowed=p in public or (not commercial and not active and not p.startswith(prefix)) or role=='管理员'
        if commercial and active and post and p=='/api/intake24':
            allowed=True  # Exact route also requires its own shop token.
        if role:
            allowed |= p in (prefix+'logout',prefix+'password')
            if commercial and p.startswith('/api/company/'):allowed=True
            if not commercial and role=='运营':
                allowed |= (req.method=='GET' and p=='/api/monitor') or (req.method in ('GET','POST') and bool(re.fullmatch('/api/monitor/[a-f0-9]{32}',p)))
            if not commercial and role=='财务':
                allowed |= p in (prefix+'queue',prefix+'vote')
        if not allowed:
            if user and post:audit(user,'拒绝访问',403)
            return JSONResponse({'detail':'请登录或重新登录' if not user else '该账号无此权限'},status_code=403 if user else 401)
        resp=await call_next(req)
        if post and (active or p==prefix+'start'):
            route=getattr(req.scope.get('route'),'path','未知操作')
            if route=='/api/monitor/{key}':
                route='巡检跟进 · '+req.path_params['key'][:12]
            if route=='/api/tasks/{i}/{action}' and resp.status_code<300:
                route='任务操作 · '+req.path_params['action']+' · '+req.path_params['i'][:12]
            audit(req.state.actor or '未登录',getattr(req.state,'event',route),resp.status_code)
        return resp

    def grant(resp,name):
        token=secrets.token_urlsafe(32)
        with lock:
            for t,(_,until) in list(sessions.items()):
                if until<=time.monotonic():sessions.pop(t,None)
            sessions[token]=(name,time.monotonic()+8*3600)
        resp.set_cookie(cookie,token,secure=bool(os.getenv("OP22_LAN_IP")),httponly=True,samesite='strict',max_age=8*3600)
        return {'ok':True}

    @api.get(prefix+'session')
    def session(request:Request):
        s=request.state
        return dict(active=s.active,name=s.actor,role=s.role)

    @api.post(prefix+'start')
    def start(request:Request,response:Response,b:Login):
        if not secrets.compare_digest(request.headers.get('x-setup','').encode(),api.state.setup15.encode()):
            raise HTTPException(403,'请从桌面版主窗口启用协作。')
        salt=secrets.token_bytes(16)
        with connect() as db:
            db.execute('begin immediate')
            if db.execute('select 1 from members').fetchone():raise HTTPException(409,'管理员已建立')
            db.execute('insert into members values(?,?,?,?,1)',(b.name,'管理员',salt,digest(b.password,salt)))
        request.state.actor=b.name
        request.state.event='启用本机协作'
        return grant(response,b.name)

    @api.post(prefix+'login')
    def login(request:Request,response:Response,b:Login):
        with connect() as db:
            row=db.execute('select salt,hash,name from members where name=? and enabled=1',(b.name,)).fetchone()
            if row and row[2]!=b.name:row=None
        with lock:
            now=time.monotonic()
            bad=[x for x in failures.get(b.name,[]) if now-x<60]
            if len(bad)>=5:raise HTTPException(429,'尝试次数过多，请稍后再试')
            if not row or not hmac.compare_digest(digest(b.password,row[0]),row[1]):
                if row:failures[b.name]=bad+[now]
                raise HTTPException(401,'账号或密码不正确，或账号已停用')
            failures.pop(b.name,None)
        request.state.actor=b.name
        request.state.event='登录'
        return grant(response,b.name)

    @api.post(prefix+'logout')
    def logout(request:Request,response:Response):
        with lock:sessions.pop(request.cookies.get(cookie),None)
        response.delete_cookie(cookie)
        request.state.event='退出'
        return {'ok':True}

    @api.post(prefix+'password')
    def rotate(request:Request,response:Response,b:Rotate):
        name=request.state.actor
        with connect() as db:
            row=db.execute('select salt,hash from members where name=? and enabled=1',(name,)).fetchone()
            if not row or not hmac.compare_digest(digest(b.old,row[0]),row[1]):
                raise HTTPException(400,'当前密码错误')
            salt=secrets.token_bytes(16)
            if not db.execute('update members set salt=?,hash=? where name=? and hash=? and enabled=1',
                              (salt,digest(b.new,salt),name,row[1])).rowcount:
                raise HTTPException(409,'账号已变更，请重新登录')
        with lock:
            for token,(user,_) in list(sessions.items()):
                if user==name:sessions.pop(token,None)
        request.state.event='修改密码'
        response.delete_cookie(cookie)
        return {'ok':True}

    @api.get(prefix+'admin')
    def admin():
        with connect() as db:
            if commercial:
                return dict(members=[list(row) for row in db.execute('select name,role,enabled from members order by name')],
                            events=[list(row) for row in db.execute('select at,actor,action,result from events order by seq desc limit 60')])
            return dict(members=db.execute('select name,role,enabled from members order by rowid').fetchall(),
                        events=db.execute('select * from events order by rowid desc limit 60').fetchall())

    @api.post(prefix+'member')
    def add(request:Request,b:Member):
        salt=secrets.token_bytes(16)
        with connect() as db:
            if not db.execute('insert or ignore into members values(?,?,?,?,1)',(b.name,b.role,salt,digest(b.password,salt))).rowcount:
                raise HTTPException(409,'账号已存在')
        request.state.event='新增'+b.role+' · '+b.name
        return {'ok':True}

    @api.post(prefix+'toggle')
    def toggle(request:Request,b:Toggle):
        with connect() as db:
            if not db.execute("update members set enabled=? where name=? and role!='管理员'",(int(b.enabled),b.name)).rowcount:
                raise HTTPException(400,'请选择成员账号')
        with lock:
            for token,(name,_) in list(sessions.items()):
                if name==b.name:sessions.pop(token,None)
        request.state.event=('启用' if b.enabled else '停用')+' · '+b.name
        return {'ok':True}

    @api.get(prefix+'queue')
    def queue():
        with closing(a.connect()) as db:
            rows=db.execute("select id,created from tasks where status='待审批' order by rowid desc limit 50").fetchall()
        return [dict(id=i,at=t,summary=a.detail(i).get('summary','')) for i,t in rows]

    @api.post(prefix+'vote')
    def vote(request:Request,b:Vote):
        if not b.note.strip():raise HTTPException(400,'请填写审批意见')
        request.state.event=('通过' if b.action=='approve' else '驳回')+' · '+b.task
        result=a.act(b.task,b.action,b.note)
        return dict(status=result['status'])

    @api.post(prefix+'backup')
    def backup(request:Request):
        folder=a.DATA.parent/'backups'/'operations'
        folder.mkdir(exist_ok=True,parents=True)
        name=datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]+'.db'
        target=folder/name
        with closing(sqlite3.connect(ops.path)) as src,closing(sqlite3.connect(target)) as dest:
            src.backup(dest)
            with closing(sqlite3.connect(':memory:')) as restored:
                dest.backup(restored)
                if restored.execute('pragma integrity_check').fetchall()!=[('ok',)]:
                    raise HTTPException(500,'恢复校验失败')
                tables=restored.execute("select count(*) from sqlite_master where type='table'").fetchone()[0]
        request.state.event='经营库备份验证 · '+name
        return dict(path=str(target),tables=tables)
