"""Local purchase constraints. Consume complete expressions, then reject unresolved limits."""
import re
from decimal import Decimal

DIGITS = '零一二三四五六七八九'
NUM = r'(?:[0-9]+(?:\.[0-9]+)?[万千]?|[零〇一二两三四五六七八九十百千万]+)'
FIELDS = {'budget': '采购预算', 'deadline': '最长交期', 'safety': '安全库存'}
PREFIX = r'(?:为|是|在|按|设为|设置为|设到|设成|上限|控制在|不超过|最多|最长|不多于|最迟|约|[:：]){0,3}'
# A generic limit without a budget label must carry a currency unit.
PATTERNS = [
    ('safety', rf'安全库存{PREFIX}({NUM})天'),
    ('deadline', rf'(?:最长交期|交期|到货时间|交货期|到货){PREFIX}({NUM})天(?:以内|内)?(?:到货|交货)?'),
    ('deadline', rf'(?:最迟|最多|不超过|限)?({NUM})天(?:以内|内)?(?:到货|交货|送达|交期)'),
    ('budget', rf'(?:采购预算|预算|采购金额){PREFIX}[¥￥]?({NUM})元?(?:以内|内)?'),
    ('budget', rf'(?:控制在|不超过|使用|用|最多|上限|限额|[¥￥])({NUM})元(?:以内|内)?'),
    ('budget', rf'({NUM})元(?:以内|内|预算|采购预算)'),
]
ERROR = '请明确采购条件，例如「预算5000元，交期不超过5天，安全库存3天」。同一项只填写一个值。'


def number(raw):
    if raw[0].isascii():
        scale = {'万':10000, '千':1000}.get(raw[-1], 1)
        amount = Decimal(raw[:-1] if scale > 1 else raw) * scale
        if amount != int(amount):
            raise ValueError(ERROR)
        return int(amount)
    # Reject colloquial abbreviations such as 一万五, which can change the amount.
    raw = raw.replace('两','二').replace('〇','零')
    if all(c in DIGITS for c in raw):
        if len(raw)>1:
            raise ValueError(ERROR)
        return DIGITS.index(raw)
    if raw.count('万') > 1:
        raise ValueError(ERROR)
    if '万' in raw:
        left, right = raw.split('万')
        if not left or (right and not right.startswith('零') and '千' not in right):
            raise ValueError(ERROR)
        return number(left)*10000 + (number(right.removeprefix('零')) if right.strip('零') else 0)
    match = re.fullmatch(r'([一二三四五六七八九]千)?(零?[一二三四五六七八九]百)?(零?[一二三四五六七八九]?十)?(零?[一二三四五六七八九])?', raw)
    if not match:
        raise ValueError(ERROR)
    total, prev = 0, None
    for group, scale in zip(match.groups(), (1000,100,10,1)):
        if not group:
            continue
        if prev and scale < prev//10 and not group.startswith('零'):
            raise ValueError(ERROR)
        digit = group.lstrip('零')[0]
        total += (1 if digit == '十' else DIGITS.index(digit))*scale
        prev = scale
    return total


def parse_limits(text):
    remaining = re.sub(r'\s+', '', text)
    if re.search(r'\d,\d+(?![\d天])|[零〇一二两三四五六七八九十百千万\d]或[零〇一二两三四五六七八九十百千万\d]|至少|不低于|不少于|美元|美金|欧元', remaining):
        raise ValueError(ERROR)
    values = {}
    for key, pattern in PATTERNS:
        def consume(m):
            if key in values:
                raise ValueError(FIELDS[key]+'有多个值，请只保留一个。')
            if key != 'budget' and any(c in m[1] for c in '.万千'):
                raise ValueError(ERROR)
            values[key] = number(m[1])
            return '｜'
        remaining = re.sub(r'(?<![\d.负\-零〇一二两三四五六七八九十百千万])'+pattern+
                           r'(?![\d.天元万千百块a-zA-Z零〇一二两三四五六七八九十至到~～\-])', consume, remaining)
    remaining = remaining.replace('交期优先','')
    if re.search(r'预算|交期|交货期|到货|安全库存|采购金额|不超过|控制在|元|[¥￥]|[0-9一二两三四五六七八九十]万|[0-9一二两三四五六七八九十]天|｜(?:或|至|到|以上|以下|[~～\-])',remaining):
        raise ValueError(ERROR)
    return values
