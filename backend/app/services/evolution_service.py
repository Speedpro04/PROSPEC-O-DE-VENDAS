import random
import time

import requests

from app.core.config import settings


class EvolutionService:
    def __init__(self):
        self.base_url = settings.EVOLUTION_API_URL.rstrip("/")
        self.api_key = settings.EVOLUTION_API_KEY
        self.instance = settings.EVOLUTION_INSTANCE

    @staticmethod
    def normalizar_telefone(phone: str) -> str:
        """Garante formato internacional brasileiro (55...)."""
        clean = "".join(filter(str.isdigit, phone or ""))
        if clean and not clean.startswith("55"):
            clean = "55" + clean
        return clean

    def _payload_v2(self, numero: str, text: str) -> dict:
        # Evolution API v2: campos no nível raiz.
        return {
            "number": numero,
            "text": text,
            "delay": 1200,
            "linkPreview": False,
        }

    def _payload_v1(self, numero: str, text: str) -> dict:
        # Evolution API v1: usa options/textMessage aninhados.
        return {
            "number": numero,
            "options": {"delay": 1200, "presence": "composing", "linkPreview": False},
            "textMessage": {"text": text},
        }

    def send_whatsapp(self, phone, text, anti_ban: bool = True):
        if not self.base_url or not self.instance:
            print("ERRO: Evolution API não configurada.")
            return False

        # Anti-ban: pequena espera aleatória simula digitação humana e
        # evita padrão robótico que leva ao bloqueio do número.
        if anti_ban:
            time.sleep(random.uniform(settings.ANTIBAN_DELAY_MIN, settings.ANTIBAN_DELAY_MAX))

        url = f"{self.base_url}/message/sendText/{self.instance}"
        headers = {"apikey": self.api_key, "Content-Type": "application/json"}
        numero = self.normalizar_telefone(phone)

        # Tenta o formato v2 (padrão atual); se o servidor reclamar do corpo
        # (400/422), tenta o formato v1. Assim funciona em ambas as versões.
        for formato, payload in (("v2", self._payload_v2(numero, text)),
                                 ("v1", self._payload_v1(numero, text))):
            try:
                response = requests.post(url, json=payload, headers=headers, timeout=20)
                if response.status_code in (200, 201):
                    return True
                # Só vale a pena tentar o outro formato se foi erro de validação.
                if response.status_code in (400, 422) and formato == "v2":
                    print(f"[evolution] v2 rejeitado ({response.status_code}), tentando v1...")
                    continue
                print(f"Erro Evolution API [{response.status_code}] ({formato}): {response.text[:300]}")
                return False
            except Exception as e:  # noqa: BLE001
                print(f"Erro ao enviar WhatsApp ({formato}): {str(e)}")
                return False
        return False

    def notificar_admin(self, mensagem: str) -> bool:
        """Envia um alerta de handoff para o WhatsApp do operador humano."""
        if not settings.ADMIN_WHATSAPP:
            print(f"[handoff] ADMIN_WHATSAPP não configurado. Alerta: {mensagem}")
            return False
        return self.send_whatsapp(settings.ADMIN_WHATSAPP, mensagem, anti_ban=False)

    def checar_conexao(self) -> dict:
        """
        Verifica se a instância do WhatsApp está conectada.
        Útil para o indicador Online/Offline do painel.
        """
        if not self.base_url or not self.instance:
            return {"ok": False, "erro": "Evolution API não configurada"}
        url = f"{self.base_url}/instance/connectionState/{self.instance}"
        try:
            r = requests.get(url, headers={"apikey": self.api_key}, timeout=15)
            if r.status_code != 200:
                return {"ok": False, "status_code": r.status_code, "erro": r.text[:200]}
            data = r.json()
            estado = (data.get("instance") or {}).get("state") or data.get("state")
            return {"ok": estado == "open", "estado": estado, "raw": data}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "erro": str(e)}


evolution_service = EvolutionService()
