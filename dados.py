"""Guarda jams e pontos em dados.json."""
import json
import os
from pathlib import Path

ARQUIVO = Path(__file__).with_name("dados.json")
_dados = json.loads(ARQUIVO.read_text("utf-8")) if ARQUIVO.exists() else {}


def secao(nome: str) -> dict:
    """Devolve uma parte dos dados. Depois de alterar, chame salvar()."""
    return _dados.setdefault(nome, {})


def salvar():
    temporario = ARQUIVO.with_suffix(".tmp")
    temporario.write_text(json.dumps(_dados, ensure_ascii=False, indent=1), "utf-8")
    os.replace(temporario, ARQUIVO)  # nunca deixa o arquivo pela metade
