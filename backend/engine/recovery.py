"""Local recovery planner. Only invalid results and their dependencies may be replaced."""
import uuid

def explain(step):
    err=step.get('error','')
    if '没有返回商品' in err:
        return '查询为空','核对订单日期和过滤条件。修正问数后再采购，不会扩大到全部商品。'
    if '单独分组' in err:
        return '分组不匹配','采购需要按商品或 SKU 排名，请将平台或地区分组改为商品。'
    if '前置问数失败' in err:
        return '等待前置结果','先修复智能问数，采购仅使用修复后查到的商品。'
    if step['kind']=='profit':
        return '归因未完成','核对该批次是否覆盖两个完整月份，并确认基期早于分析月。'
    if step['kind']=='bi':
        return '查询未完成','检查指标、口径和时间条件，每次只查一个指标。'
    if step['kind']=='buy':
        return '采购未完成','核对库存、报价和预算。原查询有效时可沿用其结果。'
    return '表格任务未完成','检查工作表名称、表头和异常行。只需重新提供失败项所需的表格。'

def plan(job):
    steps=job['steps']
    retry={t['id'] for t in steps if t['state']=='失败'}
    if not retry:return None
    for t in steps:
        if t['id'] in retry and t.get('depends'):
            q=next(s for s in steps if s['id']==t['depends'])
            snap=q.get('snapshot',{})
            labels=set(snap.get('labels',[]))
            if not snap.get('rows') or 'SKU' not in labels or labels-{'SKU','商品名称'}:
                retry.add(q['id'])
    return dict(redo=[s['kind'] for s in steps if s['id'] in retry],
                keep=[s['kind'] for s in steps if s['id'] not in retry],
                diagnostics=[dict(kind=t['kind'],reason=why,action=action) for t in steps if t['state']=='失败' for why,action in [explain(t)]])

def restore(old,bundle,text,source,blob,payload,tools):
    import dispatch
    spec=plan(old)
    if not old.get('ended') or not spec:raise ValueError('没有可修复的失败项')
    if bundle.source!=old.get('batch','demo'):raise ValueError('修复必须使用原批次，换批次请新建计划')
    if [i.kind for i in bundle.items]!=spec['redo']:raise ValueError('修复项与原计划不一致，请重新打开')
    # Prepare the parent query for validation only. Restore its original snapshot and ID below.
    original={t['kind']:t for t in old['steps']}
    changes={i.kind:i for i in bundle.items}
    if 'buy' in changes:
        if changes['buy'].linked!=bool(original['buy'].get('depends')):raise ValueError('局部修复不能修改采购关联范围')
        if changes['buy'].linked and 'bi' not in changes:
            bundle.items.insert(0,dispatch.Item(**original['bi']['config']))
    fresh={t['kind']:t for t in dispatch.prepare(bundle,text,source,blob,payload,tools)}
    merged=[]
    for k,t in original.items():
        if k in changes:
            t=fresh[k]
            if t.get('depends'):t['depends']=next(s['id'] for s in merged if s['kind']=='bi')
        else:
            t.pop('body',None)
            t.setdefault('config',dispatch.Item(kind=k,limit=t.get('limit',0)).model_dump())
            t['reused']=old['id']
        merged.append(t)
    return merged

def pause(job,step,now):
    job.update(status='等待确认',checkpoint=uuid.uuid4().hex,paused_at=now(),last_step=step['id'])

