from datetime import datetime, timezone

from fastapi import APIRouter, Header, HTTPException, Request

from app.core.config import settings
from app.core.supabase_client import supabase
from app.services.evolution_service import evolution_service
from app.services.intent_service import intent_service
from app.tasks.spin_task import processar_resposta_ai

router = APIRouter()


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/status")
async def whatsapp_status():
    """Indicador Online/Offline da instância do WhatsApp para o painel."""
    return evolution_service.checar_conexao()


@router.post("/evolution")
async def evolution_webhook(request: Request, x_webhook_token: str | None = Header(default=None)):
    # 1. Autenticação: se um token estiver configurado, exige-o no header.
    if settings.WEBHOOK_TOKEN and x_webhook_token != settings.WEBHOOK_TOKEN:
        raise HTTPException(status_code=401, detail="Token de webhook inválido")

    payload = await request.json()
    # Tolerante a variações: "messages.upsert", "MESSAGES_UPSERT", etc.
    evento = str(payload.get("event", "")).lower().replace("_", ".")
    if evento != "messages.upsert":
        return {"status": "received", "event": evento}

    data = payload.get("data", {})
    message = data.get("message", {}) or {}
    key = data.get("key", {}) or {}

    # Ignora mensagens enviadas por nós mesmos.
    if key.get("fromMe"):
        return {"status": "ignored"}

    remote_jid = key.get("remoteJid")  # Ex: 5511999999999@s.whatsapp.net
    if not remote_jid or "@" not in remote_jid:
        return {"status": "ignored_invalid_sender"}
    # Ignora grupos.
    if "@g.us" in remote_jid:
        return {"status": "ignored_group"}
    phone = remote_jid.split("@")[0]

    # 2. Idempotência: mesma mensagem do WhatsApp nunca é processada 2x.
    wamid = key.get("id")
    if wamid:
        ja_existe = (
            supabase.table("mensagens")
            .select("id")
            .eq("whatsapp_msg_id", wamid)
            .limit(1)
            .execute()
        )
        if ja_existe.data:
            return {"status": "duplicate_ignored"}

    # 3. Extrai conteúdo (texto) e detecta áudio.
    tipo = "texto"
    text = ""
    if "conversation" in message:
        text = message["conversation"]
    elif "extendedTextMessage" in message:
        text = message["extendedTextMessage"].get("text", "")
    elif "audioMessage" in message:
        tipo = "audio"
    elif "imageMessage" in message:
        tipo = "imagem"
        text = message["imageMessage"].get("caption", "")

    if tipo == "texto" and not text:
        return {"status": "no_text"}

    # 4. Localiza o lead pelo telefone.
    response = (
        supabase.table("leads")
        .select("*")
        .ilike("telefone", f"%{phone}%")
        .eq("ativo", True)
        .execute()
    )
    if not response.data:
        return {"status": "lead_not_found"}
    lead = response.data[0]

    # Marca que o LEAD respondeu (corrige a semântica do follow-up).
    supabase.table("leads").update({
        "ultima_msg_lead": _agora(),
        "ultima_resposta": _agora(),
    }).eq("id", lead["id"]).execute()

    # 5. Salva a mensagem recebida (com id p/ idempotência).
    supabase.table("mensagens").insert({
        "lead_id": lead["id"],
        "direcao": "entrada",
        "conteudo": text or f"[{tipo}]",
        "canal": "whatsapp",
        "whatsapp_msg_id": wamid,
        "tipo": tipo,
    }).execute()

    # 6. Áudio/imagem sem texto: a IA não "ouve", então escala para humano.
    if tipo == "audio":
        evolution_service.send_whatsapp(
            lead["telefone"],
            "Recebi seu áudio! 🎧 Pode me mandar por texto também? "
            "Assim te respondo na hora com tudo certinho.",
        )
        evolution_service.notificar_admin(
            f"🎧 Áudio de {lead['nome']} ({lead['produto']}) aguardando resposta humana."
        )
        supabase.table("leads").update({"precisa_humano": True}).eq("id", lead["id"]).execute()
        return {"status": "audio_escalated", "lead_id": lead["id"]}

    # 7. Opt-out (LGPD): respeita o pedido na hora, sem IA.
    if intent_service.detectar_opt_out(text):
        supabase.table("leads").update({
            "opt_out": True,
            "ativo": False,
            "estagio": "perdido",
        }).eq("id", lead["id"]).execute()
        evolution_service.send_whatsapp(
            lead["telefone"],
            "Sem problemas! 🙏 Não enviaremos mais mensagens. "
            "Se precisar no futuro, é só chamar. Sucesso!",
        )
        return {"status": "opt_out", "lead_id": lead["id"]}

    # 8. Dispara o cérebro de vendas (SPIN + RAG) em background.
    processar_resposta_ai.delay(lead["id"], text)
    return {"status": "processing", "lead_id": lead["id"]}
