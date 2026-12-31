"""Retenção: nada do que foi coletado é apagado (decisão P-05, 31/12/2026).

A regra antiga (R10) apagava, depois de 30 dias, a edição do Diário sem acerto
no léxico. Dado encontrado é dado coletado, e o coletado fica inteiro.
"""
from __future__ import annotations

from util import ESTADO, gravar_json, ler_json


def marcar_relevante(data_iso: str, grupos: list[str]) -> None:
    """Chamado pela rotina diária quando a edição casa no léxico."""
    registro = ler_json(ESTADO / "dom_registro.json", {})
    if data_iso in registro:
        registro[data_iso]["relevante"] = True
        registro[data_iso]["grupos"] = grupos
        gravar_json(ESTADO / "dom_registro.json", registro)
