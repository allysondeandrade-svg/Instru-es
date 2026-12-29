from typing import Any

from app.config import settings
from app.database import has_sent_message, list_rules, log_message
from app.platforms.base import OrderData
from app.platforms.shopee import ShopeeClient


def render_template(template: str, order: OrderData, sku: str, item_name: str) -> str:
    return (
        template.replace("{comprador}", order.buyer_name or "cliente")
        .replace("{pedido}", order.order_sn)
        .replace("{sku}", sku)
        .replace("{produto}", item_name)
    )


def find_matching_rule(rules: list[dict[str, Any]], order: OrderData) -> tuple[dict[str, Any] | None, str, str]:
    active_rules = [
        r for r in rules if r["enabled"] and r["trigger_status"].upper() == order.status.upper()
    ]
    if not active_rules:
        return None, "", ""

    # 1. Tenta casar por SKU ou item_id específico primeiro
    for item in order.items:
        for rule in active_rules:
            target = rule["match_sku"].strip().lower()
            if target != "*" and target in {item.sku.lower(), item.item_id.lower()}:
                return rule, item.sku, item.name

    # 2. Caso contrário, usa regra padrão "*"
    for rule in active_rules:
        if rule["match_sku"].strip() == "*":
            first_item = order.items[0] if order.items else None
            return rule, (first_item.sku if first_item else ""), (first_item.name if first_item else "")

    return None, "", ""


async def run_shopee_cycle(hours_back: int = 24) -> dict[str, Any]:
    client = ShopeeClient()
    rules = list_rules(platform="shopee")
    enabled_rules = [r for r in rules if r["enabled"]]

    if not enabled_rules:
        return {"checked_orders": 0, "processed": 0, "message": "Nenhuma regra ativa para a Shopee."}

    orders = await client.fetch_recent_orders(hours_back=hours_back)
    processed = 0
    skipped = 0
    errors = 0

    for order in orders:
        rule, sku, item_name = find_matching_rule(enabled_rules, order)
        if not rule:
            skipped += 1
            continue

        if has_sent_message("shopee", order.order_sn, order.status, rule["id"]):
            skipped += 1
            continue

        rendered = render_template(rule["message_template"], order, sku, item_name)
        attachment = rule.get("attachment_path")

        if settings.dry_run:
            log_message(
                platform="shopee",
                order_sn=order.order_sn,
                buyer_id=order.buyer_id,
                buyer_name=order.buyer_name,
                sku=sku,
                trigger_status=order.status,
                rule_id=rule["id"],
                status="simulated",
                message_sent=rendered,
                attachment_path=attachment,
                detail="DRY_RUN ativo: envio simulado com sucesso.",
                dry_run=True,
            )
            processed += 1
            continue

        try:
            await client.send_order_message(order, rendered, attachment)
            log_message(
                platform="shopee",
                order_sn=order.order_sn,
                buyer_id=order.buyer_id,
                buyer_name=order.buyer_name,
                sku=sku,
                trigger_status=order.status,
                rule_id=rule["id"],
                status="sent",
                message_sent=rendered,
                attachment_path=attachment,
                detail="Mensagem enviada via API da Shopee.",
                dry_run=False,
            )
            processed += 1
        except Exception as exc:
            log_message(
                platform="shopee",
                order_sn=order.order_sn,
                buyer_id=order.buyer_id,
                buyer_name=order.buyer_name,
                sku=sku,
                trigger_status=order.status,
                rule_id=rule["id"],
                status="error",
                message_sent=rendered,
                attachment_path=attachment,
                detail=str(exc),
                dry_run=False,
            )
            errors += 1

    return {
        "checked_orders": len(orders),
        "processed": processed,
        "skipped": skipped,
        "errors": errors,
        "dry_run": settings.dry_run,
    }
