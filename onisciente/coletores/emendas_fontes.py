"""As fontes das emendas parlamentares que se leem por inteiro todo dia (pedidos do titular de 24/12/2026).

    python -m onisciente.coletores.emendas_fontes                  # as duas leituras
    python -m onisciente.coletores.emendas_fontes --so painel      # só o painel da Prefeitura

Duas leituras, cada uma num arquivo de ``dados/onisciente/emendas/``, sem tocar no banco:

* ``painel_goiania.json``: o painel "Emendas Parlamentares" que a Prefeitura publica, linha por linha. A página traz o
  quadro interativo aberto a qualquer visitante, e o robô faz a mesma consulta que o quadro faz ao abrir. Só pede as
  colunas que as páginas visíveis do painel mostram, e nunca o contato, que já vem do cadastro da Receita.
* ``uniao_goias.json``: quanto a lei orçamentária da União traz de emenda para Goiás em 2024, 2025 e 2026. O autorizado
  vem dos dados abertos do orçamento (SIOP, Ministério do Planejamento); autor, empenho, pagamento, restos a pagar e
  quem recebeu vêm do arquivo único de emendas do Portal da Transparência.

A leitura que falha ou volta curta não troca a anterior: o programa termina com erro e o arquivo fica como estava.
"""

from __future__ import annotations

import argparse
import base64
import csv
import gzip
import hashlib
import html
import io
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.request
import uuid
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .. import RAIZ, escopo
from .base import AGENTE

PASTA = RAIZ / "dados" / "onisciente" / "emendas"
FUSO = timezone(timedelta(hours=-3))
ULTIMO_ANO_PUBLICADO = 2026     # até aqui o arquivo do SIOP existe: se faltar, é falha, não espera

PAINEL = "https://www.goiania.go.gov.br/sing_transparencia/painel-emendas-parlamentares-2026/"
SIOP = "https://www1.siop.planejamento.gov.br/downloads/rdf/loa{ano}.csv.gz"
PORTAL = "https://portaldatransparencia.gov.br/download-de-dados/emendas-parlamentares/UNICO"


class Leitura(RuntimeError):
    """A fonte respondeu diferente do que se espera: a leitura anterior fica valendo."""


def abrir(url: str, cabecalhos: dict | None = None, corpo: bytes | None = None, tempo: int = 240) -> bytes:
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE, **(cabecalhos or {})}, data=corpo)
    with urllib.request.urlopen(pedido, timeout=tempo) as r:
        b = r.read()
    return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b


def chato(t) -> str:
    return " ".join(unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper().split())


def numero(t) -> float:
    t = str(t or "").strip()
    try:
        return float(t.replace(".", "").replace(",", ".") if "," in t else t)
    except ValueError:
        return 0.0


def sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


# --- O painel da Prefeitura ------------------------------------------------------------------------

TABELA = "f_ Emendas 2026"
# coluna do painel -> campo da linha. Todas estão em página visível do painel (Valores, Beneficiário, Objeto,
# Justificativa, Destinação, Emendas e Cronograma).
COLUNAS = {
    "Processo SEI": "processo", "Número Emenda": "emenda", "Parlamentar": "parlamentar", "Instituição": "instituicao",
    "Situação Atual": "situacao", "CNPJ": "cnpj", "Objeto da emenda": "objeto",
    "Fundamentação da escolha do objeto e do beneficiário": "justificativa",
    "REDESTINAÇÃO/OBSERVAÇÃO": "redestinacao", "Data do pagamento": "datas_pagamento",
}
MEDIDAS = {"Valor Total TF": "valor", "Valor Pago": "pago"}


