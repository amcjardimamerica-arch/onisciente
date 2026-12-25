"""A lista das emendas dos deputados estaduais (Anexo IV da lei do orçamento de Goiás), lida do PDF que o Estado publica.

    python -m onisciente.coletores.emendas_estado --lista 2=anexo_2.pdf --lista 5=anexo_5.pdf

O Estado publica o anexo de 2026 em PDF e o refaz por portaria. Cada atualização traz a lista inteira de novo, e não só o que
mudou: a mais nova é a que vale, e a comparação com a primeira que lemos diz o que saiu, o que entrou e o que trocou de
entidade. A leitura só vale quando a soma das linhas de cada unidade fecha com o subtotal que o próprio documento escreve.

"A DEFINIR" não quer dizer parada: o portal da Prefeitura mostra emendas divididas (815.1, 815.2, 747.15, 396.9) que o
anexo mantém numa linha só, sem entidade. O destino delas só está no sistema das emendas do Estado, que recusa o robô.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from .. import RAIZ

SITE = "https://goias.gov.br/economia/wp-content/uploads/sites/45/2026/"
VERSOES = {
    2: {"nome": "2ª atualização", "norma": "Portaria nº 049/2026", "data": "2026-03-18", "url": SITE + "03/Portaria-49-e-anexo-unico.pdf"},
    3: {"nome": "3ª atualização", "norma": "Portaria Economia nº 270/2026", "data": "2026-10-15",
        "url": SITE + "10/ANEXO-UNICO-3a-Atualizacao-do-Anexo-IV-da-LOA-2026.pdf"},
    4: {"nome": "4ª atualização", "norma": "Portaria Economia nº 319/2026", "data": "2026-11-24",
        "url": SITE + "12/ANEXO-UNICO-4a-Atualizacao-do-Anexo-IV-da-LOA-2026.pdf"},
    5: {"nome": "5ª atualização", "norma": "Portaria Economia nº 345/2026", "data": "2026-12-10",
        "url": SITE + "12/ANEXO-UNICO-5a-Atualizacao-do-Anexo-IV-da-LOA-2026.pdf"},
}
UNIDADES = {
    "1901": "1901 - Gabinete do Secretário de Estado de Relações Institucionais",
    "2401": "2401 - Gabinete do Secretário de Estado da Educação",
    "2850": "2850 - Fundo Estadual de Saúde - FES",
    "4062": "4062 - Universidade Estadual de Goiás - UEG",
}
CAPTURAS = RAIZ / "dados" / "onisciente" / "capturas"
INDEFINIDO = "A DEFINIR"


class Leitura(RuntimeError):
    """O documento não veio inteiro ou não fecha com os próprios subtotais."""


def _reais(t: str) -> float:
    return round(float(re.sub(r"[^\d,]", "", t).replace(",", ".")), 2)


def celulas(pdf: Path) -> list[tuple[int, str, list[str]]]:
    """Cada linha de tabela do PDF: página, unidade do orçamento em que ela está e as nove células."""
    import pdfplumber  # só esta leitura, feita à mão quando sai lista nova, precisa dele
    saida, unidade = [], ""
    with pdfplumber.open(pdf) as doc:
        for n, pg in enumerate(doc.pages, 1):
            marcas = [(t.bbox[1], [re.sub(r"\s+", " ", c or "").strip() for c in r]) for t in pg.find_tables() for r in t.extract()]
            marcas += [(x["top"], m[1]) for x in pg.extract_text_lines() if (m := re.match(r"(\d{4}) - [A-ZÇÃÕÁÉÍÓÚÊÔÂ /.-]+$", x["text"].strip()))]
            for _y, x in sorted(marcas, key=lambda m: m[0]):
                if isinstance(x, str):
                    unidade = x
                else:
                    if m := re.match(r"(\d{4}) - ", x[0]):       # na 2ª atualização o título da unidade é uma célula da tabela
                        unidade = m[1]
                    saida.append((n, unidade, x))
    return saida


def linhas(cels: list[tuple[int, str, list[str]]]) -> list[dict]:
    """As emendas da lista. Falha se uma unidade não fecha com o subtotal impresso no fim dela."""
    out, soma, conferidas = [], defaultdict(float), set()
    for _p, unidade, c in cels:
        if len(c) != 9 or c[0] == "AUTOR" or not re.search(r"\d,\d\d$", c[8]):
            continue
        valor = _reais(c[8])
        if not any(c[:8]):                                  # o subtotal da unidade, sozinho na última coluna
            conferidas.add(unidade)
            if abs(soma[unidade] - valor) > 0.005:
                raise Leitura(f"unidade {unidade}: as linhas somam {soma[unidade]:.2f} e o documento diz {valor:.2f}")
            continue
        soma[unidade] += valor
        out.append({"autor": c[0], "numero": c[1], "beneficiario": c[2], "cnpj_fonte": c[3], "cnpj": re.sub(r"\D", "", c[3]), "area": c[4],
                    "objeto": c[5], "localizacao": c[6], "gnd": c[7], "valor": f"{valor:.2f}", "unidade": UNIDADES.get(unidade, unidade)})
    if set(soma) - conferidas:
        raise Leitura(f"unidades sem subtotal no documento: {sorted(set(soma) - conferidas)}")
    return out


def retrato(ls: list[dict]) -> dict:
    """Para onde a lista inteira vai: sem destino escrito, Goiânia e as outras cidades."""
    s: dict[str, list] = {"total": [0, 0.0], "a_definir": [0, 0.0], "goiania": [0, 0.0], "outras": [0, 0.0]}
    for x in ls:
        for k in ("total", "a_definir" if x["localizacao"] == INDEFINIDO else "goiania" if x["localizacao"] == "GOIANIA" else "outras"):
            s[k][0] += 1
            s[k][1] = round(s[k][1] + float(x["valor"]), 2)
    return {k: {"linhas": n, "valor": v} for k, (n, v) in s.items()}


def numeros(ls: list[dict]) -> list[dict]:
    """Cada emenda da lista inteira, com o deputado, a cidade e o valor: a chave para ligar o empenho do Estado à lei."""
    out: dict[str, dict] = {}
    for x in ls:
        d = out.setdefault(x["numero"], {"numero": x["numero"], "autor": x["autor"], "cidade": x["localizacao"], "valor": 0.0})
        d["valor"] = round(d["valor"] + float(x["valor"]), 2)
    return [out[n] for n in sorted(out, key=float)]


def _goiania(ls: list[dict]) -> dict[str, dict]:
    return {x["numero"]: x for x in ls if x["localizacao"] == "GOIANIA"}


def _raiz(t: str) -> str:
    return re.sub(r"\W", "", t).upper()


def mudancas(antes: list[dict], agora: list[dict]) -> list[dict]:
    """O que mudou para Goiânia entre duas listas: entrou, saiu ou trocou de entidade (o CNPJ é outro)."""
    a, b, out = _goiania(antes), _goiania(agora), []

    def lado(ls: list[dict], n: str) -> dict:
        x = next((x for x in ls if x["numero"] == n), None)
        return {"beneficiario": x["beneficiario"], "localizacao": x["localizacao"]} if x else {"beneficiario": "", "localizacao": ""}
    for n in sorted(a.keys() | b.keys(), key=float):
        x = b.get(n) or a[n]
        tipo = "entrou" if n not in a else "saiu" if n not in b else "trocou" if a[n]["cnpj"] != b[n]["cnpj"] else ""
        if tipo:
            out.append({"numero": n, "autor": x["autor"], "valor": x["valor"], "tipo": tipo,
                        "antes": lado(antes, n) if n not in a else {k: a[n][k] for k in ("beneficiario", "localizacao")},
                        "agora": lado(agora, n) if n not in b else {k: b[n][k] for k in ("beneficiario", "localizacao")}})
    return out


def _sha(x: dict) -> str:
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def montar(listas: dict[int, tuple[list[dict], str]], dia: str, anterior: dict) -> dict:
    """A captura que a aba lê: as linhas de Goiânia da lista mais nova, o retrato de cada lista e o que mudou desde a primeira."""
    ns = sorted(listas)
    nova, v = listas[ns[-1]][0], VERSOES[ns[-1]]
    d = "/".join(reversed(v["data"].split("-")))
    corpo = []
    for x in nova:
        if x["localizacao"] == "GOIANIA":
            x = x | {"versao": f"{v['nome']} - {v['norma']} ({d})", "url": v["url"]}
            corpo.append(x | {"sha256": _sha(x)})
    return {
        "fonte": "Estado de Goiás, Anexo IV da Lei 24.019/2026 (emendas parlamentares impositivas)",
        "pagina": "https://goias.gov.br/economia/legislacao-diversa/",
        "documentos": [{"nome": f"{v['nome']} do Anexo IV, {v['norma']}, de {d}", "url": v["url"]}],
        "lida_em": dia,
        "lida_por": "leitura das tabelas do PDF publicado, só as linhas com localização GOIANIA",
        "exercicio": 2026,
        "cobertura": {"lidas_por_inteiro": sorted({x["unidade"] for x in nova}),
                      "motivo": "a lista foi lida até a última página, e a soma de cada unidade fecha com o subtotal do documento; as linhas "
                                "ainda sem entidade e sem cidade (A DEFINIR) não entram, porque a fonte não diz para onde vão"},
        "nota": anterior["nota"],
        "versoes": [VERSOES[n] | {"sha256": listas[n][1]} | retrato(listas[n][0]) for n in ns],
        "mudancas_desde": VERSOES[ns[0]]["data"],
        "mudancas": mudancas(listas[ns[0]][0], nova),
        "linhas": corpo,
        "numeros": numeros(nova),
        "portal_do_municipio": anterior["portal_do_municipio"],
        "execucao_estadual": anterior["execucao_estadual"],
    }


def principal(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lista", action="append", required=True, metavar="N=ARQUIVO", help="número da atualização e o PDF dela")
    ap.add_argument("--dia", required=True, help="dia da leitura, AAAA-MM-DD")
    a = ap.parse_args(argv)
    listas = {}
    try:
        for x in a.lista:
            n, arq = x.split("=", 1)
            listas[int(n)] = (linhas(celulas(Path(arq))), hashlib.sha256(Path(arq).read_bytes()).hexdigest())
    except Leitura as e:
        print(f"A lista não entrou: {e}", file=sys.stderr)
        return 1
    ultima = sorted(CAPTURAS.glob("emendas_estaduais_*.json"))[-1]
    d = montar(listas, a.dia, json.loads(ultima.read_text(encoding="utf-8")))
    (CAPTURAS / f"emendas_estaduais_{a.dia}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(d["versoes"][-1], ensure_ascii=False), len(d["mudancas"]), "mudanças")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
