"""Motor da folha de pagamento por servidor de Goiânia (portal de pessoal da Prefeitura, sistema da BSIT).

Pedido do usuário de 03/12/2026 ("Quero o relatório do que falta fazer aqui para buscar os dados que ainda não
tem" e, sobre a ordem das lacunas, "Seguir a ordem toda"): a lacuna L1 é a folha por servidor e a L2 o jeton dos
conselheiros. A Prefeitura publica as duas no portal de pessoal
(``http://goiania.bsit-br.com.br/portal/employee-transparency-simplified.jsf``; o endereço com https tem o
certificado vencido, e o portal só responde por http). O botão "Gerar XLS" do formulário devolve a planilha da
consulta inteira: todos os servidores de um órgão num mês, com matrícula, nome, data de admissão e de
exoneração, cargo, local de trabalho, folha (mensal, 13º, férias, diferença, rescisão), tipo de admissão (JETON é
um deles), carga horária, salário, proventos, descontos e líquido. Com o tipo de folha em branco, vêm todas as
folhas do mês. O portal guarda desde janeiro de 2024 (conferido pela sondagem g_folha6 em 03/12/2026).

Para cada mês do escopo (decisão do usuário de 28/11/2026, R-01: "Quero somente dados de 2024, 2025 e 2026")
e cada órgão da lista do próprio formulário:

1. ``GET`` da página (abre a sessão e traz o ViewState do JSF e a lista de órgãos);
2. ``POST`` do formulário com o órgão, o mês (MM/AAAA) e o botão ``generateSummaryXLS``;
3. a planilha (.xls do Excel antigo) é lida por ``onisciente.xls_biff`` e cada linha vai para
   ``folha_servidores`` como a fonte publica (P-01 e P-02: nada mascarado; a fonte não publica CPF nesta
   planilha). A prova é o par endereço e SHA-256 da planilha, em ``folha_planilhas`` e em ``coletas``.

O motor continua de onde parou: a planilha de um mês já lida não é pedida de novo, salvo os dois meses mais
recentes, que a Prefeitura ainda pode completar. Resposta que não é planilha (a página de volta, um erro) é falha
de leitura, refeita na rodada seguinte; nunca é lida como "órgão sem folha".
"""

from __future__ import annotations

import hashlib
import html
import re
from datetime import date, datetime, timezone

from .. import xls_biff

MOTOR = "folha_goiania"
TEMPO = 150                     # minutos por rodada; o resto fica para a rodada seguinte
PORTAL = "http://goiania.bsit-br.com.br/portal/employee-transparency-simplified.jsf"
OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
RELER_MESES = 2                 # os meses mais recentes são lidos de novo a cada rodada

LIDA = "lida"
VAZIA = "vazia"                 # a planilha veio, só com o cabeçalho: o órgão não teve folha no mês
FALHA = "falha_leitura"

COLUNAS = {                     # cabeçalho da planilha -> coluna do banco
    "Matrícula": "matricula", "Nome": "nome", "Data de Admissão": "admissao",
    "Data de Exoneração/Inativação": "exoneracao", "Cargo": "cargo", "Local de Trabalho": "lotacao",
    "Folha": "folha", "Tipo de Admissão": "tipo_admissao", "Carga Horária": "carga_horaria",
    "Valor Salário": "salario", "Valor Proventos": "proventos", "Valor Descontos": "descontos",
    "Valor Liquido": "liquido",
}
VALORES = ("salario", "proventos", "descontos", "liquido")
DATAS = ("admissao", "exoneracao")

ESQUEMA = """
CREATE TABLE IF NOT EXISTS folha_servidores (competencia TEXT, orgao_id TEXT, linha INTEGER, matricula TEXT,
    nome TEXT, admissao TEXT, exoneracao TEXT, cargo TEXT, lotacao TEXT, folha TEXT, tipo_admissao TEXT,
    carga_horaria TEXT, salario REAL, proventos REAL, descontos REAL, liquido REAL,
    PRIMARY KEY (competencia, orgao_id, linha));
CREATE TABLE IF NOT EXISTS folha_planilhas (competencia TEXT, orgao_id TEXT, orgao TEXT, url TEXT, http INTEGER,
    bytes INTEGER, sha256 TEXT, linhas INTEGER, situacao TEXT, erro TEXT, quando TEXT,
    PRIMARY KEY (competencia, orgao_id));
"""
# No --somar, só as coletas que falharam saem: as planilhas lidas ficam (o motor continua de onde parou).
TABELAS_DO_MOTOR = [("coletas", f"motor = '{MOTOR}' AND ok = 0")]


