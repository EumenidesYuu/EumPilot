"""Read-only SKU summaries using the same snapshots and integer cents as studio20."""
from datetime import date, timedelta

import briefing
import ops
import team
import warehouse


SAMPLE_SKU = "OP0014"


def strategy_for(p):
    if p["available"] is not None and p["available"] <= 0:
        return "先核实库存，仅展示商品，不催单或承诺发货"
    if p["refund"] and p["refund"] * 10 >= p["net"] + p["refund"]:
        return "突出规格与适用场景，提醒下单前核对尺寸"
    if p["margin"] < 0:
        return "强调实际用途和选择依据，避免价格促销"
    return "从使用场景切入，展示商品细节，引导查看规格"


def products(source: str, days: int, q: str = "", *, exact: str | None = None):
    if source == "latest" or days not in (7, 14, 30):
        raise ValueError("请选择固定批次和 7、14 或 30 天周期")
    ops.ensure_data()
    with warehouse.conn(ops.path) as db:
        db.execute("begin")
        key, title, last = briefing.resolve(db, source)
        end = date.fromisoformat(last)
        if end > briefing.now().date():
            raise ValueError("最新付款日晚于今天")
        first = str(end - timedelta(days=days - 1))
        table, where, args = warehouse.table("orders", key)
        stock = team.inventory(db, key) if key == "demo" or key.startswith("s5_") else {}
        if exact is not None:
            where += " and sku=?"
            args.append(exact)
        args += [first, last]
        rows = db.execute(f"""
            select sku,count(*),sum(qty),sum(paid-refund),sum(refund),
                   sum(paid-refund-cost-fee-ship)
            from {table} where {where} and day between ? and ?
            group by sku order by sum(paid-refund) desc,sku
        """, args)
        items = []
        query = q.strip().casefold()
        for sku, n, qty, net, refund, margin in rows:
            name, available, _ = stock.get(sku, ("", None, None))
            if query and query not in f"{sku} {name}".casefold():
                continue
            p = dict(sku=sku, name=name, n=n, qty=qty, net=net, margin=margin,
                     refund=refund, available=available)
            p["strategy"] = strategy_for(p)
            items.append(p)
    if source == "demo":
        items.sort(key=lambda p: p["sku"] != SAMPLE_SKU)
    return dict(title=title, source=key, days=days, first=first, last=last, items=items[:60])


def snapshot(request):
    data = products(request["source"], request["days"], exact=request["sku"])
    items = data.pop("items")
    if not items:
        raise ValueError("该 SKU 在本批次的所选周期没有订单，请重新选择商品")
    return {**data, **items[0]}
