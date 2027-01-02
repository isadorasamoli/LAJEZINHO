"""Conversa com a IA (Groq por padrão)."""
import logging
import re

import aiohttp

import config
from conteudo import FAQ

log = logging.getLogger("lajezinho.ia")

INSTRUCAO = (
    "Você é o assistente de suporte da Liga Acadêmica de Jogos Eletrônicos, focada em criar jogos. "
    "Atenda os membros em português, de forma amigável e direta, em no máximo 1200 caracteres, "
    "com formatação simples do Discord (sem tabelas). "
    "Ajude com gamedev (Godot, Unity, C#, GDScript, arte, áudio), com o servidor e com os projetos da Liga. "
    "Se houver print de erro, diga qual erro aparece e como investigar. "
    "Se não souber ou faltar informação, diga isso e pergunte o que falta, sem inventar. "
    "Sobre a Liga, use somente as informações abaixo; o que não estiver nelas, a diretoria confirma. "
    "Se o caso precisar de uma pessoa, sugira o botão 'Chamar mentor' no início do ticket.\n\n"
    "Informações da Liga:\n"
    + ("\n".join(f"## {nome}\n{texto}" for nome, texto in FAQ.items() if texto) or "(nenhuma)")
)


async def responder(mensagens: list[dict], imagens: list[str]) -> str | None:
    """Recebe a conversa e imagens (data URI). Devolve None se a IA falhar."""
    if not config.IA_ATIVA:
        return None
    mensagens = [dict(m) for m in mensagens]
    if imagens:
        mensagens[-1]["content"] = [
            {"type": "text", "text": mensagens[-1]["content"]},
            *({"type": "image_url", "image_url": {"url": url}} for url in imagens),
        ]
    modelo = config.IA_MODELO_IMAGEM if imagens else config.IA_MODELO
    corpo = {
        "model": modelo,
        "messages": [{"role": "system", "content": INSTRUCAO}, *mensagens],
        "max_completion_tokens": 1200,
    }
    if "groq.com" in config.IA_URL:  # menos raciocínio = resposta rápida e dentro do limite
        if "gpt-oss" in modelo:
            corpo["reasoning_effort"] = "low"
        elif "qwen" in modelo:
            corpo["reasoning_effort"] = "none"
    cabecalho = {"Authorization": f"Bearer {config.IA_CHAVE}"} if config.IA_CHAVE else {}
    try:
        async with (
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=45)) as sessao,
            sessao.post(f"{config.IA_URL}/chat/completions", json=corpo, headers=cabecalho) as r,
        ):
            if r.status != 200:
                log.error("A IA respondeu %s (modelo %s): %s", r.status, modelo, (await r.text())[:300])
                return None
            texto = (await r.json())["choices"][0]["message"]["content"] or ""
    except (aiohttp.ClientError, TimeoutError, ValueError, LookupError, TypeError) as erro:
        log.error("Não consegui falar com a IA: %r", erro)
        return None
    return re.sub(r"<think>.*?(</think>|$)", "", texto, flags=re.S).strip() or None
