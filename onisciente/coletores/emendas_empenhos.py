"""Quando cada emenda federal ou estadual foi empenhada, para quem e para quê (pedido do titular de 24/12/2026).

    python -m onisciente.coletores.emendas_empenhos                # as duas leituras
    python -m onisciente.coletores.emendas_empenhos --so estado    # só o Estado

O painel da Prefeitura só diz o que o Município empenhou. As duas leituras daqui dizem o que foi empenhado na origem:

* ``empenhos_uniao.json``: o arquivo "Emendas parlamentares por Documentos de Despesa" do Portal da Transparência traz
  cada empenho com a data, quem recebe e a ação; o de "Apoiamento" traz o parlamentar que pediu o dinheiro das emendas
  de comissão. Ficam só os de quem tem sede em Goiânia ou com aplicação aqui. O ano que já fechou não é relido.
* ``empenhos_estado.json``: os dados abertos da Secretaria da Economia de Goiás. O texto do empenho escreve o número da
  emenda, o deputado, a cidade e o objeto, inclusive das partes (815.1, 815.2) que a lista da lei deixa A DEFINIR.

Em dezembro de 2026 parte dos arquivos "Empenhos" do Estado trazia a tabela de pagamentos no lugar. A tabela certa ainda
estava na consulta do próprio portal em seis meses; nos outros a data do empenho não está publicada, e vale só o
pagamento. O mês lido certo uma vez não se perde se o Estado o trocar depois. A pessoa física fica com o nome e o
documento como o Estado publicou (P-04).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import time
import urllib.error
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .emendas_fontes import FUSO, PASTA, Leitura, abrir, chato, gravar, numero

UNIAO = "https://portaldatransparencia.gov.br/download-de-dados/"
DOCUMENTOS, APOIO = UNIAO + "emendas-parlamentares-documentos/{ano}", UNIAO + "apoiamento-emendas-parlamentares-documentos/{ano}"
PRIMEIRO_ANO = 2019                 # as emendas pagas em 2026 a quem é daqui vêm de 2019 para cá
ESTADO_INTEIRO = 2026        # deste ano em diante, os empenhos de Goiás inteiro (pedido do titular de 25/12/2026); antes, só os de Goiânia
IBGE = "520870"
ESTADO = "https://dadosabertos.go.gov.br/"
EXERCICIO = 2026


def insistir(url: str) -> bytes:
    """O portal do Estado às vezes não atende na primeira: três tentativas. Recusa (403, 404) não se repete."""
    for n in range(3):
        try:
            return abrir(url, tempo=90)
        except urllib.error.HTTPError:
            raise
        except OSError:
            if n == 2:
                raise
            time.sleep(10 * (n + 1))
    raise AssertionError


def _dia(t: str) -> str:
    """'16/06/2026' ou '2026-06-16 09:00:00' -> '2026-06-16'."""
    t = str(t or "").strip()
    m = re.match(r"(\d\d)/(\d\d)/(20\d\d)", t)
    return f"{m[3]}-{m[2]}-{m[1]}" if m else t[:10]


def _digitos(t) -> str:
    return re.sub(r"\D", "", str(t or ""))


def _zip(b: bytes):
    z = zipfile.ZipFile(io.BytesIO(b))
    linhas = csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]), "cp1252", newline=""), delimiter=";")
    cab = next(linhas)
    return cab, linhas


# --- A União ------------------------------------------------------------------------------------------

def _de_goias(l: list, c: dict, estado_inteiro: bool) -> bool:
    """A linha é de Goiânia; com ``estado_inteiro``, de qualquer município de Goiás (o favorecido ou a aplicação)."""
    ibge = l[c["Código IBGE do município de aplicação do recurso"]] if "Código IBGE do município de aplicação do recurso" in c else ""
    if l[c["Município Favorecido"]] == "GOIANIA" or ibge.startswith(IBGE):
        return True
    return estado_inteiro and (ibge.startswith("52") or any(l[c[k]].strip() in ("GO", "GOIÁS", "GOIAS") for k in ("UF Favorecido", "UF de aplicação do recurso") if k in c))


def documentos_da_uniao(b: bytes, estado_inteiro: bool = False) -> tuple[list[dict], dict[str, str]]:
    """Os empenhos de quem tem sede em Goiânia (ou em Goiás inteiro), e o nome de cada autor pelo código (os quatro dígitos do número)."""
    cab, linhas = _zip(b)
    c = {n: i for i, n in enumerate(cab)}
    falta = {"Código da Emenda", "Data Documento", "Fase da despesa", "Município Favorecido", "Ação", "Código Documento"} - set(c)
    if falta:
        raise Leitura(f"o arquivo de documentos da União mudou de colunas: faltam {sorted(falta)}")
    out, autores, n = [], {}, 0
    for l in linhas:
        n += 1
        if len(l) < len(cab):
            continue
        autores[l[c["Código do Autor da Emenda"]]] = l[c["Nome do Autor da Emenda"]].strip()
        if l[c["Fase da despesa"]] != "Empenho":
            continue
        if not _de_goias(l, c, estado_inteiro):
            continue
        fisica = chato(l[c["Tipo Favorecido"]]).startswith("PESSOA FISICA")
        acao, plano = l[c["Ação"]].strip(), l[c["Plano Orçamentário"]].strip()
        out.append({"emenda": l[c["Código da Emenda"]], "empenho": l[c["Código Documento"]][-12:], "documento": l[c["Código Documento"]],
                    "data": _dia(l[c["Data Documento"]]), "valor": numero(l[c["Valor Empenhado"]]), "cnpj": "" if fisica else _digitos(l[c["Código favorecido"]]),
                    **({"pessoa_fisica": True, "documento_do_favorecido": l[c["Código favorecido"]].strip()} if fisica else {}),
                    "nome": l[c["Favorecido"]].strip(), "municipio": l[c["Município Favorecido"]].strip(), "orgao": l[c["Órgão Superior"]].strip(), "acao": acao,
                    "plano": "" if chato(plano) == chato(acao) or "DESPESAS DIVERSAS" in chato(plano) else plano})
    if n < 1000:
        raise Leitura(f"arquivo de documentos da União curto demais: {n} linhas")
    return sorted(out, key=lambda x: (x["emenda"], x["data"], x["documento"])), autores


def apoio_da_uniao(b: bytes, estado_inteiro: bool = False) -> list[dict]:
    """Quem apoiou cada empenho de emenda de comissão ou de relator pago a quem tem sede em Goiânia, sem os apoios retirados."""
    cab, linhas = _zip(b)
    c = {n: i for i, n in enumerate(cab)}
    if {"Apoiador", "Empenho", "Código da Emenda", "Data Retirada do Apoio"} - set(c):
        raise Leitura("o arquivo de apoiamento da União mudou de colunas")
    out = [{"emenda": l[c["Código da Emenda"]], "documento": l[c["Empenho"]], "apoiador": l[c["Apoiador"]].strip(), "data": _dia(l[c["Data do Apoio"]])}
           for l in linhas if len(l) >= len(cab) and _de_goias(l, c, estado_inteiro) and not l[c["Data Retirada do Apoio"]].strip()]
    return sorted({json.dumps(x, sort_keys=True): x for x in out}.values(), key=lambda x: (x["emenda"], x["documento"], x["apoiador"]))


def ler_uniao(antes: dict, ler=abrir) -> dict:
    agora = datetime.now(FUSO)
    d = {"fonte": "Portal da Transparência da União: emendas por documentos de despesa e apoiamento", "pagina": UNIAO + "emendas-parlamentares-documentos",
         "lida_em": agora.date().isoformat(), "provas": dict(antes.get("provas") or {}), "autores": dict(antes.get("autores") or {})}
    empenhos, apoio, fisicas = (defaultdict(list) for _ in range(3))
    for nome, x in (("empenhos", empenhos), ("apoio", apoio), ("empenhos_pessoa_fisica", fisicas)):
        for l in antes.get(nome) or []:
            x[str(l["ano"])].append(l)
    for ano in range(PRIMEIRO_ANO, agora.year + 1):
        a = str(ano)
        # O ano fechado só para de voltar quando foi lido depois de fevereiro do seguinte: até lá a União ainda o corrige.
        if ano < agora.year and (d["provas"].get(a) or {}).get("lida_em", "") >= f"{ano + 1}-03-01" and "pessoas_fisicas" in d["provas"][a]:
            continue
        try:
            b = ler(DOCUMENTOS.format(ano=ano))
        except urllib.error.HTTPError as e:
            if e.code in (403, 404) and ano == agora.year and a not in d["provas"]:
                print(f"União {ano}: ainda sem o arquivo do ano ({e.code}); os anteriores seguem", file=sys.stderr)
                continue
            raise
        docs, autores = documentos_da_uniao(b, ano >= ESTADO_INTEIRO)
        empenhos[a] = [{"ano": ano} | x for x in docs if not x.get("pessoa_fisica")]
        # A pessoa física vai numa lista própria: a análise das emendas é de entidade, empresa e órgão (P-05: nada fica de fora).
        fisicas[a] = [{"ano": ano} | x for x in docs if x.get("pessoa_fisica")]
        d["autores"] |= {k: v for k, v in autores.items() if ano >= agora.year - 1 or k not in d["autores"]}
        d["provas"][a] = {"url": DOCUMENTOS.format(ano=ano), "sha256": hashlib.sha256(b).hexdigest(), "lida_em": d["lida_em"], "empenhos": len(empenhos[a]), "pessoas_fisicas": len(fisicas[a])}
        if ano >= 2020:             # o apoiamento começa em 2020
            apoio[a] = [{"ano": ano} | x for x in apoio_da_uniao(ler(APOIO.format(ano=ano)), ano >= ESTADO_INTEIRO)]
    d["empenhos"] = [x for a in sorted(empenhos) for x in empenhos[a]]
    d["empenhos_pessoa_fisica"] = [x for a in sorted(fisicas) for x in fisicas[a]]
    d["apoio"] = [x for a in sorted(apoio) for x in apoio[a]]
    return d


# --- O Estado -----------------------------------------------------------------------------------------

_NUM = re.compile(r"(?:EMENDA(?: PARLAMENTAR)?(?: ESTADUAL)?(?: IMPOSITIVA)?S?|\bEPI)\s*(?:N\S*|NUMERO)?\s*[.:]*\s*(\d{1,4}(?:\s?[.\-]\s?\d{1,3})?)(?!\d)(?!\s?/\s?20(?!26))")


def numero_no_texto(t: str) -> str:
    """O número da emenda como o empenho do Estado escreve: 'Emenda Parlamentar Impositiva número 591.13', 'EPI 951-12'."""
    m = _NUM.search(chato(str(t or "").replace("º", " ").replace("°", " ")))
    return re.sub(r"\s", "", m[1]).replace("-", ".").lstrip("0") if m else ""


def _tabela(ler, ident: str, arquivo: str, coluna: str) -> list[dict]:
    """A tabela de um mês: primeiro a consulta do portal, depois o arquivo. Só vale a que tem a coluna pedida."""
    motivo = "não abriu"
    for url, sep in ((f"{ESTADO}datastore/dump/{ident}", ","), (arquivo, ";")):
        try:
            l = list(csv.DictReader(io.StringIO(ler(url).decode("utf-8-sig", "replace")), delimiter=sep))
        except OSError as e:
            motivo = f"não abriu ({e})"[:80]
            continue
        if l and coluna in l[0]:
            return l
        motivo = "o arquivo traz pagamentos no lugar" if l and "VALR_OP" in l[0] else "veio vazio ou com outras colunas"
    raise Leitura(motivo)


def recursos(html: str, exercicio: int = EXERCICIO) -> dict[str, tuple[str, str]]:
    """Os arquivos do ano na página do conjunto: mês -> (identificador, endereço). O último de cada mês é o que vale."""
    out = {}
    for url, i, mes in re.findall(rf'(https?://[^"]+/resource/([0-9a-f-]{{36}})/download/[^"]*_{exercicio}(\d\d)\.csv)', html):
        out.setdefault(mes, (i, url))
    return out


def ler_estado(antes: dict, ler=insistir) -> dict:
    agora = datetime.now(FUSO)
    emp = {x["empenho"]: x for x in antes.get("empenhos") or []}
    meses = {"empenhos": dict((antes.get("meses") or {}).get("empenhos") or {}), "pagamentos": {}}
    html = {c: ler(f"{ESTADO}dataset/{c}").decode("utf-8", "replace") for c in ("empenhos", "pagamentos")}
    paginas = {c: recursos(h) for c, h in html.items()}
    if not paginas["empenhos"] or not paginas["pagamentos"]:
        raise Leitura("a página dos dados abertos do Estado não lista os arquivos do ano")
    # A emenda empenhada em 2026 pode ser paga nos anos seguintes: os pagamentos seguem até o ano corrente.
    for ano in range(EXERCICIO + 1, agora.year + 1):
        paginas["pagamentos"] |= {f"{ano}-{m}": x for m, x in recursos(html["pagamentos"], ano).items()}

    def registro(num: str, texto: str, l: dict, credor: str, doc: str) -> dict | None:
        n = numero_no_texto(texto)
        if not n or not num.startswith(str(EXERCICIO)):     # empenho de outro ano é de emenda de outra lei
            return None
        fisica = "*" in doc
        return {"empenho": num, "emenda": n, "data": "", "valor": None, "credor": credor.strip(),
                "cnpj": "" if fisica else _digitos(doc), **({"documento": doc.strip()} if fisica else {}), "orgao": l["CODG_ORGAO"], "texto": " ".join(texto.split())}

    for mes, (i, url) in sorted(paginas["empenhos"].items()):
        try:
            tab = _tabela(ler, i, url, "DATA_EMPENHO")
        except Leitura as e:
            if meses["empenhos"].get(mes) != "lido":
                meses["empenhos"][mes] = str(e)
            continue
        meses["empenhos"][mes] = "lido"
        for l in tab:
            num = _digitos(l["NUMR_EMPENHO"])
            r = registro(num, l["DESCRICAO_EMPENHO"], l, l["RAZAO_SOCIAL_CREDOR"], l["CPF_CNPJ"])
            if r:
                emp[num] = r | {"data": _dia(l["DATA_EMPENHO"]), "valor": numero(l["SALDO_EMPENHADO"]), "processo": l["NUMR_PROCESSO_EMPENHO"].strip()}
    pagos: dict[str, dict] = {}
    for mes, (i, url) in sorted(paginas["pagamentos"].items()):
        try:
            tab = _tabela(lambda u: ler(url) if "/dump/" in u else ler(u), i, url, "VALR_OP")
        except Leitura:
            tab = list(csv.DictReader(io.StringIO(ler(url).decode("utf-8-sig", "replace")), delimiter=";"))
            if not tab or "VALR_OP" not in tab[0]:
                raise Leitura(f"pagamentos do Estado, mês {mes}: colunas inesperadas") from None
        meses["pagamentos"][mes] = "lido"
        for l in tab:
            num = _digitos(l["NUMR_EMPENHO"])
            r = emp.get(num) or registro(num, l["DESCRICAO"], l, l["NOME_CREDOR"], l["CPF_CNPJ_CREDOR"])
            if not r:
                continue
            emp[num] = r
            p = pagos.setdefault(num, {"pago": 0.0, "datas": set()})
            v = numero(l["VALR_OP"])
            p["pago"] = round(p["pago"] + v, 2)
            if v:
                p["datas"].add(_dia(l["DATA_COMPLETA"]))
    for num, r in emp.items():
        p = pagos.get(num) or {"pago": r.get("pago", 0.0), "datas": set()}
        r["pago"] = p["pago"]
        if p["datas"]:
            r["primeiro_pagamento"], r["ultimo_pagamento"] = min(p["datas"]), max(p["datas"])
    if len(emp) < 1000:
        raise Leitura(f"poucos empenhos de emenda no Estado: {len(emp)}")
    linhas = [r | {"sha256": hashlib.sha256(json.dumps({k: v for k, v in r.items() if k != "sha256"}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()}
              for _n, r in sorted(emp.items())]
    return {"fonte": "Dados abertos de Goiás, Secretaria de Estado da Economia: empenhos e pagamentos", "pagina": ESTADO + "dataset/empenhos",
            "pagina_pagamentos": ESTADO + "dataset/pagamentos", "lida_em": agora.date().isoformat(), "exercicio": EXERCICIO, "meses": meses, "empenhos": linhas}


LEITURAS = {"uniao": ("empenhos_uniao.json", ler_uniao), "estado": ("empenhos_estado.json", ler_estado)}


def principal(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--so", choices=list(LEITURAS))
    p.add_argument("--pasta", type=Path, default=PASTA)
    a = p.parse_args(argv)
    falhas = 0
    for nome, (arquivo, ler) in LEITURAS.items():
        if a.so and a.so != nome:
            continue
        c = a.pasta / arquivo
        try:
            gravar(c, ler(json.loads(c.read_text(encoding="utf-8")) if c.exists() else {}))
            print(f"{nome}: lido, {c.stat().st_size} bytes")
        except Exception as e:  # noqa: BLE001  a outra leitura não depende desta
            falhas += 1
            print(f"{nome}: FALHOU, a leitura anterior fica: {type(e).__name__}: {str(e)[:400]}", file=sys.stderr)
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(principal())
