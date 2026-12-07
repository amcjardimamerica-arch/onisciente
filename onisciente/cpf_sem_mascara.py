"""Nenhum CPF mascarado em nenhum item do sistema (decisão do usuário de 03/12/2026, 15:32Z, P-02).

O CPF é dado essencial de fiscalização e de funcionamento do sistema: é ele que individualiza a pessoa que
contrata com o dinheiro público e impede que um homônimo responda no lugar dela. Este módulo só lê e serve
às travas e ao relatório do que falta:

* ``inventario``: cada máscara de CPF guardada nos bancos (``dados/onisciente``), por tabela e coluna, e se
  ela está registrada como publicada assim pela própria fonte (``config/cpf_incompleto_da_fonte.yml``). O que
  não estiver registrado é máscara do sistema, e a trava falha.
* ``completaveis``: quantos CPFs que a fonte publicou mascarados outra fonte publica inteiros, para a mesma
  pessoa (o mesmo nome e os mesmos seis dígitos do meio). É a fonte que publica inteiro, já dentro do banco.
* ``nos_publicados``: as máscaras de CPF nas páginas e relatórios publicados para as quais o sistema já tem o
  CPF inteiro da mesma pessoa (o nome ao lado e os seis do meio iguais). Essas são máscara do sistema.
* ``relatorio``: o retrato acima, gravado em ``relatorios/onisciente/cpf_incompleto_da_fonte.json`` e ``.md``.

A máscara da fonte não é corrigida aqui: fica como veio (P-01) e é contada como dado incompleto da fonte.
"""

from __future__ import annotations

import gzip
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from . import RAIZ

DADOS = RAIZ / "dados" / "onisciente"
REGISTRO = RAIZ / "config" / "cpf_incompleto_da_fonte.yml"
# O que está publicado: o site (docs) e os relatórios. A sondagem guarda a resposta da fonte como veio.
PUBLICADOS = ("docs", "relatorios")
FORA_DOS_PUBLICADOS = ("relatorios/onisciente/sondagem",)

# As formas em que um CPF aparece mascarado. Só o CPF: a inscrição de IPTU (***.038.0071.****), o negrito de
# texto (**Por favor) e o DDD omitido ((***)) não casam.
MASCARA = re.compile(
    r"\*{3}\.\d{3}\.\d{3}-\*{2}"           # ***.123.456-**  Portal da Transparência, PNCP, Diário Oficial
    r"|\*{3}\d{6}\*{2}(?!\*)"              # ***123456**     quadro de sócios da Receita
    r"|\*{3}\d{5}\*{3}"                    # ***12345***     razão social do MEI na Receita
    r"|\d{2,3}\*{3}\.\*{3}-\*{2,3}"        # 07***.***-***   lista de contas irregulares do TCM-GO
    r"|\[CPF-SUPRIMIDO\]")                 # a supressão da leitura antiga do Diário Oficial
_CPF_INTEIRO = re.compile(r"(?<![\d*])(\d{3})\.?(\d{3})\.?(\d{3})-?(\d{2})(?![\d*])")
# Colunas que guardam o documento de quem recebe, com a coluna do nome ao lado.
DOCUMENTO_E_NOME = {
    "contratos_pncp": ("fornecedor_ni", "fornecedor"),
    "pncp_itens": ("fornecedor_ni", "fornecedor"),
    "despesa_eventos": ("documento", "credor"),
    "sancoes": ("cnpj_cpf", "nome"),
    "impedimentos": ("cnpj_cpf", "nome"),
    "fns_entidades": ("cpf_cnpj", "nome"),
}
FONTE_DO_INTEIRO = {"contratos_pncp": "PNCP", "pncp_itens": "PNCP", "despesa_eventos": "despesa de Goiânia",
                    "sancoes": "sanções da CGU", "impedimentos": "impedimentos", "fns_entidades": "FNS"}
# Onde a fonte publicou o CPF mascarado, com o nome ao lado (o retrato para completar pelo cruzamento).
MASCARADO_E_NOME = {
    "cnpj_socios": (("cpf_cnpj", "nome"), ("representante_cpf", "representante")),
}


