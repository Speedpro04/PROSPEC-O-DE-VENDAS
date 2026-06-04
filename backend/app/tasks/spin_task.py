import asyncio
from datetime import datetime, timezone

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.supabase_client import supabase
from app.services.ai_service import ai_service
from app.services.evolution_service import evolution_service
from app.services.intent_service import intent_service
from app.services.rag_service import rag_service

# Mensagens sintéticas disparadas pelos schedulers (não vêm do lead).
_GATILHOS_SISTEMA = {"Início de conversa", "Início", "Follow-up automático"}


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def _registrar_notificacao(lead_id, tipo, titulo, detalhe=""):
    try:
        supabase.table("notificacoes").insert({
            "lead_id": lead_id,
            "tipo": tipo,
            "titulo": titulo,
            "detalhe": detalhe,
        }).execute()
    except Exception as e:  # noqa: BLE001
        print(f"[notificacao] falha ao registrar: {e}")


@celery_app.task(name="app.tasks.spin_task.processar_resposta_ai")
def processar_resposta_ai(lead_id, mensagem_cliente):
    # 1. Carrega lead + histórico recente
    lead_res = supabase.table("leads").select("*").eq("id", lead_id).execute()
    if not lead_res.data:
        return "Lead não encontrado"
    lead = lead_res.data[0]

    # Respeita opt-out e leads encerrados — nunca insiste.
    if lead.get("opt_out"):
        return f"Lead {lead.get('nome')} optou por sair. Ignorado."
    if lead.get("estagio") in ("fechado", "perdido"):
        return f"Lead {lead.get('nome')} já está em '{lead.get('estagio')}'. Ignorado."

    msg_res = (
        supabase.table("mensagens")
        .select("*")
        .eq("lead_id", lead_id)
        .order("created_at", desc=True)
        .limit(8)
        .execute()
    )
    historico = "\n".join(
        f"{'Lead' if m['direcao'] == 'entrada' else 'Consultor'}: {m['conteudo']}"
        for m in reversed(msg_res.data)
    )

    estagio_atual = lead.get("estagio", "novo")
    eh_gatilho_sistema = mensagem_cliente in _GATILHOS_SISTEMA

    # 2. Analisa a conversa (só quando há mensagem real do lead)
    if eh_gatilho_sistema:
        analise = {
            "proximo_estagio": "situacao" if estagio_atual in ("novo", "") else estagio_atual,
            "temperatura": lead.get("temperatura", 20),
            "dores": [], "objecao": None, "sinal_de_compra": False,
            "pediu_humano": False, "sentimento": "neutro",
        }
    else:
        analise = intent_service.analisar(lead, historico, mensagem_cliente)

    proximo_estagio = analise["proximo_estagio"]
    # Primeiro contato sempre começa pela Situação (corrige o pulo novo->problema).
    if estagio_atual in ("novo", "") and eh_gatilho_sistema:
        proximo_estagio = "situacao"

    # 3. Handoff: lead quente, irritado ou pedindo humano -> avisa o operador
    precisa_humano = (
        analise.get("pediu_humano")
        or analise.get("temperatura", 0) >= settings.TEMPERATURA_HANDOFF
        or analise.get("sinal_de_compra")
        or analise.get("sentimento") == "negativo"
    )
    if precisa_humano:
        motivo = (
            "pediu atendente" if analise.get("pediu_humano")
            else "sinal de compra" if analise.get("sinal_de_compra")
            else "insatisfeito" if analise.get("sentimento") == "negativo"
            else f"lead quente ({analise.get('temperatura')}/100)"
        )
        alerta = (
            f"🔥 HANDOFF — {lead.get('nome')} ({lead.get('produto')})\n"
            f"Motivo: {motivo}\nÚltima msg: \"{mensagem_cliente[:120]}\""
        )
        evolution_service.notificar_admin(alerta)
        _registrar_notificacao(lead_id, "handoff", f"Handoff: {motivo}", alerta)

    # 4. Busca munição no RAG e gera a mensagem
    consulta_rag = mensagem_cliente if not eh_gatilho_sistema else f"abordagem {proximo_estagio}"
    rag_contexto = rag_service.buscar_contexto(consulta_rag, lead.get("produto"))

    mensagem_ia = asyncio.run(ai_service.gerar_mensagem_spin(
        lead_nome=lead["nome"],
        produto=lead["produto"],
        contexto_conversa=historico,
        estagio_atual=proximo_estagio,
        analise=analise,
        rag_contexto=rag_contexto,
        cidade=lead.get("cidade"),
        segmento=lead.get("segmento"),
    ))

    # 5. Envia via WhatsApp (com anti-ban)
    sucesso = evolution_service.send_whatsapp(lead["telefone"], mensagem_ia)
    if not sucesso:
        _registrar_notificacao(lead_id, "erro", "Falha no envio WhatsApp", mensagem_ia[:200])
        return f"Falha ao enviar para {lead['nome']}"

    # 6. Persiste mensagem + atualiza inteligência do lead
    supabase.table("mensagens").insert({
        "lead_id": lead_id,
        "direcao": "saida",
        "conteudo": mensagem_ia,
        "estagio_spin": proximo_estagio,
        "temperatura": analise.get("temperatura"),
        "tipo": "texto",
    }).execute()

    # Acumula dores sem duplicar.
    dores_atuais = set(lead.get("dores_identificadas") or [])
    dores_atuais.update(analise.get("dores") or [])

    update = {
        "estagio": proximo_estagio,
        "temperatura": analise.get("temperatura"),
        "ultima_msg_nossa": _agora(),
        "dores_identificadas": list(dores_atuais),
        "precisa_humano": bool(precisa_humano),
    }
    if analise.get("objecao"):
        update["objecao_atual"] = analise["objecao"]
    supabase.table("leads").update(update).eq("id", lead_id).execute()

    return f"Mensagem enviada para {lead['nome']} (estágio {proximo_estagio}, temp {analise.get('temperatura')})"
