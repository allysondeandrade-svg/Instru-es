import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import UPLOADS_DIR, settings
from app.database import (
    create_rule,
    delete_rule,
    get_token,
    init_db,
    list_logs,
    list_rules,
    toggle_rule,
)
from app.platforms.shopee import ShopeeClient
from app.services.automation import run_shopee_cycle

logger = logging.getLogger("automacao")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

STATIC_DIR = Path(__file__).resolve().parent / "static"


async def background_poller() -> None:
    while True:
        await asyncio.sleep(settings.poll_interval_seconds)
        try:
            if get_token("shopee"):
                result = await run_shopee_cycle()
                logger.info("Ciclo automático Shopee: %s", result)
        except Exception as exc:
            logger.warning("Erro no ciclo automático Shopee: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    task = None
    if settings.poll_interval_seconds > 0:
        task = asyncio.create_task(background_poller())
    try:
        yield
    finally:
        if task:
            task.cancel()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", response_class=FileResponse)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
def get_status():
    token = get_token("shopee")
    return {
        "app_name": settings.app_name,
        "dry_run": settings.dry_run,
        "poll_interval_seconds": settings.poll_interval_seconds,
        "shopee": {
            "env": settings.shopee_env,
            "credentials_configured": bool(settings.shopee_partner_id and settings.shopee_partner_key),
            "connected": bool(token),
            "shop_id": token["shop_id"] if token else None,
            "updated_at": token["updated_at"] if token else None,
        },
    }


@app.get("/api/shopee/auth-url")
def shopee_auth_url():
    try:
        url = ShopeeClient().get_auth_url()
        return {"url": url}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/shopee/callback")
async def shopee_callback(
    code: str = Query(...),
    shop_id: int = Query(...),
):
    try:
        await ShopeeClient().exchange_code_for_token(code=code, shop_id=shop_id)
        return RedirectResponse(url="/?connected=shopee")
    except Exception as exc:
        return HTMLResponse(
            content=f"<h2>Erro ao conectar Shopee</h2><p>{exc}</p><a href='/'>Voltar ao painel</a>",
            status_code=400,
        )


@app.post("/api/shopee/run")
async def trigger_shopee_run(hours_back: int = Query(default=24, ge=1, le=168)):
    try:
        return await run_shopee_cycle(hours_back=hours_back)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/rules")
def api_list_rules(platform: Optional[str] = None):
    return {"rules": list_rules(platform=platform)}


@app.post("/api/rules")
async def api_create_rule(
    name: str = Form(...),
    match_sku: str = Form("*"),
    trigger_status: str = Form("READY_TO_SHIP"),
    message_template: str = Form(...),
    platform: str = Form("shopee"),
    attachment: Optional[UploadFile] = File(default=None),
):
    attachment_path: Optional[str] = None
    if attachment and attachment.filename:
        suffix = Path(attachment.filename).suffix.lower()
        safe_name = f"{uuid.uuid4().hex}{suffix}"
        dest = UPLOADS_DIR / safe_name
        content = await attachment.read()
        dest.write_bytes(content)
        attachment_path = str(dest)

    rule = create_rule(
        platform=platform,
        name=name,
        match_sku=match_sku,
        trigger_status=trigger_status,
        message_template=message_template,
        attachment_path=attachment_path,
        enabled=True,
    )
    return {"rule": rule}


@app.patch("/api/rules/{rule_id}")
def api_toggle_rule(rule_id: int, enabled: bool = Query(...)):
    updated = toggle_rule(rule_id, enabled)
    if not updated:
        raise HTTPException(status_code=404, detail="Regra não encontrada.")
    return {"rule": updated}


@app.delete("/api/rules/{rule_id}")
def api_delete_rule(rule_id: int):
    if not delete_rule(rule_id):
        raise HTTPException(status_code=404, detail="Regra não encontrada.")
    return {"deleted": True}


@app.get("/api/logs")
def api_list_logs(limit: int = Query(default=100, ge=1, le=500)):
    return {"logs": list_logs(limit=limit)}