def ler_dsr(resposta: dict) -> list[list]:
    """As linhas de uma resposta do quadro. Ele comprime: cada linha traz só o que mudou da anterior (``R`` marca as
    colunas repetidas e ``Ø`` as vazias, em bits) e os textos ficam num dicionário à parte."""
    dados = resposta["results"][0]["result"]["data"]
    ds = (dados.get("dsr") or {}).get("DS")
    if not ds:
        raise Leitura("o painel não respondeu com linhas: " + json.dumps(dados.get("dsr"), ensure_ascii=False)[:300])
    ds = ds[0]
    if not ds.get("IC", False):
        raise Leitura("o painel devolveu só parte das linhas")
    dic, saida, esquema, antes = ds.get("ValueDicts") or {}, [], [], []
    for grupo in ds.get("PH") or []:
        for linhas in grupo.values():
            for l in linhas:
                if "S" in l:
                    esquema, antes = l["S"], [None] * len(l["S"])
                rep, vazio, valores, atual = l.get("R", 0), l.get("Ø", 0), iter(l.get("C", [])), []
                for i, col in enumerate(esquema):
                    if rep >> i & 1:
                        atual.append(antes[i])
                    elif vazio >> i & 1:
                        atual.append(None)
                    else:                      # linha de uma coluna só traz o valor com o nome dela, sem a lista
                        v = l[col["N"]] if col["N"] in l else next(valores)
                        atual.append(dic[col["DN"]][v] if "DN" in col and isinstance(v, int) else v)
                saida.append(atual)
                antes = atual
    return saida


