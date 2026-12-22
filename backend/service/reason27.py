import json,os,time
import httpx
from .deepseek import URL,ready as available,credentials

def select(client,options,context,final,model):
    prompt=('你是经营分析员。refund 核查退款是否解释亏损，cost 检验销售成本，sku 检查亏损商品集中度，'
        'trend 比较前期，stock 核查缺货。只在给定候选中选一项。'
        +('综合已查证据选择最优先处理的一项，优先关注异常。' if final else '根据异常线索选择最值得继续调查的一项。'))
    prompt+=' 只输出 JSON 对象 {"pick":"候选项"}。'
    body=dict(model=model,messages=[dict(role='system',content=prompt),
        dict(role='user',content=json.dumps(dict(context,options=options),ensure_ascii=False))],
        response_format={'type':'json_object'},temperature=0,max_tokens=128)
    if 'flash' in body['model']:body['thinking']={'type':'disabled'}
    res=client.post(URL,json=body)
    res.raise_for_status()
    output=res.json()
    pick=json.loads(output['choices'][0]['message']['content'])['pick']
    if pick not in options:raise ValueError('invalid choice')
    return pick,output['usage']['completion_tokens']

def tools(report):
    t=report['total']
    yield 'cost','成本覆盖',lambda:(t['paid']-t['goods']-t['fee']-t['ship']<0,
        '扣除进货、平台与履约费用后，退款前余额',t['paid']-t['goods']-t['fee']-t['ship'])
    if t['refund']:
        yield 'refund','退款压力',lambda:(t['refund']*10>=t['paid'] or t['margin']<0<=t['margin']+t['refund'],
            '退款金额',t['refund'])
    worst=report['joint']['finance']['worst']
    yield 'sku','商品盈亏',lambda:(bool(worst),'符合样本要求的亏损商品中，最多三项合计贡献利润',sum(x['margin'] for x in worst))
    if report['prior']:
        delta=t['margin']-report['prior']['margin']
        yield 'trend','利润趋势',lambda:(delta<0,'与上期相比贡献利润变化',delta)
    if report['joint']['purchase']:
        buy=report['joint']['purchase']
        yield 'stock','补货约束',lambda:(bool(buy['count']),'按当前约束可选的含运金额',buy['spent'])

def run(report):
    out=dict(model=os.getenv('MODEL_NAME','DeepSeek'),status='未配置',steps=[],calls=0,tokens=0)
    pair=credentials()
    if not pair:return out
    key,model=pair
    out['model']=model
    candidates={key:(label,fn) for key,label,fn in tools(report)}
    state=dict(risk=report['decision']['risk'],loss=report['total']['margin']<0,observations={})
    start=time.monotonic()
    try:
        with httpx.Client(timeout=35,headers={'Authorization':'Bearer '+key},follow_redirects=False) as client:
            for _ in range(min(3,len(candidates))):
                remaining=[k for k in candidates if k not in state['observations']]
                if len(remaining)==1 and len(out['steps'])>=2:break
                pick,n=select(client,remaining,state,False,model)
                out['calls']+=1
                out['tokens']+=n
                label,fn=candidates[pick]
                flag,description,value=fn()
                state['observations'][pick]='异常' if flag else '未触发'
                out['steps'].append(dict(tool=pick,label=label,flag=flag,description=description,value=value))
            findings=[x['tool'] for x in out['steps'] if x['flag']]
            pick,n=select(client,findings or list(state['observations']),state,True,model)
            if findings and report['decision'].get('eligible'):
                advice={'cost':'先查商品成本、平台费和履约费。','sku':'先核对亏损商品的逐笔销售和退货成本。',
                    'refund':'优先复核退款与成本冲回。','trend':'先核实上期与本期的利润变动因素。','stock':'先核实库存覆盖天数及在途交期。'}
                report['joint'].update(summary=advice[pick],model=True)
            out.update(status='已完成',priority=candidates[pick][0] if findings else '未发现新增异常',
                calls=out['calls']+1,tokens=out['tokens']+n)
    except Exception as exc:out.update(status='DeepSeek 推理中断',error=str(exc.response.status_code) if isinstance(exc,httpx.HTTPStatusError) else type(exc).__name__)
    out['elapsed']=round(time.monotonic()-start,2)
    return out
