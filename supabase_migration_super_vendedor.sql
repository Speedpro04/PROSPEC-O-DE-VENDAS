-- =============================================
-- SQR VENDAS — Migração "Super Vendedor"
-- Idempotente: pode rodar mais de uma vez sem erro.
-- =============================================

-- ---- LEADS: inteligência de vendas ----
ALTER TABLE public.leads
  ADD COLUMN IF NOT EXISTS temperatura      INT DEFAULT 0,        -- score 0-100 (frieza -> calor)
  ADD COLUMN IF NOT EXISTS opt_out          BOOLEAN DEFAULT false, -- pediu para parar (LGPD)
  ADD COLUMN IF NOT EXISTS precisa_humano   BOOLEAN DEFAULT false, -- handoff sinalizado
  ADD COLUMN IF NOT EXISTS objecao_atual    TEXT,                 -- última objeção detectada
  ADD COLUMN IF NOT EXISTS resumo_ia        TEXT,                 -- resumo corrente da negociação
  ADD COLUMN IF NOT EXISTS ultima_msg_lead  TIMESTAMPTZ,          -- quando O LEAD respondeu
  ADD COLUMN IF NOT EXISTS ultima_msg_nossa TIMESTAMPTZ;          -- quando NÓS enviamos

-- ---- MENSAGENS: idempotência + tipo de mídia ----
ALTER TABLE public.mensagens
  ADD COLUMN IF NOT EXISTS whatsapp_msg_id TEXT,                  -- id da Evolution (anti-duplicidade)
  ADD COLUMN IF NOT EXISTS temperatura     INT,                  -- snapshot do score no momento
  ADD COLUMN IF NOT EXISTS tipo            TEXT DEFAULT 'texto'; -- texto | audio | imagem | sistema

-- Garante que a mesma mensagem do WhatsApp nunca seja processada 2x
CREATE UNIQUE INDEX IF NOT EXISTS idx_mensagens_wamid
  ON public.mensagens(whatsapp_msg_id)
  WHERE whatsapp_msg_id IS NOT NULL;

-- ---- Índices de performance para os schedulers ----
CREATE INDEX IF NOT EXISTS idx_leads_optout      ON public.leads(opt_out);
CREATE INDEX IF NOT EXISTS idx_leads_temperatura ON public.leads(temperatura DESC);
CREATE INDEX IF NOT EXISTS idx_leads_followup    ON public.leads(ultima_msg_nossa) WHERE ativo = true AND opt_out = false;

-- ---- Tabela de notificações / handoff (auditoria do que foi escalado) ----
CREATE TABLE IF NOT EXISTS public.notificacoes (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  lead_id UUID REFERENCES public.leads(id) ON DELETE CASCADE,
  tipo TEXT NOT NULL,            -- handoff | opt_out | sinal_compra | erro
  titulo TEXT NOT NULL,
  detalhe TEXT,
  lida BOOLEAN DEFAULT false,
  created_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_notificacoes_lida ON public.notificacoes(lida) WHERE NOT lida;

ALTER TABLE public.notificacoes ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "notificacoes_all" ON public.notificacoes;
CREATE POLICY "notificacoes_all" ON public.notificacoes FOR ALL USING (true) WITH CHECK (true);
