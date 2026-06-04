from datetime import datetime, timedelta, timezone

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.supabase_client import supabase
from app.tasks.spin_task import processar_resposta_ai

try:
    from zoneinfo import ZoneInfo
    _TZ = ZoneInfo("America/Sao_Paulo")
except Exception:  # noqa: BLE001 - fallback se tzdata indisponível
    _TZ = timezone(timedelta(hours=-3))  # horário de Brasília (UTC-3)


def dentro_horario_comercial() -> bool:
    """Evita disparar mensagens de madrugada (respeita HORARIO_INICIO/FIM)."""
    hora = datetime.now(_TZ).hour
    return settings.HORARIO_INICIO <= hora < settings.HORARIO_FIM


@celery_app.task(name="app.tasks.scheduler_task.verificar_leads_pendentes")
def verificar_leads_pendentes():
    """
    Follow-up dos leads que esfriaram: NÓS enviamos, mas o lead não respondeu
    dentro do intervalo. Respeita opt-out, horário comercial e tentativas máximas.
    """
    if not dentro_horario_comercial():
        return "Fora do horário comercial — follow-up adiado."

    limite = (datetime.now(timezone.utc) - timedelta(hours=settings.INTERVALO_HORAS)).isoformat()

    response = (
        supabase.table("leads")
        .select("*")
        .eq("ativo", True)
        .eq("opt_out", False)
        .not_.in_("estagio", ["novo", "fechado", "perdido"])
        .lt("tentativas", settings.MAX_TENTATIVAS)
        .lt("ultima_msg_nossa", limite)
        .execute()
    )

    enviados = 0
    for lead in response.data:
        # Só faz follow-up se o lead NÃO respondeu depois do nosso último envio.
        ultima_lead = lead.get("ultima_msg_lead")
        ultima_nossa = lead.get("ultima_msg_nossa")
        if ultima_lead and ultima_nossa and ultima_lead > ultima_nossa:
            continue  # ele já respondeu; não é um lead frio.

        supabase.table("leads").update(
            {"tentativas": (lead.get("tentativas") or 0) + 1}
        ).eq("id", lead["id"]).execute()
        processar_resposta_ai.delay(lead["id"], "Follow-up automático")
        enviados += 1

    return f"Processados {enviados} follow-ups."


@celery_app.task(name="app.tasks.scheduler_task.disparar_leads_novos")
def disparar_leads_novos():
    """Pega leads 'novo' e inicia a conversa (com horário e opt-out respeitados)."""
    if not dentro_horario_comercial():
        return "Fora do horário comercial — disparo adiado."

    response = (
        supabase.table("leads")
        .select("*")
        .eq("estagio", "novo")
        .eq("ativo", True)
        .eq("opt_out", False)
        .limit(50)
        .execute()
    )

    for lead in response.data:
        processar_resposta_ai.delay(lead["id"], "Início de conversa")

    return f"Iniciadas {len(response.data)} novas conversas."
