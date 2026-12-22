"""Select an investigation policy from reconciled, disjoint historical windows."""


def classify(measure):
    matches=[k for k,words in {'refund':['退款','退货'],'sku':['商品','SKU'],'cost':['成本','运费','平台费'],
                              'stock':['补货','库存']}.items() if any(w in measure.upper() for w in words)]
    return matches[0] if len(matches)==1 else None

def policy(samples):
    counts={}
    occupied=[]
    for start,end,kind,proof in sorted(samples,reverse=True,key=lambda x:x[1]):
        if not kind or not proof or not proof['ok'] or proof.get('unitChange') is None:continue
        if any(start<=b and end>=a for a,b in occupied):continue
        occupied.append((start,end))
        results=counts.setdefault(kind,[])
        results.append(proof['met'] and proof['net']>0 and proof['unitChange']>0)
    return {k:('优先复验' if sum(v)*3>=2*len(v) else '优先质疑' if sum(v)*3<=len(v) else '维持')
            for k,v in counts.items() if len(v)>=3}

def learn(shop,first,days):
    if not shop:return {}
    from . import tracking,proof27
    from .reviews import engine
    samples=[]
    with engine.connect() as db:
        for entry in tracking.history(db,shop):
            outcome=entry['result']
            if entry['shop']!=shop or not outcome or entry['last']>=first:continue
            base=db.execute(tracking.reports().where(tracking.j.c.id==entry['id'])).first()
            if not base or base.payload['days']!=days:continue
            proof=proof27.latest(db,entry['id'],outcome['id'])
            samples.append((base.payload['first'],entry['last'],classify(entry['measure']),proof))
    return policy(samples)
