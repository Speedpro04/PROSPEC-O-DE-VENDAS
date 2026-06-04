"""
Cérebro analítico do vendedor.

Antes de RESPONDER, o sistema entende o que o lead disse:
- opt-out (LGPD) via regex barato e confiável (sem custo de IA);
- análise rica via LLM (JSON): próximo estágio SPIN, temperatura do lead,
  dores, objeção, sinal de compra e pedido de humano.
"""
from __future__ import annotations

import json
import re

import openai

from app.core.config import settings

# Palavras/expressões que sinalizam pedido explícito de parar (LGPD).
_OPT_OUT_PATTERNS = [
    r"\bparar?\b", r"\bpare\b", r"\bpara de\b", r"\bme tir[ae]\b",
    r"\bsair\b", r"\bn[aã]o quero\b", r"\bdescadastr", r"\bremover?\b",
    r"\bcancelar?\b", r"\bnao perturb", r"\bn[aã]o perturb", r"\bstop\b",
    r"\bsai da\b", r"\bme exclu", r"\bdeixa de\b", r"\bchega\b",
]
_OPT_OUT_RE = re.compile("|".join(_OPT_OUT_PATTERNS), re.IGNORECASE)

ESTAGIOS_VALIDOS = {
    "novo", "situacao", "problema", "implicacao",
    "necessidade", "proposta", "fechado", "perdido",
}


class IntentService:
    def __init__(self) -> None:
        self.client = openai.OpenAI(api_key=settings.AI_API_KEY, base_url=settings.AI_BASE_URL)

    def detectar_opt_out(self, texto: str) -> bool:
        """Detecta pedido de descadastro sem gastar token de IA."""
        if not texto:
            return False
        return bool(_OPT_OUT_RE.search(texto))

    def _fallback(self, estagio_atual: str) -> dict:
        """Resposta segura quando a IA falha ou retorna algo inválido."""
        return {
            "proximo_estagio": self._progressao_simples(estagio_atual),
            "temperatura": 30,
            "dores": [],
            "objecao": None,
            "sinal_de_compra": False,
            "pediu_humano": False,
            "sentimento": "neutro",
        }

    @staticmethod
    def _progressao_simples(estagio_atual: str) -> str:
        ordem = ["novo", "situacao", "problema", "implicacao", "necessidade", "proposta"]
        try:
            idx = ordem.index(estagio_atual)
            return ordem[min(idx + 1, len(ordem) - 1)]
        except ValueError:
            return "situacao"

    def analisar(self, lead: dict, historico: str, mensagem: str) -> dict:
        """
        Analisa a conversa e devolve um dicionário estruturado.
        Faz UMA chamada barata (temperature baixa) que retorna JSON.
        """
        estagio_atual = lead.get("estagio", "novo")
        produto = lead.get("produto", "solara_connect")

        system = (
            "Você é um analista de vendas SPIN Selling. Leia a conversa e classifique o momento "
            "do lead. Responda APENAS com um JSON válido, sem texto extra, no formato:\n"
            '{"proximo_estagio": "<novo|situacao|problema|implicacao|necessidade|proposta|fechado|perdido>",'
            ' "temperatura": <int 0-100>,'
            ' "dores": ["dor curta", ...],'
            ' "objecao": "<objeção principal ou null>",'
            ' "sinal_de_compra": <true|false>,'
            ' "pediu_humano": <true|false>,'
            ' "sentimento": "<positivo|neutro|negativo>"}\n\n'
            "Regras:\n"
            "- temperatura: 0 = frio/sem interesse, 100 = quer comprar agora.\n"
            "- proximo_estagio: avance no SPIN conforme o lead revela informação. "
            "Se demonstrar preço/quando começar/'quero', vá para 'proposta' ou 'fechado'. "
            "Se recusar claramente, 'perdido'.\n"
            "- pediu_humano: true se pedir falar com pessoa/atendente/dono ou estiver irritado.\n"
            "- dores: extraia dores REAIS ditas pelo lead (máx 3), em poucas palavras."
        )
        user = (
            f"Produto: {produto}\nEstágio atual: {estagio_atual}\n\n"
            f"Histórico recente:\n{historico or '(sem histórico)'}\n\n"
            f"Última mensagem do lead: \"{mensagem}\""
        )

        try:
            resp = self.client.chat.completions.create(
                model=settings.AI_MODEL,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0.2,
            )
            raw = resp.choices[0].message.content or ""
            data = self._parse_json(raw)
            return self._sanitizar(data, estagio_atual)
        except Exception as e:  # noqa: BLE001
            print(f"[intent_service] Falha na análise: {e}")
            return self._fallback(estagio_atual)

    @staticmethod
    def _parse_json(raw: str) -> dict:
        """Extrai o primeiro bloco JSON do texto (a IA às vezes envolve em ```)."""
        raw = raw.strip()
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            raise ValueError("Sem JSON na resposta")
        return json.loads(match.group(0))

    def _sanitizar(self, data: dict, estagio_atual: str) -> dict:
        estagio = str(data.get("proximo_estagio", "")).lower().strip()
        if estagio not in ESTAGIOS_VALIDOS:
            estagio = self._progressao_simples(estagio_atual)

        try:
            temp = max(0, min(100, int(data.get("temperatura", 30))))
        except (TypeError, ValueError):
            temp = 30

        dores = data.get("dores") or []
        if not isinstance(dores, list):
            dores = []
        dores = [str(d).strip()[:120] for d in dores if str(d).strip()][:3]

        objecao = data.get("objecao")
        if objecao in (None, "null", "", "None"):
            objecao = None
        else:
            objecao = str(objecao)[:200]

        return {
            "proximo_estagio": estagio,
            "temperatura": temp,
            "dores": dores,
            "objecao": objecao,
            "sinal_de_compra": bool(data.get("sinal_de_compra", False)),
            "pediu_humano": bool(data.get("pediu_humano", False)),
            "sentimento": str(data.get("sentimento", "neutro")).lower(),
        }


intent_service = IntentService()
