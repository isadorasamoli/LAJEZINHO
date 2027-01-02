"""Lê as configurações do arquivo .env."""
import os

from dotenv import load_dotenv

from conteudo import AREAS

load_dotenv()


def _id(nome: str) -> int | None:
    valor = (os.getenv(nome) or "").strip()
    if valor and not valor.isdigit():
        raise SystemExit(f"{nome} deve ser um ID numérico do Discord")
    return int(valor) if valor else None


DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
CANAL_SUPORTE = (os.getenv("CANAL_SUPORTE") or "suporte").lower()  # nome ou ID
CANAL_RANKING = _id("CANAL_RANKING")
PORT = int(os.getenv("PORT") or 8080)

# Cargos avisados: um geral e, se quiser, um por área (CARGO_ARTE, CARGO_AUDIO...)
CARGO_MENTORES = _id("CARGO_MENTORES")
CARGOS_AREA = {chave: _id(f"CARGO_{chave.upper()}") for chave in AREAS}
CARGOS = {c for c in (CARGO_MENTORES, *CARGOS_AREA.values()) if c}

# Qualquer serviço compatível com a API da OpenAI (Groq, OpenRouter, Ollama...)
IA_CHAVE = os.getenv("IA_CHAVE")
IA_URL = (os.getenv("IA_URL") or "https://api.groq.com/openai/v1").rstrip("/")
IA_MODELO = os.getenv("IA_MODELO") or "openai/gpt-oss-120b"
IA_MODELO_IMAGEM = os.getenv("IA_MODELO_IMAGEM") or "qwen/qwen3.8-27b"
IA_ATIVA = bool(IA_CHAVE or os.getenv("IA_URL"))