def cpf_valido(d: str) -> bool:
    if len(d) != 11 or not d.isdigit() or len(set(d)) == 1:
        return False
    for n in (9, 10):
        dv = sum(int(x) * p for x, p in zip(d[:n], range(n + 1, 1, -1))) * 10 % 11
        if int(d[n]) != (0 if dv == 10 else dv):
            return False
    return True


def miolo(mascara: str) -> str:
    """Os dígitos que a máscara deixou à vista (os seis do meio, ou os dois primeiros no TCM-GO)."""
    return re.sub(r"\D", "", mascara or "")


def _norm(nome) -> str:
    s = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode().upper()
    s = re.sub(r"[\d*.\-/()]", " ", s)
    return " ".join(s.split())


def registro() -> dict:
    return yaml.safe_load(REGISTRO.read_text(encoding="utf-8")) or {}


def _registradas() -> set[tuple[str, str]]:
    return {(f["tabela"], f["coluna"]) for f in registro().get("no_banco", [])}


# --- Ler os bancos ------------------------------------------------------------------------------------

def _bancos(pasta: Path):
    for db in sorted(pasta.glob("*.db")):
        if db.name == "rastreio.db":       # guarda hashes, não dado da fonte
            continue
        yield db


def _linhas(pasta: Path):
    """(tabela, coluna, valor) de cada texto dos bancos e da despesa comprimida."""
    for db in _bancos(pasta):
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            tabelas = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            for t in tabelas:
                colunas = [r[1] for r in con.execute(f'PRAGMA table_info("{t}")')]
                for linha in con.execute(f'SELECT * FROM "{t}"'):
                    for c, v in zip(colunas, linha):
                        if isinstance(v, str):
                            yield db.name, t, c, v, dict(zip(colunas, linha))
        finally:
            con.close()
    for arq in sorted((pasta / "despesa").glob("*.jsonl.gz")) if (pasta / "despesa").is_dir() else []:
        tabela = arq.name.rsplit("_", 1)[0]
        with gzip.open(arq, "rt", encoding="utf-8") as f:
            colunas = json.loads(f.readline())["colunas"]
            for bruta in f:
                valores = json.loads(bruta)
                linha = dict(zip(colunas, valores if isinstance(valores, list) else valores.values()))
                for c, v in linha.items():
                    if isinstance(v, str):
                        yield arq.name, tabela, c, v, linha


def inventario(pasta: Path = DADOS) -> dict[tuple[str, str], dict]:
    """(tabela, coluna) -> linhas com CPF mascarado, um exemplo e se a máscara é da fonte (registrada)."""
    registradas = _registradas()
    saida: dict[tuple[str, str], dict] = {}
    for _arq, t, c, v, _linha in _linhas(pasta):
        if "*" not in v and "SUPRIMIDO" not in v:
            continue
        m = MASCARA.search(v)
        if not m:
            continue
        item = saida.setdefault((t, c), {"linhas": 0, "exemplo": m.group(0), "da_fonte": (t, c) in registradas})
        item["linhas"] += 1
    return saida


def do_sistema(pasta: Path = DADOS) -> dict[tuple[str, str], int]:
    """As máscaras de CPF dos bancos que nenhuma fonte registrada publica assim: máscara do sistema."""
    return {k: v["linhas"] for k, v in inventario(pasta).items() if not v["da_fonte"]}


# --- O CPF inteiro que o banco já tem ------------------------------------------------------------------

def cpfs_inteiros(pasta: Path = DADOS) -> dict[tuple[str, str], set[str]]:
    """(seis do meio, nome normalizado) -> CPFs inteiros publicados por alguma fonte para essa pessoa."""
    saida: dict[tuple[str, str], set[str]] = defaultdict(set)
    for _arq, t, c, v, linha in _linhas(pasta):
        par = DOCUMENTO_E_NOME.get(t)
        if not par or c != par[0]:
            continue
        d = re.sub(r"\D", "", v)
        if len(d) == 14 and d.startswith("000") and cpf_valido(d[3:]):
            d = d[3:]
        if cpf_valido(d):
            nome = _norm(linha.get(par[1]))
            if nome:
                saida[(d[3:9], nome)].add(d)
    return saida


