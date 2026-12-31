"""Acesso a modelo: desligado (decisão A-01 do usuário, 31/12/2026).

O sistema levanta e confere por regra fixa; a avaliação é feita fora dele. As duas entradas continuam aqui para que
qualquer chamada esquecida pare com o motivo escrito, com chave no ambiente ou sem ela.
"""
from __future__ import annotations

MOTIVO = "decisão A-01 (31/12/2026): o sistema não chama modelo; a avaliação é feita fora dele"


def chamar(*_args, **_kwargs):
    raise RuntimeError(MOTIVO)


def chamar_em_lote(*_args, **_kwargs):
    raise RuntimeError(MOTIVO)
