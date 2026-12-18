"""Leitura do arquivo config.yaml."""

from pathlib import Path
from typing import Any

import yaml

RAIZ = Path(__file__).resolve().parents[2]
CAMINHO_PADRAO = RAIZ / "config.yaml"


def carregar_config(caminho: Path = CAMINHO_PADRAO) -> dict[str, Any]:
    """Lê o arquivo de configuração e devolve seu conteúdo."""
    with caminho.open(encoding="utf-8") as arquivo:
        config = yaml.safe_load(arquivo)
    if not isinstance(config, dict):
        raise ValueError(f"Configuração vazia ou inválida: {caminho}")
    return config