def completaveis(pasta: Path = DADOS, inteiros: dict | None = None) -> dict[str, dict]:
    """Para cada coluna mascarada pela fonte (com nome ao lado): quantas pessoas, e quantas já têm o CPF
    inteiro publicado por outra fonte (o mesmo nome e os mesmos seis do meio, um só CPF)."""
    inteiros = cpfs_inteiros(pasta) if inteiros is None else inteiros
    pessoas: dict[str, set] = defaultdict(set)
    achadas: dict[str, set] = defaultdict(set)
    for _arq, t, c, v, linha in _linhas(pasta):
        for col_doc, col_nome in MASCARADO_E_NOME.get(t, ()):
            if c != col_doc:
                continue
            m = MASCARA.search(v)
            meio = miolo(m.group(0)) if m else ""
            nome = _norm(linha.get(col_nome))
            if len(meio) != 6 or not nome or meio == "000000":
                continue
            chave = f"{t}.{c}"
            pessoas[chave].add((meio, nome))
            if len(inteiros.get((meio, nome), ())) == 1:
                achadas[chave].add((meio, nome))
    return {k: {"pessoas": len(v), "com_cpf_inteiro_em_outra_fonte": len(achadas[k])} for k, v in pessoas.items()}


def inteiros_do_banco(con) -> dict[tuple[str, str], dict[str, set[str]]]:
    """Como ``cpfs_inteiros``, numa conexão aberta (a das conferências): (seis do meio, nome) -> CPF -> fontes."""
    saida: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for t, (dc, nc) in DOCUMENTO_E_NOME.items():
        try:
            linhas = con.execute(f'SELECT "{dc}", "{nc}" FROM "{t}"').fetchall()
        except sqlite3.Error:
            continue
        for doc, nome in linhas:
            d = re.sub(r"\D", "", str(doc or ""))
            if len(d) == 14 and d.startswith("000") and cpf_valido(d[3:]):
                d = d[3:]
            n = _norm(nome)
            if cpf_valido(d) and n:
                saida[(d[3:9], n)][d].add(FONTE_DO_INTEIRO.get(t, t))
    return saida


def completar(nome, doc, inteiros) -> tuple[str, str] | None:
    """O CPF inteiro da pessoa que a fonte publicou mascarada (o mesmo nome e os mesmos seis do meio, um só CPF
    no banco) e as fontes que o publicam inteiro. Nada quando o documento já é inteiro, é CNPJ ou não casa."""
    m = MASCARA.search(str(doc or ""))
    meio = miolo(m.group(0)) if m else ""
    if len(meio) != 6 or meio == "000000":
        return None
    achados = inteiros.get((meio, _norm(nome))) or {}
    if len(achados) != 1:
        return None
    cpf, fontes = next(iter(achados.items()))
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}", ", ".join(sorted(fontes))


def mostrar(nome, doc, inteiros) -> str:
    """O documento para a tela e o parecer: o CPF inteiro quando outra fonte o publica (com a fonte e a forma
    em que a primeira fonte o publicou), senão o documento como a fonte publicou."""
    c = completar(nome, doc, inteiros)
    return f"{c[0]}, CPF inteiro em {c[1]}, a Receita publica {doc}" if c else str(doc or "")


# --- O que está publicado ----------------------------------------------------------------------------

def _arquivos_publicados(raiz: Path):
    for base in PUBLICADOS:
        for p in sorted((raiz / base).rglob("*")):
            rel = p.relative_to(raiz).as_posix()
            if p.is_file() and p.suffix in (".html", ".json", ".md", ".txt", ".csv", ".js") \
                    and not rel.startswith(FORA_DOS_PUBLICADOS):
                yield rel, p