class PlanilhaDaFolhaInvalida(ValueError):
    pass


def valor(texto) -> float | None:
    """"R$ 5.306,26" -> 5306.26 (o portal escreve o real com espaço inseparável)."""
    if isinstance(texto, (int, float)):
        return float(texto)
    t = re.sub(r"[^\d,.-]", "", str(texto or ""))
    if not t:
        return None
    return float(t.replace(".", "").replace(",", "."))


def data_iso(texto) -> str:
    m = re.fullmatch(r"\s*(\d{2})/(\d{2})/(\d{4})\s*", str(texto or ""))
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else str(texto or "").strip()


def linhas_da_planilha(dados: bytes) -> list[dict]:
    """As linhas da planilha "Gerar XLS", com as colunas do banco. Levanta ``PlanilhaDaFolhaInvalida`` se o
    arquivo não for a planilha esperada (o cabeçalho tem de trazer, ao menos, matrícula, nome e proventos)."""
    if not dados.startswith(OLE2):
        raise PlanilhaDaFolhaInvalida("a resposta não é uma planilha .xls")
    folhas = xls_biff.ler(dados)
    if not folhas:
        raise PlanilhaDaFolhaInvalida("planilha sem folhas")
    tabela = next(iter(folhas.values()))
    if not tabela:
        # Mês sem folha vem com o cabeçalho e nenhuma linha; uma folha em branco, sem nem o cabeçalho, é resposta
        # malformada: vira falha para nova tentativa e não apaga o que o mês já tem no banco.
        raise PlanilhaDaFolhaInvalida("planilha em branco, sem o cabeçalho da folha")
    cab = [str(c).strip() for c in tabela[0]]
    if not {"Matrícula", "Nome", "Valor Proventos"} <= set(cab):
        raise PlanilhaDaFolhaInvalida(f"cabeçalho inesperado: {cab[:6]}")
    indice = {COLUNAS[c]: i for i, c in enumerate(cab) if c in COLUNAS}
    saida = []
    for bruta in tabela[1:]:
        if not any(str(c).strip() for c in bruta):
            continue
        linha = {}
        for coluna, i in indice.items():
            v = bruta[i] if i < len(bruta) else ""
            if coluna in VALORES:
                linha[coluna] = valor(v)
            elif coluna in DATAS:
                linha[coluna] = data_iso(v)
            elif isinstance(v, float) and v.is_integer():
                linha[coluna] = str(int(v))
            else:
                linha[coluna] = str(v).strip()
        saida.append(linha)
    return saida


def orgaos_do_formulario(pagina: str) -> dict[str, str]:
    """A lista de órgãos do próprio formulário (valor -> nome), sem o "SELECIONE"."""
    m = re.search(r'<select[^>]*name="employeeSearchForm:institutions"[^>]*>(.*?)</select>', pagina, re.S)
    if not m:
        return {}
    return {v: html.unescape(n).strip() for v, n in re.findall(r'<option value="([^"]+)"[^>]*>([^<]*)', m.group(1))}


def view_state(pagina: str) -> str:
    m = re.search(r'name="javax\.faces\.ViewState"[^>]*value="([^"]*)"', pagina) or re.search(
        r'value="([^"]*)"[^>]*name="javax\.faces\.ViewState"', pagina)
    return html.unescape(m.group(1)) if m else "j_id1"


def formulario(orgao: str, mes: str, estado: str) -> dict:
    """O envio do botão Gerar XLS: órgão, mês (MM/AAAA) e todas as folhas (tipo em branco)."""
    ano, mm = mes.split("-")
    return {"employeeSearchForm": "employeeSearchForm", "employeeSearchForm:institutions": orgao,
            "employeeSearchForm:reference": f"{mm}/{ano}", "employeeSearchForm:registration": "",
            "employeeSearchForm:payrollTypeId": "", "employeeSearchForm:name": "",
            "employeeSearchForm:position": "", "employeeSearchForm:admissionType": "",
            "employeeSearchForm:generateFile": "false", "javax.faces.ViewState": estado,
            "employeeSearchForm:generateSummaryXLS": "employeeSearchForm:generateSummaryXLS"}


def meses_a_ler(meses: list[str], hoje: date) -> list[str]:
    """Os meses do escopo até o mês corrente, do mais recente ao mais antigo."""
    from .. import escopo
    atual = f"{hoje.year:04d}-{hoje.month:02d}"
    return sorted((m for m in meses if escopo.inicio() <= m <= atual), reverse=True)


