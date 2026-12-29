from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class OrderItem:
    item_id: str
    sku: str
    name: str
    quantity: int = 1


@dataclass
class OrderData:
    platform: str
    order_sn: str
    status: str
    buyer_id: str
    buyer_name: str
    items: list[OrderItem] = field(default_factory=list)


class MarketplaceClient(ABC):
    platform_name: str

    @abstractmethod
    def get_auth_url(self) -> str:
        """Retorna a URL OAuth para autorizar a loja."""

    @abstractmethod
    async def fetch_recent_orders(self, status_filter: Optional[str] = None, hours_back: int = 24) -> list[OrderData]:
        """Busca pedidos recentes na plataforma."""

    @abstractmethod
    async def send_order_message(
        self,
        order: OrderData,
        text: str,
        attachment_path: Optional[str] = None,
    ) -> dict:
        """Envia mensagem (e anexo opcional) para o comprador do pedido."""
