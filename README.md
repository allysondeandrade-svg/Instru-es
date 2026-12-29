# Automação de Mensagens Pós-Venda (Shopee + Expansível)

Sistema modular em Python (**FastAPI + SQLite**) para automatizar o envio de mensagens pós-venda com instruções específicas por produto/SKU, anexos de imagem e controle de gatilhos por status do pedido.

Estruturado inicialmente para a **Shopee Open Platform (v2)**, com arquitetura preparada para adicionar **Mercado Livre** e **TikTok Shop** no futuro.

## Recursos

- **Regras por Produto / SKU:** cadastre mensagens diferentes para cada SKU ou ID de item, além de uma regra padrão (fallback).
- **Gatilhos por Status do Pedido:** escolha quando disparar (ex.: `READY_TO_SHIP` após pagamento aprovado, `SHIPPED`, `COMPLETED`).
- **Suporte a Anexos:** envie uma imagem de instrução junto com a mensagem (via API de mídia do chat da Shopee).
- **Anti-duplicidade:** banco SQLite local registra cada pedido + gatilho para nunca enviar a mesma mensagem duas vezes.
- **Modo Simulação (`DRY_RUN`):** teste todo o fluxo com pedidos reais sem disparar mensagens de verdade.
- **Painel Web Local:** interface simples para gerenciar regras, conectar a loja via OAuth2 e acompanhar o histórico.

## Como rodar localmente

### 1. Criar ambiente virtual e instalar dependências
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configurar variáveis de ambiente
Copie o arquivo `.env.example` para `.env` e preencha suas credenciais da Shopee:
```powershell
Copy-Item .env.example .env
```

> **Segurança (GitHub):** o arquivo `.env`, o banco `data/` e a pasta `uploads/` já estão listados no `.gitignore` para nunca vazarem no repositório.

### 3. Iniciar o servidor
```powershell
uvicorn app.main:app --reload
```

Acesse o painel em: [http://127.0.0.1:8000](http://127.0.0.1:8000)

---

## Como obter as credenciais na Shopee Open Platform

1. Acesse [open.shopee.com](https://open.shopee.com/) e faça login na sua conta de desenvolvedor.
2. Crie um aplicativo do tipo **Seller In-House System** (se for usar apenas nas suas próprias lojas).
3. No painel do App, copie o **Partner ID** (`SHOPEE_PARTNER_ID`) e o **Partner Key** (`SHOPEE_PARTNER_KEY`).
   - Para testes, use as chaves de **Sandbox** (`SHOPEE_ENV=sandbox`).
   - Para produção, após aprovação do App, use as chaves **Live** (`SHOPEE_ENV=production`).
4. Configure a **Redirect URL** no painel da Shopee como:
   `http://127.0.0.1:8000/api/shopee/callback`
5. Inicie o sistema, abra o painel web e clique em **Conectar Loja Shopee** para autorizar sua loja e salvar os tokens automaticamente.

## Estrutura do Projeto

```text
├── app/
│   ├── main.py                  # Servidor FastAPI, rotas da API e agendador
│   ├── config.py                # Leitura do .env
│   ├── database.py              # Banco SQLite (regras, tokens OAuth, histórico)
│   ├── platforms/
│   │   ├── base.py              # Interface padrão para marketplaces
│   │   └── shopee.py            # Integração Shopee Open Platform v2 (HMAC-SHA256)
│   ├── services/
│   │   └── automation.py        # Motor de verificação de pedidos e disparo
│   └── static/                  # Painel Web (HTML, CSS, JS)
├── .env.example                 # Modelo de configuração
├── .gitignore                   # Proteção de segredos e arquivos locais
├── requirements.txt             # Dependências Python
└── README.md
```