def _recentes(hoje: date) -> set[str]:
    a, m = hoje.year, hoje.month
    saida = set()
    for _ in range(RELER_MESES):
        saida.add(f"{a:04d}-{m:02d}")
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    return saida


def motor(ctx) -> dict:
    """Lê a folha por servidor de cada órgão e mês. Devolve o resumo (lidas, vazias, falhas, linhas)."""
    from .goiania_transweb import sessao_de_cookies
    con = ctx.banco.con
    resumo = {"lidas": 0, "vazias": 0, "falhas": 0, "linhas": 0, "ja_lidas": 0}
    feitas = {(c, o) for c, o in con.execute(
        "SELECT competencia, orgao_id FROM folha_planilhas WHERE situacao IN (?, ?)", (LIDA, VAZIA))}
    recentes = _recentes(ctx.hoje)
    with sessao_de_cookies():
        estado, orgaos = _abrir(ctx)
        if not orgaos:
            raise RuntimeError("o portal de pessoal não trouxe a lista de órgãos: folha por servidor não lida")
        for mes in meses_a_ler(ctx.meses, ctx.hoje):
            for orgao, nome in orgaos.items():
                if (mes, orgao) in feitas and mes not in recentes:
                    resumo["ja_lidas"] += 1
                    continue
                lida = ctx.ler(MOTOR, f"{orgao}:{mes}", PORTAL, mes=mes, tempo=180,
                               formulario=formulario(orgao, mes, estado))
                if lida.ok and not lida.conteudo.startswith(OLE2) and "não tentado" not in (lida.erro or ""):
                    estado, _ = _abrir(ctx)          # sessão vencida: abre de novo e pede outra vez
                    lida = ctx.ler(MOTOR, f"{orgao}:{mes}", PORTAL, mes=mes, tempo=180,
                                   formulario=formulario(orgao, mes, estado))
                _guardar(ctx, mes, orgao, nome, lida, resumo)
                if (lida.erro or "").startswith("não tentado: tempo"):
                    return resumo
    return resumo


def _abrir(ctx) -> tuple[str, dict[str, str]]:
    pagina = ctx.ler(MOTOR, "pagina", PORTAL, tempo=60)
    if not pagina.ok:
        return "j_id1", {}
    texto = pagina.conteudo.decode("utf-8", "replace")
    return view_state(texto), orgaos_do_formulario(texto)


def _guardar(ctx, mes: str, orgao: str, nome: str, lida, resumo: dict) -> None:
    con = ctx.banco.con
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sha = hashlib.sha256(lida.conteudo or b"").hexdigest() if lida.ok else ""
    base = {"competencia": mes, "orgao_id": orgao, "orgao": nome, "url": PORTAL, "http": lida.http,
            "bytes": len(lida.conteudo or b""), "sha256": sha, "quando": agora}
    if not lida.ok:
        resumo["falhas"] += 1
        ctx.banco.inserir("folha_planilhas", {**base, "linhas": 0, "situacao": FALHA, "erro": lida.erro or ""})
        return
    try:
        linhas = linhas_da_planilha(lida.conteudo)
    except (PlanilhaDaFolhaInvalida, xls_biff.PlanilhaInvalida, ValueError, IndexError) as e:
        resumo["falhas"] += 1
        from .goiania_transweb import anotar_coleta
        anotar_coleta(con, PORTAL, f"a resposta não é a planilha da folha: {e}", motor=MOTOR)
        ctx.banco.inserir("folha_planilhas", {**base, "linhas": 0, "situacao": FALHA, "erro": str(e)[:300]})
        return
    con.execute("DELETE FROM folha_servidores WHERE competencia = ? AND orgao_id = ?", (mes, orgao))
    con.executemany(
        "INSERT INTO folha_servidores (competencia, orgao_id, linha, matricula, nome, admissao, exoneracao, cargo, "
        "lotacao, folha, tipo_admissao, carga_horaria, salario, proventos, descontos, liquido) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(mes, orgao, i, r.get("matricula"), r.get("nome"), r.get("admissao"), r.get("exoneracao"), r.get("cargo"),
          r.get("lotacao"), r.get("folha"), r.get("tipo_admissao"), r.get("carga_horaria"), r.get("salario"),
          r.get("proventos"), r.get("descontos"), r.get("liquido")) for i, r in enumerate(linhas, 1)])
    situacao = LIDA if linhas else VAZIA
    resumo["lidas" if linhas else "vazias"] += 1
    resumo["linhas"] += len(linhas)
    ctx.banco.inserir("folha_planilhas", {**base, "linhas": len(linhas), "situacao": situacao, "erro": ""})
    con.commit()
