"""Bounded single-process workers with durable job history and explicit retries."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import logging
from pathlib import Path
import shutil
import sqlite3
import threading
import uuid

from fastapi import HTTPException
from warehouse import conn

from . import providers
from .workflow import Production

FILES = {"native":"native.mp4", "source": "source.jpg", "poster": "poster.png", "video": "video.mp4",
         "copy": "copy.txt", "report": "report.json"}
TERMINAL = ("failed", "done", "cancelled")
logger = logging.getLogger(__name__)


class Cancelled(Exception):
    pass


def encode(obj):
    return json.dumps(obj, ensure_ascii=False)


def payload(row):
    job = dict(row)
    job.pop("search")
    for field in ("request", "product", "result", "assets"):
        job[field] = json.loads(job[field])
    job["favorite"] = bool(job["favorite"])
    job["assets"] = {k: f"/api/creative/jobs/{job['id']}/assets/{k}" for k in job["assets"]}
    return job


class Jobs:
    def __init__(self, data: Path):
        self.root = data / "creative"
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = data / "creative.db"
        self.lock = threading.RLock()
        self.events = {}
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="creative")
        with conn(self.path) as db:
            db.executescript("""
                create table if not exists jobs (
                    id text primary key,created text,status text,stage text,
                    progress integer default 0,favorite integer default 0,error text default '',
                    request text,product text,result text default '{}',assets text,search text
                );
                update jobs set status='failed',stage='已中断',
                    error='上次运行中断。请先核对云端任务，再按需重新生成。'
                    where status in ('queued','running','cancelling');
            """)

    def close(self):
        with self.lock:
            for event in self.events.values():
                event.set()
        self.pool.shutdown(wait=False)

    def get(self, key):
        with conn(self.path) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("select * from jobs where id=?", (key,)).fetchone()
        if not row:
            raise HTTPException(404, "任务不存在或已删除")
        return payload(row)

    def search(self, q, favorite, offset):
        with conn(self.path) as db:
            db.row_factory = sqlite3.Row
            db.execute("begin")
            where = " from jobs where instr(search,?) and favorite>=?"
            args = [q.strip().casefold(), int(favorite)]
            total = db.execute("select count(*)" + where, args).fetchone()[0]
            rows = db.execute("select *" + where + " order by rowid desc limit 20 offset ?", [*args, offset])
            return dict(total=total, items=[payload(x) for x in rows])

    def submit(self, req, product, image):
        from .media import normalize

        from . import fastwan35
        if req["mode"] in ("ds35","offline35") and not fastwan35.ready():
            raise HTTPException(409,"本机 FastWan 尚未就绪")
        if req["mode"] in ("director","ds35","offline35") and not req["video"]:
            raise HTTPException(400,"导演模式需要开启视频")
        if req["mode"] in ("director","deepseek","ds35") and not providers.ds_pair():
            raise HTTPException(400, "未配置 DeepSeek，请选择本机制作")
        if req["mode"] in ("hybrid","cloud","director") and not providers.capabilities()["available"]:
            raise HTTPException(400, "未配置百炼密钥，请选择本机制作")
        key = uuid.uuid4().hex
        folder = self.root / key
        search = " ".join((req["sku"], req["name"], req["platform"], req["style"], product["title"]))
        with self.lock:
            if len(self.events) >= 12:
                raise HTTPException(429, "创意队列已满，请稍后再试")
            folder.mkdir()
            try:
                if isinstance(image, Path):
                    shutil.copyfile(image, folder / FILES["source"])
                else:
                    normalize(image, folder / FILES["source"])
                with conn(self.path) as db:
                    db.execute("""insert into jobs(id,created,status,stage,request,product,assets,search)
                                  values(?,?,'queued','等待制作',?,?,?,?)""",
                               (key, datetime.now().isoformat(" ", timespec="seconds"), encode(req),
                                encode(product), encode(["source"]), search.casefold()))
                event = self.events[key] = threading.Event()
                self.pool.submit(self._run, key, event)
            except Exception:
                self.events.pop(key, None)
                with conn(self.path) as db:
                    db.execute("delete from jobs where id=?", (key,))
                shutil.rmtree(folder, ignore_errors=True)
                raise
        return self.get(key)

    def retry(self, key):
        with self.lock:
            old = self.get(key)
            if old["status"] not in TERMINAL:
                raise HTTPException(409, "制作中的任务不可重复提交")
            if old['request'].get('baseline34'):
                raise HTTPException(409,'请从原始任务进入对照实验')
            source = self.root / key / FILES["source"]
            if not source.is_file():
                raise HTTPException(409, "商品图已丢失，请重新上传")
            return self.submit(dict(old["request"], parent=key), old["product"], source)

    def cancel(self, key):
        with self.lock:
            job = self.get(key)
            if job["status"] in TERMINAL or key not in self.events:
                raise HTTPException(409, "任务已结束，请刷新")
            self.events[key].set()
            self._save(key, status="cancelling", stage="正在取消")
        return self.get(key)

    def favorite(self, key, value):
        self._save(key, favorite=int(value))
        return self.get(key)

    def delete(self, key):
        with self.lock:
            if self.get(key)["status"] not in TERMINAL:
                raise HTTPException(409, "请先取消或等待任务结束")
            with conn(self.path) as db:
                if db.execute("select 1 from jobs where json_extract(request,'$.baseline34')=?",(key,)).fetchone():
                    raise HTTPException(409,'请先删除关联的 B 版任务')
            folder = self.root / key
            if folder.exists():
                try:
                    shutil.rmtree(folder)
                except OSError:
                    raise HTTPException(409, "素材文件被占用，请关闭预览或下载后重试") from None
            with conn(self.path) as db:
                db.execute("delete from votes34 where challenger=? or baseline=?", (key,key))
                db.execute("delete from jobs where id=?", (key,))
        return {"ok": True}

    def _save(self, key, **fields):
        # Column names are internal keyword literals, never request-provided.
        with conn(self.path) as db:
            columns = ",".join(f"{k}=?" for k in fields)
            db.execute(f"update jobs set {columns} where id=?", [*fields.values(), key])

    def _run(self, key, event):
        folder = self.root / key

        def check():
            if event.is_set():
                raise Cancelled()

        def progress(label, percent, result):
            with self.lock:
                check()
                visible = ["source"]
                if percent >= 80 and (folder / FILES["poster"]).is_file():
                    visible.append("poster")
                self._save(key, status="running", stage=label, progress=percent,
                           result=encode(result), assets=encode(visible))

        try:
            progress("准备素材", 3, {})
            job = self.get(key)
            result = Production(job, folder, check, progress).run()
            progress("保存素材", 96, result)
            copy = result["copy"]
            text = "\n\n".join([copy["title"], copy["body"], copy["cta"], "\n".join(result["points"])])
            (folder / FILES["copy"]).write_text(text, encoding="utf-8-sig")
            report = dict(id=key, created=job["created"], request=job["request"],
                          product=job["product"], result=result)
            (folder / FILES["report"]).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            with self.lock:
                check()
                assets = [k for k, name in FILES.items() if (folder / name).is_file()]
                stage = "已完成" if result["quality"]["passed"] else "已完成，待人工复核"
                self._save(key, status="done", stage=stage, progress=100, assets=encode(assets))
        except providers.ProviderError as e:
            self._save(key, status='failed', stage='视频制作未完成', error=str(e))
        except Cancelled:
            self._save(key, status="cancelled", stage="已取消")
        except Exception as e:
            logger.error("Creative task %s failed (%s)", key, type(e).__name__)
            self._save(key, status="failed", stage="制作失败",
                       error="请检查图片、中文字体、FFmpeg 和磁盘空间，确认云端状态后重试。")
        finally:
            with self.lock:
                self.events.pop(key, None)