def nos_publicados(raiz: Path = RAIZ, inteiros: dict | None = None) -> list[dict]:
    """As máscaras nos publicados cuja pessoa o sistema já tem com o CPF inteiro (o nome logo antes da
    máscara e os seis do meio batem com um CPF inteiro do banco). E toda supressão [CPF-SUPRIMIDO]."""
    inteiros = cpfs_inteiros(raiz / "dados" / "onisciente") if inteiros is None else inteiros
    por_meio: dict[str, list[str]] = defaultdict(list)
    for meio, nome in inteiros:
        por_meio[meio].append(nome)
    achados = []
    for rel, p in _arquivos_publicados(raiz):
        texto = p.read_text(encoding="utf-8", errors="ignore")
        if "*" not in texto and "SUPRIMIDO" not in texto:
            continue
        for m in MASCARA.finditer(texto):
            if m.group(0) == "[CPF-SUPRIMIDO]":
                achados.append({"arquivo": rel, "mascara": m.group(0), "nome": ""})
                continue
            meio = miolo(m.group(0))
            if len(meio) != 6 or meio not in por_meio:
                continue
            bruto = texto[max(0, m.start() - 120):m.start()]
            # O CPF inteiro já está logo antes (a tela mostra o inteiro e diz como a fonte o publicou).
            if any(g[1] + g[2] == meio for g in _CPF_INTEIRO.findall(bruto)):
                continue
            antes = _norm(bruto)
            for nome in por_meio[meio]:
                if nome and antes.endswith(nome) or (nome and f" {nome} " in f" {antes} "):
                    achados.append({"arquivo": rel, "mascara": m.group(0), "nome": nome})
                    break
    return achados


# --- O relatório ---------------------------------------------------------------------------------------

def relatorio(raiz: Path = RAIZ, gravar: bool = True) -> dict:
    pasta = raiz / "dados" / "onisciente"
    inv = inventario(pasta)
    inteiros = cpfs_inteiros(pasta)
    reg = {(f["tabela"], f["coluna"]): f for f in registro().get("no_banco", [])}
    dados = {
        "decisao": "P-02 (config/decisoes_usuario.yml)",
        "mascarado_pelo_sistema": [{"tabela": t, "coluna": c, "linhas": v["linhas"]}
                                   for (t, c), v in sorted(inv.items()) if not v["da_fonte"]],
        "incompleto_da_fonte": [
            {"tabela": t, "coluna": c, "linhas": v["linhas"], "exemplo_da_forma": v["exemplo"],
             "fonte": reg[(t, c)]["fonte"], "fonte_que_publica_inteiro": reg[(t, c)]["fonte_que_publica_inteiro"]}
            for (t, c), v in sorted(inv.items()) if v["da_fonte"]],
        "completaveis_pelo_cruzamento": completaveis(pasta, inteiros),
        "publicados_com_mascara_do_sistema": len(nos_publicados(raiz, inteiros)),
    }
    if gravar:
        saida = raiz / "relatorios" / "onisciente"
        (saida / "cpf_incompleto_da_fonte.json").write_text(
            json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (saida / "cpf_incompleto_da_fonte.md").write_text(_md(dados), encoding="utf-8")
    return dados


def _md(d: dict) -> str:
    linhas = ["# CPF: o que a fonte publica incompleto (decisão P-02)", "",
              "Nenhum CPF é mascarado pelo sistema. O que segue é o que a própria fonte publica mascarado, e onde "
              "buscar o CPF inteiro.", ""]
    if d["mascarado_pelo_sistema"]:
        linhas += ["## Ainda mascarado pelo sistema (a reler da fonte)", ""]
        linhas += [f"- {x['tabela']}.{x['coluna']}: {x['linhas']} linha(s)" for x in d["mascarado_pelo_sistema"]]
        linhas.append("")
    linhas += ["## Incompleto na fonte", ""]
    for x in d["incompleto_da_fonte"]:
        linhas.append(f"- **{x['tabela']}.{x['coluna']}**: {x['linhas']} linha(s), forma {x['exemplo_da_forma']}. "
                      f"Fonte: {x['fonte']}. Publica inteiro: {'; '.join(x['fonte_que_publica_inteiro'])}.")
    linhas += ["", "## Completáveis pelo cruzamento com outra fonte do banco", ""]
    for k, v in d["completaveis_pelo_cruzamento"].items():
        linhas.append(f"- {k}: {v['com_cpf_inteiro_em_outra_fonte']} de {v['pessoas']} pessoas")
    linhas += ["", f"Páginas e relatórios publicados com máscara do sistema: {d['publicados_com_mascara_do_sistema']}.",
               ""]
    return "\n".join(linhas)


def main() -> int:
    d = relatorio()
    print(json.dumps({"mascarado_pelo_sistema": d["mascarado_pelo_sistema"],
                      "completaveis": d["completaveis_pelo_cruzamento"],
                      "publicados_com_mascara_do_sistema": d["publicados_com_mascara_do_sistema"]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
