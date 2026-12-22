"""Creative jobs share the workspace's existing host, CSRF and role middleware."""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, StrictBool

from . import catalog, prompts, providers, fastwan35
from .jobs import FILES, Jobs

MAX_UPLOAD = 8 * 1024 * 1024


class Star(BaseModel):
    model_config = ConfigDict(extra="forbid")
    favorite: StrictBool


def install(api, data: Path, base: Path):
    jobs = Jobs(data)
    previous = api.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app):
        async with previous(app) as state:
            try:
                yield state
            finally:
                jobs.close()

    api.router.lifespan_context = lifespan
    router = APIRouter(prefix="/api/creative")

    @router.get("/config")
    def config():
        return dict(**providers.capabilities(), deepseek=bool(providers.ds_pair()), fastwan=fastwan35.ready(), version=prompts.VERSION,
                    platforms=list(prompts.CHANNELS), styles=list(prompts.STYLES))

    @router.get("/products")
    def products(source: str = Query("demo", min_length=1, max_length=80), days: int = 14,
                 q: str = Query("", max_length=100)):
        try:
            return catalog.products(source, days, q)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @router.post("/jobs", status_code=202)
    def create(sku: str = Form(min_length=1, max_length=100), name: str = Form(min_length=1, max_length=48),
               source: str = Form("demo", min_length=1, max_length=80), days: int = Form(14),
               platform: str = Form("抖音"), style: str = Form("自然生活"),
               facts: str = Form("", max_length=300), direction: str = Form("", max_length=200),
               mode: Literal["local", "deepseek", "director", "offline35", "ds35", "hybrid", "cloud"] = Form("local"), video: bool = Form(True),
               quality: Literal["preview","smooth"] = Form("preview"),
               file: UploadFile | None = None):
        if platform not in prompts.CHANNELS or style not in prompts.STYLES or not name.strip():
            raise HTTPException(400, "请填写商品名并选择投放平台和风格")
        sample = file is None and source == "demo" and sku == catalog.SAMPLE_SKU
        if not sample and file is None:
            raise HTTPException(400, "请上传对应商品图")
        image = (base / "creative-sample.jpg").read_bytes() if sample else file.file.read(MAX_UPLOAD + 1)
        if len(image) > MAX_UPLOAD:
            raise HTTPException(413, "商品图不可超过 8 MB")
        req = dict(source=source, days=days, sku=sku, name=name.strip(), platform=platform,
                   style=style, facts=facts.strip(), direction=direction.strip(), mode=mode,
                   video=video, sample=sample, quality=quality)
        try:
            product = catalog.snapshot(req)
            return jobs.submit(req, product, image)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None

    @router.get("/jobs")
    def listing(q: str = Query("", max_length=80), favorite: bool = False, offset: int = Query(0, ge=0)):
        return jobs.search(q, favorite, offset)

    @router.get("/jobs/{key}")
    def details(key: str):
        return jobs.get(key)

    @router.post("/jobs/{key}/cancel")
    def cancel(key: str):
        return jobs.cancel(key)

    @router.post("/jobs/{key}/retry", status_code=202)
    def retry(key: str):
        return jobs.retry(key)

    @router.post("/jobs/{key}/favorite")
    def favorite(key: str, star: Star):
        return jobs.favorite(key, star.favorite)

    @router.post("/jobs/{key}/delete")
    def remove(key: str):
        return jobs.delete(key)

    @router.get("/jobs/{key}/assets/{kind}")
    def asset(key: str, kind: str, download: bool = False):
        job = jobs.get(key)
        if kind not in FILES or kind not in job["assets"]:
            raise HTTPException(404, "素材不存在")
        path = jobs.root / key / FILES[kind]
        if not path.is_file():
            raise HTTPException(404, "素材文件已移除")
        return FileResponse(path, filename=f"OfficePilot-{key[:8]}-{path.name}",
                            content_disposition_type="attachment" if download else "inline",
                            headers={"X-Content-Type-Options": "nosniff"})

    from . import lab34
    lab34.install(router, jobs)
    api.include_router(router)
