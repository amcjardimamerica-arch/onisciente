"""Vários processos abrindo o banco ao mesmo tempo: um só refaz a parte comprimida (31/12/2026)."""
from __future__ import annotations

import multiprocessing as mp
import time

import pytest

from onisciente import partes


def _entra(caminho, fila):
    with partes.trava(caminho):
        fila.put(("entrou", time.monotonic()))
        time.sleep(0.2)
        fila.put(("saiu", time.monotonic()))


@pytest.mark.skipif(partes.fcntl is None, reason="a trava usa o fcntl")
def test_um_processo_por_vez(tmp_path):
    fila = mp.Queue()
    ps = [mp.Process(target=_entra, args=(tmp_path / "execucao.db", fila)) for _ in range(3)]
    for p in ps:
        p.start()
    passos = sorted((fila.get(timeout=20) for _ in range(6)), key=lambda x: x[1])
    for p in ps:
        p.join()
    assert [x[0] for x in passos] == ["entrou", "saiu"] * 3

