"""
Gerador de mensagens do vendedor.

Diferente da versão anterior, agora a IA recebe MUNIÇÃO:
- contexto do RAG (argumentos/objeções/scripts testados da base de conhecimento);
- a análise da conversa (estágio, temperatura, objeção, dores, sinal de compra).
Assim ela para de "vender no escuro" e conduz o lead até o fechamento.
"""
import openai

from app.core.config import settings

# Direcionamento estratégico por estágio do SPIN (foco da mensagem).
_FOCO_ESTAGIO = {
    "situacao": "Entenda o cenário atual do lead com 1 pergunta aberta. Ainda NÃO ofereça o produto.",
    "problema": "Faça o lead reconhecer um problema concreto. Espelhe o que ele disse e aprofunde a dor.",
    "implicacao": "Amplie o custo de NÃO resolver: dinheiro/tempo/oportunidade perdidos. Gere urgência sutil.",
    "necessidade": "Faça o lead verbalizar o ganho de resolver. Conecte a dor dele ao valor da solução.",
    "proposta": "Apresente a solução de forma objetiva, com 1 benefício central e proponha um próximo passo concreto (teste/demonstração).",
    "fechado": "O lead quer avançar. Confirme o combinado e oriente o próximo passo prático (link, horário, dados).",
    "perdido": "Encerre com elegância, deixe a porta aberta para o futuro. Sem pressão.",
}


class AIService:
    def __init__(self):
        self.client = openai.OpenAI(
            api_key=settings.AI_API_KEY,
            base_url=settings.AI_BASE_URL,
        )

    async def gerar_mensagem_spin(
        self,
        lead_nome: str,
        produto: str,
        contexto_conversa: str,
        estagio_atual: str,
        analise: dict | None = None,
        rag_contexto: str = "",
        cidade: str | None = None,
        segmento: str | None = None,
    ) -> str:
        analise = analise or {}
        foco = _FOCO_ESTAGIO.get(estagio_atual, "Conduza o lead para o próximo nível de interesse.")

        objecao = analise.get("objecao")
        temperatura = analise.get("temperatura", 30)
        dores = analise.get("dores") or []
        sinal_compra = analise.get("sinal_de_compra", False)

        # Tática dinâmica conforme o termômetro do lead.
        if temperatura >= 70 or sinal_compra:
            tatica = "Lead QUENTE: seja direto, reduza fricção e proponha o fechamento/próximo passo agora."
        elif temperatura >= 40:
            tatica = "Lead morno: reforce valor com prova concreta e avance um passo no funil."
        else:
            tatica = "Lead frio: gere curiosidade e conexão, faça UMA pergunta leve. Não pressione."

        bloco_objecao = (
            f"\nO lead levantou esta objeção — TRATE-A com autoridade antes de avançar: \"{objecao}\""
            if objecao else ""
        )
        bloco_dores = f"\nDores já reveladas pelo lead: {', '.join(dores)}." if dores else ""
        perfil = ", ".join(p for p in [segmento, cidade] if p)
        bloco_perfil = f"\nPerfil do lead: {perfil}. Use isso para personalizar." if perfil else ""

        bloco_rag = (
            f"\n\n# BASE DE CONHECIMENTO (use estes argumentos testados, adapte ao tom):\n{rag_contexto}"
            if rag_contexto else ""
        )

        max_chars = settings.MENSAGEM_MAX_CHARS
        system_prompt = f"""Você é um Consultor de Vendas Sênior da SQR Vendas, operando 24/7 no WhatsApp.
Especialista em SPIN Selling, persuasão ética e em sanar dúvidas com autoridade.
Tom: brasileiro moderno, profissional, próximo e confiante. Sem soar robótico.

Produto: {produto}
Lead: {lead_nome}
Estágio do funil: {estagio_atual}
Termômetro do lead: {temperatura}/100

FOCO DESTA MENSAGEM: {foco}
TÁTICA: {tatica}{bloco_objecao}{bloco_dores}{bloco_perfil}

REGRAS CRÍTICAS:
1. Máximo {max_chars} caracteres. Texto longo é ignorado no WhatsApp.
2. NÃO repita saudações ("Olá", "Espero que esteja bem") se a conversa já começou. Vá ao ponto.
3. Mostre que ouviu: referencie algo que o lead disse.
4. Termine SEMPRE com UMA pergunta (provocativa, de avanço ou de fechamento).
5. Nunca invente funcionalidade que não esteja na base de conhecimento.
6. Seja humano: 1 ideia por mensagem, frases curtas, no máximo 1 emoji.{bloco_rag}"""

        ultima_msg = (contexto_conversa or "Início").strip()[-400:]
        try:
            response = self.client.chat.completions.create(
                model=settings.AI_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": (
                            f"Conversa até aqui:\n{ultima_msg}\n\n"
                            f"Gere a próxima mensagem para o estágio '{estagio_atual}'."
                        ),
                    },
                ],
                temperature=0.7,
            )
            texto = (response.choices[0].message.content or "").strip()
            # Cinto de segurança: corta no limite sem quebrar no meio da palavra.
            if len(texto) > max_chars:
                texto = texto[:max_chars].rsplit(" ", 1)[0].rstrip(",.;") + "…"
            return texto or self._fallback()
        except Exception as e:  # noqa: BLE001
            print(f"Erro na IA: {str(e)}")
            return self._fallback()

    @staticmethod
    def _fallback() -> str:
        return (
            "Entendo perfeitamente. Para te dar a melhor resposta: "
            "qual é hoje o seu maior desafio nisso?"
        )


ai_service = AIService()
