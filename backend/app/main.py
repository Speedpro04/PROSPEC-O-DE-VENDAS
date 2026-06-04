from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.routers import (
    assistente,
    campanhas,
    leads,
    notificacoes,
    outscraper,
    scheduler,
    webhook,
)

app = FastAPI(title="SQR Vendas API", version="2.0.0")

# CORS: em produção, restrinja para o domínio do painel via env (uso interno).
_origins = ["*"] if settings.ENVIRONMENT != "production" else [
    "*",  # ajuste para o domínio do painel quando publicar
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(leads.router, prefix="/leads", tags=["Leads"])
app.include_router(webhook.router, prefix="/webhook", tags=["Webhook"])
app.include_router(campanhas.router, prefix="/campanhas", tags=["Campanhas"])
app.include_router(outscraper.router, prefix="/outscraper", tags=["Outscraper"])
app.include_router(scheduler.router, prefix="/scheduler", tags=["Scheduler"])
app.include_router(assistente.router, prefix="/assistente", tags=["Assistente IA"])
app.include_router(notificacoes.router, prefix="/notificacoes", tags=["Notificações"])


@app.get("/health")
def health():
    """Saúde geral do sistema para o indicador Online/Offline do painel."""
    from app.services.evolution_service import evolution_service
    from app.services.rag_service import rag_service

    whatsapp = evolution_service.checar_conexao()
    return {
        "status": "ok",
        "service": "SQR Vendas",
        "version": "2.0.0",
        "whatsapp_conectado": whatsapp.get("ok", False),
        "whatsapp_estado": whatsapp.get("estado") or whatsapp.get("erro"),
        "rag_chunks": len(rag_service.chunks),
    }
