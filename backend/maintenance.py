"""Offline snapshot and isolated restore. Never replace an existing workspace."""
import json,hashlib,os,sqlite3,shutil,argparse
from pathlib import Path
import sqlalchemy as sa
from service import storage

def digest(p):
    with p.open('rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(1048576),b''):h.update(block)
        return h.hexdigest()

def inventory(root):
    return {p.relative_to(root).as_posix():digest(p) for p in root.rglob('*') if p.is_file() and p!=root/'manifest.json'}

def backup(root):
    data=Path(os.getenv('OFFICE_DATA',storage.ROOT/'data')).resolve()
    if (data/'.worker.lock').exists():
        guard=(data/'.worker.lock').open('r+b')
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if root.resolve().is_relative_to(data):raise ValueError('Choose a separate backup directory')
    root.mkdir(parents=True)
    with storage.engine.connect() as db,(root/'workspace.jsonl').open('w',encoding='utf8') as f:
        meta=sa.MetaData()
        meta.reflect(db)
        for t in meta.sorted_tables:
            for row in db.execute(sa.select(t)).mappings():
                obj={k:v.hex() if isinstance(v,bytes) else v for k,v in row.items()}
                print(json.dumps([t.name,obj]),file=f)
    (root/'data').mkdir()
    for p in data.rglob('*'):
        if not p.is_file() or p.name==".worker.lock" or p.name.endswith(('-shm','-wal','-journal')):continue
        target=root/'data'/p.relative_to(data)
        target.parent.mkdir(parents=True,exist_ok=True)
        if p.suffix=='.db':
            with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as src,sqlite3.connect(target) as dst:
                src.backup(dst)
                if dst.execute('pragma integrity_check').fetchall()!=[('ok',)]:raise ValueError(p.name)
            src.close()
            dst.close()
        else:shutil.copy2(p,target)
    (root/'manifest.json').write_text(json.dumps(inventory(root)),'utf8')

def restore(root,target,mysql=False):
    if inventory(root)!=json.loads((root/'manifest.json').read_text('utf8')):raise ValueError('Checksum mismatch')
    if target.resolve().is_relative_to(root.resolve()):raise ValueError('Use a separate target')
    engine=storage.engine
    if mysql:
        if storage.engine.dialect.name!='mysql' or sa.inspect(storage.engine).get_table_names():
            raise ValueError('Requires empty MySQL schema')
    else:engine=sa.create_engine(sa.URL.create('sqlite',database=str(target/'workspace.db')))
    target.mkdir(parents=True)
    storage.migrate(engine)
    meta=sa.MetaData()
    meta.reflect(engine)
    counts={}
    with engine.begin() as db,(root/'workspace.jsonl').open(encoding='utf8') as f:
        for line in f:
            name,row=json.loads(line)
            if name=='alembic_version':
                if row['version_num'] not in ('2101','2201','2301','2401','2701','3001'):raise ValueError('Unknown revision')
                continue
            if name in ('enrollment','pulse22'):continue
            t=meta.tables[name]
            if name=='members':
                for col in ('hash','salt'):row[col]=bytes.fromhex(row[col])
            db.execute(t.insert().values(**row))
            counts[name]=counts.get(name,0)+1
        for name,n in counts.items():
            if db.scalar(sa.select(sa.func.count()).select_from(meta.tables[name]))!=n:raise ValueError(name)
    shutil.copytree(root/'data',target/'data')
    if inventory(target/'data')!=inventory(root/'data'):raise ValueError('Copy failed')

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('action',choices=['backup','restore','restore-empty-mysql'])
    cli.add_argument('snapshot',type=Path)
    cli.add_argument('target',nargs='?',type=Path)
    a=cli.parse_args()
    if a.action=='backup':backup(a.snapshot)
    elif a.target:restore(a.snapshot,a.target,a.action=='restore-empty-mysql')
    else:cli.error('Specify a new restore directory')
    print('OK',a.action)
