"""Storage and migration entry point. Avoid embedding credentials in URLs or logs."""
import os
from pathlib import Path
from contextlib import contextmanager
from sqlalchemy import create_engine,URL
from alembic.config import Config
from alembic import command

ROOT=Path(__file__).resolve().parents[2]


def url():
    if os.getenv('OP21_TEST_DB'):
        return URL.create('sqlite',database=os.environ['OP21_TEST_DB'])
    if os.getenv('OP21_CONTAINER') != '1':
        state = ROOT / 'data'
        state.mkdir(exist_ok=True)
        return URL.create('sqlite', database=str(state / 'workspace.db'))
    pwd = os.environ['OP21_DB_PASSWORD']
    return URL.create('mysql+pymysql',username='op21_local',password=pwd,
                      host=os.getenv('OP21_DB_HOST','127.0.0.1'),database='officepilot21',query={'charset':'utf8mb4'})


engine=create_engine(url(),pool_pre_ping=True,hide_parameters=True)


def migrate(target=None):
    cfg=Config()
    cfg.set_main_option('script_location',str(ROOT/'backend/migrations'))
    with (target if target is not None else engine).connect() as c:
        cfg.attributes['connection']=c
        command.upgrade(cfg,'head')


class Workspace:
    """Backend for the existing workspace authentication queries."""
    def __init__(self,conn):self.conn=conn
    def execute(self,sql,params=()):
        if sql=='begin immediate':
            return self.conn.exec_driver_sql('update enrollment set id=id where id=1')
        if self.conn.dialect.name=='mysql':
            sql=sql.replace('insert or ignore','insert ignore').replace('?','%s')
        return self.conn.exec_driver_sql(sql,params)


@contextmanager
def workspace():
    with engine.begin() as conn:
        yield Workspace(conn)


if __name__=='__main__':migrate()
