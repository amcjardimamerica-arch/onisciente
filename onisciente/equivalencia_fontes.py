"""Equivalência entre a fonte antiga de três dígitos do portal de Goiânia e a fonte nova da STN (lacuna L4).

O portal de execução de Goiânia (TransWeb) publica a fonte de cada empenho no código antigo de três dígitos
(100, 102, 107...), e a matriz de saldos contábeis (SICONFI) usa a fonte padronizada pela STN (Portaria
STN 710/2021: 1500, 1600...). Sem a ponte entre as duas, as estações Origem, Fonte e Dotação do percurso de
cada empenho não acendem e a integridade da trilha fica zero (requisitos 30, 31 e 83).

A tabela oficial de compatibilização fica nas "Tabelas de codificação" do TCM-GO, que recusa a leitura
automática (robots.txt) e responde 403 à coleta; ela entra por ``config/equivalencia_fontes.yml`` quando o
usuário trouxer o arquivo. Enquanto isso, a ponte vem do próprio Município: o histórico de parte dos
empenhos escreve a fonte nova ao lado da antiga ("FONTE: 107 ... FONTE / CO STN: 1600 0000"). Um código antigo
ganha a equivalência quando ao menos ``CONSENSO`` das menções concordam; o que discorda fica de fora, nunca
palpite. Cada equivalência guarda quantas menções a sustentam e um empenho de exemplo (endereço e SHA-256).
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import RAIZ
from . import partes as _partes

OFICIAL = RAIZ / "config" / "equivalencia_fontes.yml"
CONSENSO = 0.9          # fração mínima das menções que apontam a mesma fonte nova
MINIMO = 1              # menções mínimas para valer a equivalência
_STN = re.compile(r"(?:CO\s*STN|FONTE\s*/\s*CO\s*STN|STN)\s*[:/-]?\s*([12]\d{3})\b")


@dataclass
class Equivalencia:
    antiga: str
    nova: str
    origem: str                        # "oficial" (tabela do TCM-GO ou do Município) ou "historico"
    mencoes: int = 0
    discordantes: dict = field(default_factory=dict)
    exemplo_url: str = ""
    exemplo_sha256: str = ""


def oficial(caminho: Path | str | None = None) -> dict[str, Equivalencia]:
    p = Path(caminho or OFICIAL)
    if not p.exists():
        return {}
    bruto = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    saida = {}
    for antiga, nova in (bruto.get("codigos") or {}).items():
        if nova:
            saida[str(antiga)] = Equivalencia(str(antiga), str(nova), "oficial")
    return saida


def do_historico(con) -> tuple[dict[str, Equivalencia], dict[str, dict]]:
    """As equivalências que o próprio histórico dos empenhos sustenta e as que ficaram em disputa."""
    if not _partes.tem_tabela(con, "despesa_eventos"):
        return {}, {}
    contagem: dict[str, Counter] = defaultdict(Counter)
    exemplo: dict[tuple[str, str], tuple[str, str]] = {}
    for fonte, hist, url, sha in con.execute(
            "SELECT fonte, historico, url, sha256 FROM despesa_eventos WHERE historico LIKE '%STN%' "
            "AND fonte IS NOT NULL AND fonte != ''"):
        antiga = re.sub(r"\D", "", fonte or "")
        if len(antiga) != 3:
            continue
        for nova in set(_STN.findall(hist or "")):
            if nova[0] != antiga[0]:              # 1xx é do exercício, 2xx de exercícios anteriores
                continue
            contagem[antiga][nova] += 1
            exemplo.setdefault((antiga, nova), (url or "", sha or ""))
    aceitas, disputa = {}, {}
    for antiga, c in contagem.items():
        nova, n = c.most_common(1)[0]
        total = sum(c.values())
        if n >= MINIMO and n / total >= CONSENSO:
            url, sha = exemplo[(antiga, nova)]
            aceitas[antiga] = Equivalencia(antiga, nova, "historico", n,
                                           {k: v for k, v in c.items() if k != nova}, url, sha)
        else:
            disputa[antiga] = dict(c)
    return aceitas, disputa


def tabela(con, caminho_oficial: Path | str | None = None) -> dict[str, Equivalencia]:
    """A ponte em uso: a tabela oficial, quando existe, vale sobre a do histórico."""
    aceitas, _ = do_historico(con)
    return {**aceitas, **oficial(caminho_oficial)}


def cobertura(con, equivalencias: dict[str, Equivalencia]) -> dict:
    """Quanto do empenhado tem a fonte nova (publicada ou pela ponte)."""
    if not _partes.tem_tabela(con, "despesa_eventos"):
        return {"empenhado": 0.0, "coberto": 0.0, "fracao": None, "codigos_sem_ponte": []}
    total = coberto = 0.0
    sem: Counter = Counter()
    for fonte, v in con.execute("SELECT fonte, sum(valor) FROM despesa_eventos WHERE tipo = 'empenho' GROUP BY 1"):
        d = re.sub(r"\D", "", fonte or "")
        total += v or 0.0
        if len(d) == 4 or d in equivalencias:
            coberto += v or 0.0
        else:
            sem[d or "(sem fonte)"] += v or 0.0
    return {"empenhado": round(total, 2), "coberto": round(coberto, 2),
            "fracao": round(coberto / total, 4) if total else None,
            "codigos_sem_ponte": [{"fonte": f, "empenhado": round(v, 2)} for f, v in sem.most_common()]}