def _consulta(modelo: dict, relatorio: str, colunas: list[str], medidas: list[str], tabela: str = TABELA,
              tabela_medidas: str = "Medidas") -> bytes:
    de = [{"Name": "f", "Entity": tabela, "Type": 0}] if colunas else []
    de += [{"Name": "m", "Entity": tabela_medidas, "Type": 0}] if medidas else []
    sel = [{"Column": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": c}, "Name": c} for c in colunas]
    sel += [{"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": c}, "Name": c} for c in medidas]
    ligacao = {"Primary": {"Groupings": [{"Projections": list(range(len(sel)))}]}, "Version": 1,
               "DataReduction": {"DataVolume": 6, "Primary": {"Window": {"Count": 30000}}}}
    return json.dumps({"version": "1.0.0", "cancelQueries": [], "modelId": modelo["id"], "queries": [{
        "Query": {"Commands": [{"SemanticQueryDataShapeCommand": {"Query": {"Version": 2, "From": de, "Select": sel},
                                                                  "Binding": ligacao}}]},
        "QueryId": "", "ApplicationContext": {"DatasetId": modelo["dbName"], "Sources": [{"ReportId": relatorio}]}}]}).encode()


def ler_painel(ler=abrir) -> dict:
    """O painel inteiro, no formato da captura que a aba já lê, com o objeto e a redestinação que ele publica."""
    pagina = html.unescape(ler(PAINEL).decode("utf-8", "replace"))
    achado = re.search(r"https://app\.powerbi\.com/view\?r=[^\"'\s<>]+", pagina)
    if not achado:
        raise Leitura("a página da Prefeitura não traz mais o painel")
    r = parse_qs(urlparse(achado[0]).query)["r"][0]
    chave = json.loads(base64.b64decode(r + "=" * (-len(r) % 4)))["k"]
    casa = re.search(r"https://wabi-[a-z0-9-]+\.analysis\.windows\.net", ler(achado[0]).decode("utf-8", "replace"))
    if not casa:
        raise Leitura("o painel não diz de onde lê os dados")
    api = casa[0].replace("-redirect", "-api")
    cab = {"X-PowerBI-ResourceKey": chave, "Accept": "application/json", "ActivityId": str(uuid.uuid4()), "RequestId": str(uuid.uuid4())}
    m = json.loads(ler(f"{api}/public/reports/{chave}/modelsAndExploration?preferReadOnlySession=true", cab))
    modelo, rel = m["models"][0], m["exploration"]["report"]["objectId"]

    def pedir(*a, **k) -> list[list]:
        corpo = _consulta(modelo, rel, *a, **k)
        return ler_dsr(json.loads(ler(f"{api}/public/reports/querydata?synchronous=true",
                                      {**cab, "Content-Type": "application/json"}, corpo)))

    [[valor, pago, n, inst]] = pedir([], [*MEDIDAS, "Qtd Emendas", "Qtd de Instituições"])
    atualizado = pedir([], ["Atualização"], tabela_medidas="z. Data da Última Atualização")[0][0]
    return montar_painel(pedir(list(COLUNAS), list(MEDIDAS)), numero(valor), numero(pago), int(n), int(inst), str(atualizado),
                         datetime.now(FUSO))


def montar_painel(brutas: list[list], valor: float, pago: float, n: int, inst: int, atualizado: str, agora: datetime) -> dict:
    campos = [*COLUNAS.values(), *MEDIDAS.values()]
    linhas = []
    for b in brutas:
        d = {c: ("" if v is None else str(v).strip()) for c, v in zip(campos, b)}
        for c in MEDIDAS.values():
            d[c] = f"{numero(d[c]):.2f}"
        d["processo"] = d["processo"] or "-"
        d = {c: v for c, v in d.items() if v or c in ("processo", "emenda", "parlamentar", "instituicao", "situacao")}
        linhas.append(d | {"sha256": sha(d)})
    linhas.sort(key=lambda x: ([int(p) if p.isdigit() else 0 for p in x["emenda"].split(".")], x["emenda"], x["sha256"]))
    soma_v, soma_p = (round(sum(float(x[c]) for x in linhas), 2) for c in ("valor", "pago"))
    if len(linhas) != n or abs(soma_v - valor) > 1 or abs(soma_p - pago) > 1:
        raise Leitura(f"as linhas não fecham com o total do painel: {len(linhas)} de {n}; {soma_v} de {valor}; {soma_p} de {pago}")
    quando = re.search(r"(\d\d)/(\d\d)/(20\d\d)\D+(\d\d):(\d\d)", atualizado)
    return {
        "fonte": "Prefeitura de Goiânia, Painel Emendas Parlamentares 2026", "pagina": PAINEL,
        "atualizado_em": f"{quando[3]}-{quando[2]}-{quando[1]}T{quando[4]}:{quando[5]}" if quando else "",
        "lida_em": agora.date().isoformat(), "lida_as": agora.strftime("%H:%M"),
        "lida_por": "robô, uma vez por dia: a mesma consulta que o quadro faz ao abrir na página da Prefeitura",
        "exercicio": 2026, "totais_do_painel": {"emendas": n, "instituicoes": inst, "valor": valor, "pago": pago},
        "nota": "Cada linha como o painel publica, com os centavos. A soma das linhas é conferida com o total do painel a "
                "cada leitura. O sha256 é o da linha (JSON com as chaves em ordem, sem espaços).",
        "linhas": linhas}


# --- A União ------------------------------------------------------------------------------------------

RP = {"6": "individual", "7": "bancada", "8": "comissao", "9": "relator"}
TIPOS = {"INDIVIDUAL": "individual", "BANCADA": "bancada", "COMISSAO": "comissao", "RELATOR": "relator"}
_GO = re.compile(r"(?:\bGO$|\bESTADO DE GOIAS\b|\bGOIAS$)")


def tipo_da_emenda(t: str) -> str:
    c = chato(t)
    return next((v for k, v in TIPOS.items() if k in c), "outro")


def _soma(d: dict, chave, campos: dict[str, float]) -> None:
    x = d.setdefault(chave, defaultdict(float))
    x["n"] += 1
    for k, v in campos.items():
        x[k] += v


def _lista(d: dict, nomes: tuple[str, ...]) -> list[dict]:
    """O acumulado em lista, com as chaves pelo nome e os valores em centavos certos."""
    return [dict(zip(nomes, k)) | {c: (int(v) if c == "n" else round(v, 2)) for c, v in x.items()} for k, x in sorted(d.items(), key=str)]


def lei_da_uniao(ano: int, texto: str) -> dict:
    """As emendas na lei orçamentária da União de um ano: o total do país e o que tem Goiás escrito como lugar.

    O autorizado é a lei mais os créditos. Emenda com o lugar "Nacional" pode ir para Goiás e não entra aqui: a lei
    não diz para onde vai."""
    pais, goias, n = {}, {}, 0
    for l in csv.DictReader(io.StringIO(texto)):
        n += 1
        rp = RP.get(l["resultado_primario_codigo"].strip())
        if not rp:
            continue
        v = {"lei": numero(l["valor_dotacao_inicial"]), "autorizado": numero(l["valor_lei_mais_creditos"]),
             "empenhado": numero(l["valor_empenhado"]), "pago": numero(l["valor_pago"])}
        _soma(pais, (ano, rp), v)
        lugar = l["subtitulo_descricao"].strip()
        if _GO.search(chato(lugar)):
            _soma(goias, (ano, rp, lugar, l["acao_codigo"].strip(), l["acao_descricao"].strip(), l["unidade_orcamentaria_descricao"].strip()), v)
    if n < 20000:
        raise Leitura(f"SIOP {ano}: só {n} linhas")
    return {"linhas": n, "pais": _lista(pais, ("ano", "tipo")), "goias": _lista(goias, ("ano", "tipo", "lugar", "acao", "nome_acao", "unidade"))}


def emendas_do_portal(arquivo: bytes) -> dict:
    """Do arquivo único: as emendas com o lugar Goiás, o total do país por ano e tipo, e quem recebeu com sede em Goiás.

    A pessoa física entra com o nome e o documento como a União publicou, numa lista própria (P-05); as contas usam o total dela."""
    csv.field_size_limit(10 ** 9)
    z = zipfile.ZipFile(io.BytesIO(arquivo))

    def planilha(nome: str):
        return csv.DictReader(io.TextIOWrapper(z.open(nome), "cp1252"), delimiter=";")

    pais, goias, recebido, anos = {}, {}, {}, {str(a) for a in anos_do_escopo()}
    for l in planilha("EmendasParlamentares.csv"):
        ano = l["Ano da Emenda"].strip()
        if ano not in anos:
            continue
        t = tipo_da_emenda(l["Tipo de Emenda"])
        v = {"empenhado": numero(l["Valor Empenhado"]), "liquidado": numero(l["Valor Liquidado"]), "pago": numero(l["Valor Pago"]),
             "restos_inscritos": numero(l["Valor Restos A Pagar Inscritos"]), "restos_cancelados": numero(l["Valor Restos A Pagar Cancelados"]),
             "restos_pagos": numero(l["Valor Restos A Pagar Pagos"])}
        _soma(pais, (int(ano), t), v)
        if chato(l["UF"]) == "GOIAS":
            _soma(goias, (int(ano), t, l["Código da Emenda"].strip(), l["Nome do Autor da Emenda"].strip(), l["Tipo de Emenda"].strip(),
                          l["Município"].strip(), l["Nome Função"].strip(), l["Nome Ação"].strip()), v)
    fisicas, pessoas = {}, {}
    for l in planilha("EmendasParlamentares_PorFavorecido.csv"):
        ano = l["Ano/Mês"][:4]
        if l["UF Favorecido"].strip() != "GO" or ano not in anos:
            continue
        cod = l["Código da Emenda"].strip()
        t, de = tipo_da_emenda(l["Tipo de Emenda"]), int(cod[:4]) if re.match(r"20\d\d", cod) else 0
        v = {"recebido": numero(l["Valor Recebido"])}
        if chato(l["Tipo Favorecido"]) == "PESSOA FISICA":
            _soma(fisicas, (int(ano), t), v)
            _soma(pessoas, (l["Ano/Mês"].strip(), t, de, cod, l["Nome do Autor da Emenda"].strip(), l["Código do Favorecido"].strip(),
                            l["Favorecido"].strip(), l["Município Favorecido"].strip()), v)
            continue
        _soma(recebido, (int(ano), t, de, cod, l["Nome do Autor da Emenda"].strip(), l["Código do Favorecido"].strip(),
                         l["Favorecido"].strip(), l["Natureza Jurídica"].strip(), l["Município Favorecido"].strip()), v)
    if len(goias) < 100 or len(recebido) < 1000:
        raise Leitura(f"arquivo do Portal curto demais: {len(goias)} emendas e {len(recebido)} recebimentos de Goiás")
    return {"arquivo_de": max(datetime(*i.date_time) for i in z.infolist()).isoformat(timespec="minutes"),
            "pais": _lista(pais, ("ano", "tipo")),
            "goias": _lista(goias, ("ano", "tipo", "codigo", "autor", "modalidade", "municipio", "area", "acao")),
            "recebido_em_goias": _lista(recebido, ("ano", "tipo", "ano_da_emenda", "codigo", "autor", "cnpj", "nome", "natureza", "municipio")),
            "recebido_por_pessoa_fisica": _lista(fisicas, ("ano", "tipo")),
            "pessoas_fisicas": _lista(pessoas, ("mes", "tipo", "ano_da_emenda", "codigo", "autor", "documento", "nome", "municipio"))}


def anos_do_escopo(hoje: date | None = None) -> tuple[int, ...]:
    """Os exercícios lidos: de 2024 ao ano corrente em Goiânia (decisão R-02, 2027 continua)."""
    return tuple(escopo.exercicios(hoje or datetime.now(FUSO).date()))


def _ultimo_ano_guardado() -> int:
    """O último ano da lei federal na leitura guardada: ano que já foi lido não some por um 404."""
    p = PASTA / "uniao_goias.json"
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return max((x["ano"] for x in (d.get("lei") or {}).get("pais") or []), default=0)


def ler_uniao(ler=abrir) -> dict:
    leis, provas = [], []
    anos = anos_do_escopo()
    for ano in anos:
        try:
            b = ler(SIOP.format(ano=ano))
            lei = lei_da_uniao(ano, b.decode("utf-8-sig"))
        except urllib.error.HTTPError as e:
            # O arquivo do ano corrente só sai depois da sanção da lei: até lá a fonte responde que ele não existe.
            # Queda de rede, arquivo cortado ou ano que já foi lido não entram aqui: a leitura anterior fica.
            if e.code not in (403, 404) or ano != anos[-1] or ano <= max(ULTIMO_ANO_PUBLICADO, _ultimo_ano_guardado()):
                raise
            print(f"SIOP {ano}: ainda sem o arquivo do ano ({type(e).__name__}); os anteriores seguem", file=sys.stderr)
            continue
        leis.append(lei)
        provas.append({"url": SIOP.format(ano=ano), "sha256": hashlib.sha256(b).hexdigest(), "linhas": leis[-1]["linhas"]})
    b = ler(PORTAL)
    portal = emendas_do_portal(b)
    provas.append({"url": PORTAL, "sha256": hashlib.sha256(b).hexdigest(), "arquivo_de": portal["arquivo_de"]})
    agora = datetime.now(FUSO)
    return {"lida_em": agora.date().isoformat(), "lida_as": agora.strftime("%H:%M"), "provas": provas,
            "lei": {"fonte": "SIOP, Ministério do Planejamento: dados abertos do orçamento da União",
                    "pais": [x for l in leis for x in l["pais"]], "goias": [x for l in leis for x in l["goias"]]},
            "portal": {"fonte": "Portal da Transparência da União: arquivo único de emendas parlamentares", **portal}}


# --- Gravação -----------------------------------------------------------------------------------------

LEITURAS = {"painel": ("painel_goiania.json", ler_painel), "uniao": ("uniao_goias.json", ler_uniao)}


def gravar(caminho: Path, d: dict) -> None:
    """Uma linha por registro, para a mudança de cada dia aparecer no histórico do repositório."""
    def texto(x, n=0) -> str:
        if isinstance(x, dict) and n < 2:
            return "{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {texto(v, n + 1)}" for k, v in x.items()) + "\n}"
        if isinstance(x, list) and x and isinstance(x[0], dict):
            return "[\n" + ",\n".join(json.dumps(i, ensure_ascii=False) for i in x) + "\n]"
        return json.dumps(x, ensure_ascii=False)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto(d) + "\n", encoding="utf-8")


def principal(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--so", choices=list(LEITURAS))
    p.add_argument("--pasta", type=Path, default=PASTA)
    a = p.parse_args(argv)
    falhas = 0
    for nome, (arquivo, ler) in LEITURAS.items():
        if a.so and a.so != nome:
            continue
        try:
            gravar(a.pasta / arquivo, ler())
            print(f"{nome}: lido, {(a.pasta / arquivo).stat().st_size} bytes")
        except Exception as e:  # noqa: BLE001  a outra leitura não depende desta
            falhas += 1
            print(f"{nome}: FALHOU, a leitura anterior fica: {type(e).__name__}: {str(e)[:400]}", file=sys.stderr)
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(principal())
