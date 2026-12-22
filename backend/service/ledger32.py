import csv,io
from decimal import InvalidOperation
from .source27 import cents,FIELDS

HEADER='店铺,付款日期,单据编号,实付,退款,销货成本,平台费,履约费,额外费用'

def parse(text,shop,base,after):
    reader=csv.reader(io.StringIO(text.lstrip('\ufeff'),newline=''),strict=True)
    days={p['day'] for report in (base,after) for p in report['series']}
    result=[]
    try:
        if next(reader)!=HEADER.split(','):raise ValueError()
        for name,day,ref,*amounts in reader:
            if name!=shop or day not in days or not ref.strip() or len(amounts)!=6:raise ValueError()
            if any(len(x)>20 or 'e' in x.lower() for x in amounts):raise ValueError()
            values=[cents(x) for x in amounts]
            if min(values)<0 or max(values)>10**14:raise ValueError()
            result.append(dict(day=day,ref=ref,**dict(zip((*FIELDS,'extra'),values))))
    except (StopIteration,ValueError,InvalidOperation,csv.Error,ArithmeticError):
        raise ValueError('请按结算模板填写同店两期账单，金额为非负元，精确到分') from None
    return result
