import hashlib
import hmac
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlencode

import httpx

from app.config import settings
from app.database import get_token, save_token
from app.platforms.base import MarketplaceClient, OrderData, OrderItem


class ShopeeClient(MarketplaceClient):
    platform_name = "shopee"

    def _require_credentials(self) -> tuple[int, str]:
        if not settings.shopee_partner_id or not settings.shopee_partner_key:
            raise ValueError(
                "Credenciais da Shopee não configuradas. Preencha SHOPEE_PARTNER_ID e SHOPEE_PARTNER_KEY no arquivo .env."
            )
        return int(settings.shopee_partner_id), settings.shopee_partner_key

    def _sign_public(self, path: str, timestamp: int) -> str:
        partner_id, partner_key = self._require_credentials()
        base_str = f"{partner_id}{path}{timestamp}"
        return hmac.new(partner_key.encode("utf-8"), base_str.encode("utf-8"), hashlib.sha256).hexdigest()

    def _sign_shop(self, path: str, timestamp: int, access_token: str, shop_id: int) -> str:
        partner_id, partner_key = self._require_credentials()
        base_str = f"{partner_id}{path}{timestamp}{access_token}{shop_id}"
        return hmac.new(partner_key.encode("utf-8"), base_str.encode("utf-8"), hashlib.sha256).hexdigest()

    def get_auth_url(self) -> str:
        partner_id, _ = self._require_credentials()
        path = "/api/v2/shop/auth_partner"
        ts = int(time.time())
        sign = self._sign_public(path, ts)
        query = urlencode(
            {
                "partner_id": partner_id,
                "timestamp": ts,
                "sign": sign,
                "redirect": settings.shopee_redirect_uri,
            }
        )
        return f"{settings.shopee_base_url}{path}?{query}"

    async def exchange_code_for_token(self, code: str, shop_id: int) -> dict[str, Any]:
        partner_id, _ = self._require_credentials()
        path = "/api/v2/auth/token/get"
        ts = int(time.time())
        sign = self._sign_public(path, ts)
        url = f"{settings.shopee_base_url}{path}"
        params = {"partner_id": partner_id, "timestamp": ts, "sign": sign}
        payload = {"code": code, "shop_id": int(shop_id), "partner_id": partner_id}

        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(url, params=params, json=payload)
            resp.raise_for_status()
            data = resp.json()

        if data.get("error"):
            raise RuntimeError(f"Erro Shopee OAuth: {data.get('error')} - {data.get('message')}")

        expires_at = int(time.time()) + int(data.get("expire_in", 14400)) - 120
        save_token(
            platform=self.platform_name,
            shop_id=str(shop_id),
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            expires_at=expires_at,
        )
        return data

    async def _refresh_access_token(self, refresh_token: str, shop_id: int) -> dict[str, Any]:
        partner_id, _ = self._require_credentials()
        path = "/api/v2/auth/access_token/get"
        ts = int(time.time())
        sign = self._sign_public(path, ts)
        url = f"{settings.shopee_base_url}{path}"
        params = {"partner_id": partner_id, "timestamp": ts, "sign": sign}
        payload = {
            "refresh_token": refresh_token,
            "shop_id": int(shop_id),
            "partner_id": partner_id,
        }

        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(url, params=params, json=payload)
            resp.raise_for_status()
            data = resp.json()

        if data.get("error"):
            raise RuntimeError(f"Erro ao renovar token Shopee: {data.get('error')} - {data.get('message')}")

        expires_at = int(time.time()) + int(data.get("expire_in", 14400)) - 120
        save_token(
            platform=self.platform_name,
            shop_id=str(shop_id),
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            expires_at=expires_at,
        )
        return data

    async def _get_valid_auth(self) -> tuple[int, str]:
        token_data = get_token(self.platform_name)
        if not token_data:
            raise RuntimeError("Loja Shopee ainda não conectada. Clique em 'Conectar Loja Shopee' no painel.")

        shop_id = int(token_data["shop_id"])
        if int(time.time()) >= int(token_data["expires_at"]):
            refreshed = await self._refresh_access_token(token_data["refresh_token"], shop_id)
            return shop_id, refreshed["access_token"]

        return shop_id, token_data["access_token"]

    async def _shop_request(
        self,
        method: str,
        path: str,
        extra_params: Optional[dict[str, Any]] = None,
        json_body: Optional[dict[str, Any]] = None,
        files: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        partner_id, _ = self._require_credentials()
        shop_id, access_token = await self._get_valid_auth()
        ts = int(time.time())
        sign = self._sign_shop(path, ts, access_token, shop_id)

        params: dict[str, Any] = {
            "partner_id": partner_id,
            "timestamp": ts,
            "access_token": access_token,
            "shop_id": shop_id,
            "sign": sign,
        }
        if extra_params:
            params.update(extra_params)

        url = f"{settings.shopee_base_url}{path}"
        async with httpx.AsyncClient(timeout=25) as client:
            resp = await client.request(method, url, params=params, json=json_body, files=files)
            resp.raise_for_status()
            data = resp.json()

        if data.get("error"):
            raise RuntimeError(f"Erro API Shopee ({path}): {data.get('error')} - {data.get('message')}")
        return data

    async def fetch_recent_orders(self, status_filter: Optional[str] = None, hours_back: int = 24) -> list[OrderData]:
        now = int(time.time())
        time_from = now - (hours_back * 3600)
        params: dict[str, Any] = {
            "time_range_field": "update_time",
            "time_from": time_from,
            "time_to": now,
            "page_size": 50,
        }
        if status_filter:
            params["order_status"] = status_filter

        list_data = await self._shop_request("GET", "/api/v2/order/get_order_list", extra_params=params)
        order_list = list_data.get("response", {}).get("order_list", [])
        if not order_list:
            return []

        order_sns = [o["order_sn"] for o in order_list if o.get("order_sn")]
        detail_data = await self._shop_request(
            "GET",
            "/api/v2/order/get_order_detail",
            extra_params={
                "order_sn_list": ",".join(order_sns[:50]),
                "response_optional_fields": "buyer_user_id,buyer_username,item_list",
            },
        )

        orders: list[OrderData] = []
        for raw in detail_data.get("response", {}).get("order_list", []):
            items = [
                OrderItem(
                    item_id=str(it.get("item_id", "")),
                    sku=str(it.get("model_sku") or it.get("item_sku") or it.get("item_id") or ""),
                    name=str(it.get("item_name", "")),
                    quantity=int(it.get("model_quantity_purchased", 1)),
                )
                for it in raw.get("item_list", [])
            ]
            orders.append(
                OrderData(
                    platform=self.platform_name,
                    order_sn=str(raw.get("order_sn", "")),
                    status=str(raw.get("order_status", "")),
                    buyer_id=str(raw.get("buyer_user_id", "")),
                    buyer_name=str(raw.get("buyer_username", "")),
                    items=items,
                )
            )
        return orders

    async def upload_chat_image(self, image_path: str) -> str:
        file_path = Path(image_path)
        if not file_path.exists():
            raise FileNotFoundError(f"Anexo não encontrado: {image_path}")

        with file_path.open("rb") as f:
            data = await self._shop_request(
                "POST",
                "/api/v2/sellerchat/upload_image",
                files={"file": (file_path.name, f, "application/octet-stream")},
            )
        image_url = data.get("response", {}).get("url")
        if not image_url:
            raise RuntimeError(f"Upload de imagem não retornou URL: {data}")
        return image_url

    async def send_order_message(
        self,
        order: OrderData,
        text: str,
        attachment_path: Optional[str] = None,
    ) -> dict[str, Any]:
        if not order.buyer_id:
            raise ValueError(f"Pedido {order.order_sn} não possui buyer_user_id para envio de mensagem.")

        results: dict[str, Any] = {}

        if text.strip():
            text_payload = {
                "to_id": int(order.buyer_id),
                "message_type": "text",
                "content": {"text": text},
            }
            results["text"] = await self._shop_request(
                "POST",
                "/api/v2/sellerchat/send_message",
                json_body=text_payload,
            )

        if attachment_path:
            image_url = await self.upload_chat_image(attachment_path)
            image_payload = {
                "to_id": int(order.buyer_id),
                "message_type": "image",
                "content": {"image_url": image_url},
            }
            results["image"] = await self._shop_request(
                "POST",
                "/api/v2/sellerchat/send_message",
                json_body=image_payload,
            )

        return results
