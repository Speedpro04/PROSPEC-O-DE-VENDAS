from fastapi import APIRouter, HTTPException

from app.core.supabase_client import supabase

router = APIRouter()


@router.get("/")
async def listar(apenas_nao_lidas: bool = False, limit: int = 50):
    """Lista handoffs/alertas para o operador acompanhar no painel."""
    query = supabase.table("notificacoes").select("*")
    if apenas_nao_lidas:
        query = query.eq("lida", False)
    response = query.order("created_at", desc=True).limit(limit).execute()
    return response.data


@router.get("/contador")
async def contador():
    """Quantos alertas não lidos — para o badge do sino no painel."""
    response = supabase.table("notificacoes").select("id", count="exact").eq("lida", False).execute()
    return {"nao_lidas": response.count or 0}


@router.patch("/{notificacao_id}/lida")
async def marcar_lida(notificacao_id: str):
    response = (
        supabase.table("notificacoes")
        .update({"lida": True})
        .eq("id", notificacao_id)
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=404, detail="Notificação não encontrada")
    return response.data[0]


@router.post("/marcar-todas-lidas")
async def marcar_todas_lidas():
    supabase.table("notificacoes").update({"lida": True}).eq("lida", False).execute()
    return {"status": "ok"}
