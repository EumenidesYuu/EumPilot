"""Versioned local metric documents. Lexical BM25 + sparse alias vectors + RRF."""
import re, math
from collections import Counter
from dataclasses import dataclass

@dataclass(frozen=True)
class Metric:
    key:str
    name:str
    aliases:str
    definition:str
    formula:str
    unit:str="元"

    @property
    def terms(self):
        return [self.name,*self.aliases.split()]
    def doc(self):
        return dict(key=self.key,name=self.name,aliases=self.aliases,definition=self.definition,
                    formula=self.formula,unit=self.unit,version="订单口径 v1 · 按付款日")

METRICS=[
 Metric("profit","贡献利润","商品利润 订单利润 赚了多少 赚多少钱 盈利","实付减去退款、销售成本、平台费及履约费，未扣固定开支","SUM(o.paid-o.refund-o.cost-o.fee-o.ship)"),
 Metric("sales","销售额","实付金额 实付额 实收总额 成交额 gmv 卖了多少钱","订单实付合计，包含已退款部分","SUM(o.paid)"),
 Metric("net","净销售额","退款后收入 净收入 净实收","实付减退款，不扣除成本","SUM(o.paid-o.refund)"),
 Metric("refund","退款金额","退款额 退了多少钱","订单累计退款，按原订单付款月统计","SUM(o.refund)"),
 Metric("refund_share","退款金额占比","退款率 退款金额占实付比例 退款额占比","退款金额合计 ÷ 实付合计，按原订单付款月统计。只统计实付合计大于零的分组，不能解释为退款订单比例","100.0 * SUM(o.refund) / SUM(o.paid)","%"),
 Metric("cost","销售成本","销货成本 商品成本 货品成本","订单记录的商品成本，不含履约费","SUM(o.cost)"),
 Metric("fee","平台费","平台佣金 平台服务费","平台收取的费用","SUM(o.fee)"),
 Metric("ship","履约费","运费 物流费 配送费","订单履约费用合计","SUM(o.ship)"),
 Metric("orders","订单数","订单量 单量 多少单 几单 订单笔数","每个订单计一次，包含退款订单","COUNT(o.id)","单"),
 Metric("units","销量","销售量 销售件数 卖出多少件 卖了多少件","订单件数，含已退款订单","SUM(o.qty)","件"),
 Metric("avg","客单价","平均订单金额 每单均价","每笔订单平均实付，包含退款订单","AVG(o.paid)")]
BY_KEY={m.key:m for m in METRICS}

def tokens(text):
    return Counter(
        re.findall('[a-z0-9]+',text.lower())+re.findall(r'(?=([\u4e00-\u9fff]{2}))',text))

def concepts(text):
    words=tokens(text)
    for m in METRICS:
        if any(t in text for t in m.terms):words['@'+m.key]=6
    return words

DOCS=[' '.join(m.terms)+' '+m.definition for m in METRICS]
INDEX=[tokens(d) for d in DOCS]
AVG=sum(map(lambda v:sum(v.values()),INDEX))/len(INDEX)
VECTORS=[concepts(d) for d in DOCS]

def retrieve(q):
    query=tokens(q);vec=concepts(q)
    weight={w:math.log((len(INDEX)+1)/(.5+sum(w in doc for doc in INDEX))) for w in query}
    lex=[sum(weight[w]*doc[w]*2.2/(doc[w]+1.2*(.25+.75*sum(doc.values())/AVG)) for w in query) for doc in INDEX]
    norm=lambda v:math.sqrt(sum(x*x for x in v.values())) or 1
    sim=[sum(vec[w]*d[w] for w in vec)/(norm(vec)*norm(d)) for d in VECTORS]
    score=Counter()
    for values in (lex,sim):
        for rank,i in enumerate(sorted(range(len(values)),key=values.__getitem__,reverse=True),1):
            if values[i]>0:score[i]+=1/(60+rank)
    matches=[];occupied=set()
    for word,m in sorted(((t,m) for m in METRICS for t in m.terms),key=lambda x:-len(x[0])):
        for hit in re.finditer(re.escape(word),q):
            span=set(range(*hit.span()))
            if not occupied.intersection(span):
                occupied.update(span)
                if m.key not in matches:matches.append(m.key)
    ranked=sorted(score,key=lambda i:(METRICS[i].key in matches,score[i]),reverse=True)
    return matches,[dict(**METRICS[i].doc(),bm25=round(lex[i],3),cosine=round(sim[i],3),rrf=round(score[i],5)) for i in ranked[:3]]

