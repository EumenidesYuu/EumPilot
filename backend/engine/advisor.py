"""Rank only precomputed evidence. No user text or business identifiers in model input."""
import os
from typing import Literal
from pydantic import BaseModel, ConfigDict, StrictBool
import council


class Request(BaseModel):
    model_config = ConfigDict(extra='forbid')
    smart: StrictBool = False
    focus: Literal['sku','wh','platform'] = 'sku'
    metric: Literal['lowest','refunds','drag','changes'] = 'lowest'


class Choice(BaseModel):
    model_config = ConfigDict(extra='forbid')
    pick: str


PROMPT = ('你是经营复核员。根据最大负向因素、上轮关注点和已查结果，选择最值得核查的一项。'
          '只从 options 中选一个，优先解释利润下滑，再用另一个角度交叉核查。'
          'sku商品，wh仓库，platform平台。drag利润拖累，refunds退款，lowest当日最低利润，changes变化绝对值。'
          '仅输出 JSON {"pick":"sku.drag"}，不得生成数字或说明。')


def investigate(r, req):
    factors = r['factors7']
    driver = ('实付','退款','进货成本','平台费','履约费')[factors.index(min(factors))] if factors and min(factors)<0 else None
    dims = ['sku','wh'] + ([] if r['platform'] else ['platform'])
    focus = req.focus if req.focus in dims else 'sku'
    metrics = ['drag','lowest','refunds','changes']
    if driver=='退款':
        metrics.insert(0,metrics.pop(2))
    elif r['profit']<0 and (r['change7'] or 0)>=0:
        metrics.insert(0,metrics.pop(1))
    evidence = {}
    for metric in metrics:
        for dim in sorted(dims,key=lambda d:d!=focus):
            rows = r['groups'][dim][metric]
            if not rows or (metric=='lowest' and rows[0]['profit']>=0):
                continue
            evidence[dim+'.'+metric] = rows[0]
    if not evidence:
        evidence[focus+'.lowest'] = r['groups'][focus]['lowest'][0]
    results = []
    flags = dict(driver=driver,loss=r['profit']<0,baseline=factors is not None,
                 previous=focus+'.'+req.metric,checked=results)
    enabled = req.smart and all(os.getenv('MODEL_'+k) for k in ('URL','NAME','KEY'))
    fallback = req.smart and not enabled
    for _ in range(2):
        if not evidence:
            break
        options = list(evidence)
        if results:
            d,m = results[0]['pick'].split('.')
            # Prefer a different measure and dimension. Avoid repeating the same ranking.
            options = [k for k in options if k.split('.')[1]!=m] or options
            options.sort(key=lambda k:k.split('.')[0]==d)
        pick, used = options[0], False
        if enabled and len(options)>1:
            try:
                choice = council.model('单日调查',PROMPT,dict(flags,options=options),Choice)
                if choice.pick not in options:
                    raise ValueError('unavailable')
                pick, used = choice.pick, True
            except Exception:
                fallback, enabled = True, False
        row = evidence.pop(pick)
        results.append(dict(pick=pick,model=used,loss=row['profit']<0,
                            majority_refunds=0<r['values'][1]<2*row['refund'],
                            declined=(row['change7'] or 0)<0))
    return dict(driver=driver,steps=results,fallback=fallback)


def install(api, read):
    @api.post('/api/probe/{key}/advice')
    def advise(key:str, req:Request):
        return investigate(read(key),req)
