"""O avanço das filas dos motores e o alarme de fila parada.

Um motor que trabalha numa fila (os empenhos sem a ordem de pagamento lida, os CNPJs fornecedores sem
cadastro) pode rodar todo dia, sem erro nenhum, e não avançar: de 10/12 a 24/12/2026 as ordens ficaram em
461 relendo os mesmos 300 empenhos, e de 28/11 a 24/12/2026 o cadastro de empresas leu zero CNPJ. A rodada
ficava verde e nada mostrava o defeito.

Depois de cada rodada de coleta da agenda, cada fila registra quanto já foi feito e quanto falta, um retrato
por dia, no estado de coleta do sistema (``estado/onisciente_coleta.json``, chave ``progresso``). Fila com
pendência que passou dois dias ou mais sem avançar vira ficha de falha do sistema no parecer, como a fonte
parada.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Callable

from . import partes
from .coletores import base as coleta
from .nucleo.indicios import Familia, emitir

DIAS_SEM_AVANCO = 2
RETRATOS_GUARDADOS = 60


def _ordens(con: sqlite3.Connection) -> tuple[int, int]:
    """Empenhos: pendentes são os que nunca tiveram o popup lido; feitos, os com ordem lida ou já tentados (o popup que
    não traz ordem legível conta como passado pela fila, para o alarme medir se a fila anda)."""
    from .coletores import goiania_transweb as tw
    consulta = "despesas_favorecido"      # a consulta cujo popup de pagamento traz as ordens (portais.yml)
    tent = tw.tentativas_das_ordens(consulta, con)
    lidos = {e for (e,) in con.execute("SELECT DISTINCT empenho FROM despesa_eventos WHERE tipo = 'ordem_pagamento'")}
    fila = tw.empenhos_sem_ordem(con, consulta, criar=False)
    return sum(1 for d in fila if d["empenho"] not in tent), len(lidos | set(tent))


def _cadastro_cnpj(con: sqlite3.Connection) -> tuple[int, int]:
    from .coletores import cnpj as rf
    from .conferencias.emendas import cnpjs_das_emendas
    cnpjs = set(rf.cnpjs_do_banco(con)) | set(cnpjs_das_emendas(con))
    feitos = set()
    for tabela in ("cnpj_empresas", "cnpj_ausentes"):
        if partes.tem_tabela(con, tabela):
            feitos |= {c for (c,) in con.execute(f"SELECT cnpj FROM {tabela}")}
    return len(cnpjs - feitos), len(cnpjs & feitos)


# fila -> (o que é, função que mede (pendentes, feitos) no banco principal)
FILAS: dict[str, tuple[str, Callable[[sqlite3.Connection], tuple[int, int]]]] = {
    "ordens_de_pagamento": ("ordens de pagamento dos empenhos (popup do portal da despesa)", _ordens),
    "cadastro_cnpj": ("cadastro e quadro de sócios dos CNPJs fornecedores e de quem recebeu emenda", _cadastro_cnpj),
}


def medir(con: sqlite3.Connection) -> dict[str, dict]:
    """O retrato de cada fila agora; a fila que não se mede (tabela ausente) fica de fora."""
    saida = {}
    for nome, (_, medida) in FILAS.items():
        try:
            pendentes, feitos = medida(con)
        except (sqlite3.Error, KeyError, ValueError):
            continue
        saida[nome] = {"pendentes": int(pendentes), "feitos": int(feitos)}
    return saida


def registrar(banco: Path, hoje: date, *, caminho: Path = coleta.ESTADO) -> dict:
    """Mede as filas no banco principal e guarda o retrato do dia (o do mesmo dia é trocado)."""
    if not Path(banco).exists():
        return {}
    con = partes.conectar_leitura(Path(banco))
    try:
        retrato = medir(con)
    finally:
        con.close()
    estado = coleta._carregar_estado(caminho)
    progresso = estado.setdefault("progresso", {})
    dia = hoje.isoformat()
    for nome, r in retrato.items():
        serie = [x for x in progresso.get(nome, []) if x.get("dia") != dia]
        serie.append({"dia": dia, **r})
        progresso[nome] = sorted(serie, key=lambda x: x["dia"])[-RETRATOS_GUARDADOS:]
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(estado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return retrato


def paradas(estado: dict, hoje: date, dias: int = DIAS_SEM_AVANCO) -> list[dict]:
    """As filas com pendência que não avançaram em ``dias`` dias ou mais: o retrato mais novo tem o mesmo
    número de feitos (ou menos) que um retrato de ``dias`` dias antes, e as duas pontas têm pendência."""
    saida = []
    for nome, serie in sorted((estado.get("progresso") or {}).items()):
        if not serie:
            continue
        ultimo = serie[-1]
        if ultimo.get("pendentes", 0) <= 0:
            continue
        fim = date.fromisoformat(ultimo["dia"])
        if (hoje - fim).days > dias:
            continue                    # retrato velho: quem acusa é a rodada parada, não a fila
        antes = [x for x in serie if (fim - date.fromisoformat(x["dia"])).days >= dias and x.get("pendentes", 0) > 0]
        if not antes:
            continue
        base = antes[-1]
        if ultimo["feitos"] <= base["feitos"]:
            saida.append({"fila": nome, "desde": base["dia"], "ate": ultimo["dia"], "feitos": ultimo["feitos"],
                          "pendentes": ultimo["pendentes"],
                          "dias": (fim - date.fromisoformat(base["dia"])).days})
    return saida


def fichas(estado: dict, hoje: date, dias: int = DIAS_SEM_AVANCO) -> list:
    """A ficha vermelha de falha do sistema de cada fila parada."""
    out = []
    for p in paradas(estado, hoje, dias):
        texto = FILAS.get(p["fila"], (p["fila"], None))[0]
        out.append(emitir(
            codigo=f"SIS-PROGRESSO-{p['fila'].upper()}",
            familia=Familia.SIS,
            titulo=f"Fila sem avanço: {texto}",
            gravidade="alta",
            como_deveria=(f"A fila com pendência tem de avançar a cada rodada; {dias} dias sem nenhum item novo "
                          "é motor rodando sem efeito."),
            norma="Premissa do Onisciente: falha de coleta é falha do sistema",
            como_esta=(f"De {p['desde']} a {p['ate']} ({p['dias']} dias) a fila ficou em {p['feitos']} feitos, com "
                       f"{p['pendentes']} pendentes."),
            niveis=[],
            documento_faltante=True,
            providencia="Corrigir o motor desta fila; enquanto isso, o que ela alimenta fica incompleto.",
            origem="sistema",
        ))
    return out
