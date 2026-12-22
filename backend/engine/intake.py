"""Order-only snapshots. Revalidate every upload before committing a reviewed merge."""
from datetime import date
from pathlib import Path
import csv,io,json,hashlib
from fastapi import Form,UploadFile,HTTPException
import supply,warehouse,ops,briefing

HEAD=warehouse.HEAD
aliases={k:{supply.norm(s) for s in [k,*supply.ALIASES[k].split()]} for k in HEAD}
aliases['付款日期'].update(['支付成功时间','付款成功时间','支付完成时间','成交时间'])
aliases['实付'].update(['实收金额','买家实付金额'])
aliases['SKU'].update(['商家商品编码','商品sku编码'])
aliases['平台'].add('平台名称')


def digest(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def read_file(name,raw,tab):
    if not raw or len(raw)>15_000_000:raise ValueError('请选择非空、15 MB 以内的文件')
    if name.lower().endswith('.xlsx'):
        try:tabs=supply.decode([(name,raw)])
        except ValueError:raise
        except Exception:raise ValueError('无法读取工作簿，核对文件格式和加密设置。') from None
    elif name.lower().endswith('.csv'):
        try:text=raw.decode('utf-8-sig')
        except UnicodeDecodeError:text=raw.decode('gb18030')
        tabs={'CSV':supply.list_rows(csv.reader(io.StringIO(text)))}
    else:raise ValueError('请选择 XLSX 或 CSV')
    if not tabs:raise ValueError('未发现工作表')
    if not tab:tab=next(iter(tabs))
    if tab not in tabs:raise ValueError('工作表已变化，请重新选择')
    return list(tabs),tab,tabs[tab]


def match(row):
    ans=[]
    for key in HEAD:
        hits=[i for i,h in enumerate(row) if supply.norm(h) in aliases[key]]
        ans.append(hits[0] if len(hits)==1 else -1)
    return ans


def analyse(db,name,raw,shop,base,tab,line,mapping,confirm,replace):
    tabs,tab,rows=read_file(name,raw,tab)
    if not rows:raise ValueError('所选工作表为空')
    if not line:line=max(range(1,min(10,len(rows))+1),key=lambda i:sum(x>=0 for x in match(rows[i-1])))
    if not 1<=line<=min(len(rows),50):raise ValueError('表头行须在文件前 50 行内')
    header=[str(x or '')[:120] for x in rows[line-1]]
    if not header:raise ValueError('表头为空')
    idx=json.loads(mapping) if mapping else match(header)
    if not isinstance(idx,list) or len(idx)!=len(HEAD) or any(type(i)!=int or i< -1 or i>=len(header) for i in idx):
        raise ValueError('字段映射无效')
    result=dict(tabs=tabs,tab=tab,line=line,header=header,fields=HEAD,mapping=idx)
    if -1 in idx or len(set(idx))!=len(idx):
        if confirm:raise ValueError('映射不完整')
        return dict(result,warning='请为每个字段选择不同的来源列。成本、退款和费用不能留空。')
    shop=supply.clean(shop)
    if len(shop)>48:raise ValueError('店铺名称最多 48 字')
    old={}
    if base:
        if not db.execute('select 1 from import16 where id=?',(base,)).fetchone():raise ValueError('请选择新版订单批次')
        old={row[0]:list(row) for row in db.execute('select id,day,platform,wh,sku,qty,paid,refund,cost,fee,ship from uploads where batch=?',(base,))}
    seen={}
    errors=[]
    repeated=0
    for number,row in enumerate(rows[line:],line+1):
        if not any(x is not None and str(x).strip() for x in row):continue
        try:
            values=[]
            for key,i in zip(HEAD,idx):
                try:values.append(supply.parse(key,row[i] if i<len(row) else None))
                except ValueError as exc:raise ValueError(key+'：'+str(exc)) from exc
            if values[7]>values[6]:raise ValueError('退款超过实付')
            if values[1]>str(briefing.now().date()):raise ValueError('付款日晚于今天')
            values[0]=json.dumps([shop,values[2],values[0]],ensure_ascii=False,separators=(',',':'))
            if values[0] in seen:
                if seen[values[0]]!=values:raise ValueError('文件内同一订单行内容不同，请使用唯一子订单号')
                repeated+=1
            else:seen[values[0]]=values
        except ValueError as exc:errors.append(f'第 {number} 行 · {exc}')
    if errors:return dict(result,invalid=len(errors),errors=errors[:12])
    if not seen:raise ValueError('表头后没有订单')
    changes=[k for k,v in seen.items() if k in old and old[k]!=v]
    added=len(seen.keys()-old.keys())
    repeated+=len(seen)-added-len(changes)
    merged={**old,**seen}
    if len(merged)>100000:raise ValueError('合并超过 10 万行，请按期间拆分')
    dates={v[1] for v in merged.values()}
    first,last=min(dates),max(dates)
    missing=(date.fromisoformat(last)-date.fromisoformat(first)).days+1-len(dates)
    uid='u16_'+digest([merged[k] for k in sorted(merged)])[:28]
    token=digest([hashlib.sha256(raw).hexdigest(),shop,tab,line,idx,base,uid,name])
    shops={}
    for v in merged.values():
        group=shops.setdefault(json.loads(v[0])[0],[0,0,0,0])
        group[0]+=1
        group[1]+=v[6]
        group[2]+=v[7]
        group[3]+=v[6]-sum(v[7:])
    diff=[dict(order=json.loads(k)[2],platform=seen[k][2],fields=[HEAD[i] for i in range(1,len(HEAD)) if old[k][i]!=seen[k][i]],
               before=old[k][1:],after=seen[k][1:]) for k in changes[:10]]
    result.update(shop=shop,parent=base,file=name[:120],added=added,repeated=repeated,changed=len(changes),diff=diff,
                  n=len(merged),first=first,last=last,missing=missing,shops=shops,zero=sum(v[8]==0 for v in merged.values()),
                  token=token,at=briefing.now().isoformat(' ',timespec='seconds'))
    if not confirm:return result
    if confirm!=token:raise ValueError('预检内容发生变化，请重新核对')
    if changes and not replace:raise ValueError('请明确确认使用新记录更新冲突订单')
    if db.execute('select 1 from import16 where id=?',(uid,)).fetchone():return dict(id=uid,reused=True)
    title=f'{shop}'+(f' 等 {len(shops)} 店' if len(shops)>1 else '')+' · '+last+' · '+uid[-6:]
    warehouse.put(db,'uploads',[[uid,*v] for v in merged.values()])
    db.execute('insert into sources values(?,?,?,?,?)',(uid,title,len(merged),first,last))
    result.pop('token')
    result['header']=[header[i] for i in idx]
    db.execute('insert into import16 values(?,?)',(uid,json.dumps(result)))
    return dict(id=uid,reused=False)


def install(api):
    with warehouse.conn(ops.path) as db:
        db.execute('create table if not exists import16(id text primary key,payload text)')

    @api.post('/api/data16')
    def upload(file:UploadFile,shop:str=Form(...),base:str=Form(''),tab:str=Form(''),line:int=Form(0),
               mapping:str=Form(''),confirm:str=Form(''),replace:bool=Form(False)):
        ops.ensure_data()
        try:
            with warehouse.conn(ops.path) as db:
                if confirm:db.execute('begin immediate')
                return analyse(db,Path(file.filename or '').name,file.file.read(15000001),shop,base,tab,line,mapping,confirm,replace)
        except (ValueError,UnicodeError) as exc:raise HTTPException(400,str(exc)) from exc
        except (OSError,csv.Error,KeyError,supply.zipfile.BadZipFile) as exc:raise HTTPException(400,'文件无法读取，请检查格式') from exc

    @api.get('/api/data16/{key}')
    def info(key:str):
        with warehouse.conn(ops.path) as db:
            item=db.execute('select payload from import16 where id=?',(key,)).fetchone()
        if not item:raise HTTPException(404,'未找到订单批次')
        return json.loads(item[0])
