"""Constrained second opinion. All monetary evidence is computed locally."""
from typing import Literal
from pydantic import BaseModel,ConfigDict
import council

class Choice(BaseModel):
    model_config=ConfigDict(extra='forbid')
    pick:Literal['refund','cost','sales','mix']

checks={
    'refund':'按原订单核对退款原因、退货入库和成本冲回，避免重复计损。',
    'cost':'抽查低利润订单的进货价、平台费与履约费，核对异常扣费。',
    'sales':'按渠道拆分订单量与客单价，再检查活动折扣和流量变化。',
    'mix':'比较不同商品的销量占比和单笔利润，核实低毛利商品占比变化。',
}
fields={'paid':'实付','refund':'退款','goods':'销货成本','fee':'平台费','ship':'履约费'}

def assess(report,smart):
    t=report['total']
    prior=report['prior']
    deep=report['deep']
    delta=t['margin']-prior['margin'] if prior else None
    drivers=[dict(label=fields[x['field']],impact=x['impact']) for x in report['drivers'] if x['impact']<0]
    loss=t['margin']<0
    high=t['refund']>0 and t['refund']*10>=t['paid']
    weak=t['n']<5 or report['partial'] or any(not x['values'] for x in report['series'])
    risk='数据待补' if weak else '亏损' if loss else '利润下降' if delta is not None and delta<0 else '高退款' if high else '常规'
    options=[]
    if loss and t['margin']+t['refund']<0:options.append('cost')
    for x in report['drivers']:
        if x['impact']<0:
            options.append({'paid':'sales','refund':'refund'}.get(x['field'],'cost'))
    if high or (loss and t['refund']):options.append('refund')
    options=list(dict.fromkeys(options+['mix']))
    pick=options[0]
    model=False
    if smart and deep and not deep['fallback'] and not weak and len(options)>1:
        try:
            deep['calls']+=1
            choice=council.model('经营决策复核',
                '选择优先核验的假设。只返回 JSON {"pick":"选项"}，必须来自 options。'
                'cost 检查成本，refund 检查退款，sales 检查销售变化，mix 检查商品结构。'
                'without_refunds_loss 为真时退款无法独立解释亏损。禁止生成金额和业务指令。',
                dict(options=options,loss=loss,without_refunds_loss=t['margin']+t['refund']<0,
                     high_refund=high,decline=delta is not None and delta<0,
                     prior_available=prior is not None,small_group=deep['challenge']['n']<5),Choice)
            if choice.pick not in options:raise ValueError()
            pick=choice.pick
            model=True
        except Exception:deep['fallback']=True
    return dict(risk=risk,delta=delta,drivers=drivers,model=model,
        check='补齐已结束的付款日并核实样本，暂缓策略调整。' if weak else checks[pick],
        withoutRefund=t['margin']+t['refund'],eligible=not weak)
