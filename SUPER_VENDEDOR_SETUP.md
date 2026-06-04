# 🚀 SQR Vendas — Ativação do "Super Vendedor"

O SQR Vendas é **um CRM único que vende os 3 produtos** (Solara Connect, AutoRacer, Yachts Atlas)
de forma autônoma pelo WhatsApp, usando SPIN Selling + IA + RAG.

---

## 1. Segurança (FAZER PRIMEIRO — urgente)

O `.env` estava commitado em repositório público. **Rotacione todas as chaves:**

- [ ] Supabase: gerar nova `service_role` e `anon key` (Project Settings → API)
- [ ] NVIDIA/IA: gerar nova `AI_API_KEY`
- [ ] Evolution API: gerar nova `apikey`
- [ ] Trocar a senha do admin (`VITE_ADMIN_PASS`)

Depois atualize o `.env` local e os secrets no EasyPanel. O `.env` já não é mais rastreado pelo git.

---

## 2. Banco de dados (migração)

No **SQL Editor** do Supabase do CRM (projeto `jjblaextpypujptildwz`), rode:

```
supabase_migration_super_vendedor.sql
```

É idempotente (pode rodar mais de uma vez). Adiciona: temperatura, opt_out, precisa_humano,
ultima_msg_lead/nossa, idempotência de mensagens e a tabela `notificacoes`.

---

## 3. Variáveis de ambiente novas (`.env` do backend)

```env
ADMIN_WHATSAPP=55XXXXXXXXXXX   # seu WhatsApp p/ receber handoffs (lead quente/irritado)
WEBHOOK_TOKEN=algum-token-secreto  # protege o webhook
MENSAGEM_MAX_CHARS=350
ANTIBAN_DELAY_MIN=3
ANTIBAN_DELAY_MAX=9
TEMPERATURA_HANDOFF=75
```

---

## 4. Evolution API (WhatsApp)

- [ ] Subir o container (hoje `https://ativo-evo.solaraconnect.online` retorna 404 do EasyPanel)
- [ ] Confirmar conexão: `GET /webhook/status` deve retornar `{"ok": true, "estado": "open"}`
- [ ] Configurar o webhook na Evolution apontando para: `https://SEU-BACKEND/webhook/evolution`
      com o evento **MESSAGES_UPSERT** e o header `x-webhook-token` = seu `WEBHOOK_TOKEN`

---

## 5. Subir o backend

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000        # API
celery -A app.core.celery_app worker --loglevel=info   # worker (processa as conversas)
celery -A app.core.celery_app beat --loglevel=info     # agendador (disparos/follow-ups)
```

> No Windows, o worker do Celery pode exigir `--pool=solo`.

---

## 6. Como o vendedor funciona

1. **Prospecção** → leads entram (manual, CSV ou Outscraper) com `estagio = novo`.
2. **Disparo** → o beat inicia conversas às 9h e 14h (`disparar_leads_novos`), começando pela **Situação**.
3. **Conversa** → o lead responde → webhook → o cérebro (`intent_service`) analisa
   (temperatura, dores, objeção, sinal de compra) → busca argumentos no **RAG** →
   gera a resposta e avança no funil SPIN.
4. **Follow-up** → quem esfria recebe novo toque após `INTERVALO_HORAS` (respeitando horário comercial e `MAX_TENTATIVAS`).
5. **Handoff** → lead quente/irritado/pedindo humano → alerta no seu WhatsApp + registro em `/notificacoes`.
6. **Opt-out** → "parar/sair" → para na hora e marca o lead (LGPD).

---

## 7. Endpoints úteis

- `GET /health` — saúde geral (WhatsApp + RAG)
- `GET /webhook/status` — Online/Offline do WhatsApp
- `GET /notificacoes?apenas_nao_lidas=true` — handoffs pendentes
- `POST /scheduler/trigger-now` — força disparo de leads novos
- `POST /scheduler/run-followups` — força follow-ups
- `POST /assistente/ask` — assistente RAG manual (apoio ao operador)
