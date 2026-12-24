"""O recorte do banco no escopo: tira o que é anterior a 2024, numa rodada própria do rastreio.

    python -m onisciente recorte                    # tira o que é anterior ao começo do escopo (2024-01)
    python -m onisciente recorte --desde 2024-01    # o mesmo, com o começo escrito
    python -m onisciente recorte --simular          # só conta, sem tirar nada

Decisão do usuário, 28/11/2026, 12:10Z (``config/decisoes_usuario.yml``, R-01): "Quero somente dados de
2024, 2025 e 2026". O banco guardava meses de 2023 (a rodada serie de 917d49c levou o intervalo a 2023-11)
e linhas anteriores que alguns motores trazem com o arquivo inteiro (as emendas desde 2014, a última página
do TCU, os anos do FNDE e do FNS de um intervalo que começava em 2023).

O critério, tabela a tabela (``REGRAS``, ``FICA`` e ``FRONTEIRA``):

* **Sai** a linha que se refere a mês, competência, exercício ou data de fato anterior ao escopo: um repasse
  de 2023, um período fiscal de 2023, uma edição do Diário Oficial de 2023, a coleta de um mês de 2023, uma
  decisão do TCU de 2022 que não é sobre Goiânia, uma emenda de exercício anterior sem pagamento em aberto.
* **Fica** o que é atributo de algo vigente no escopo ou retrato publicado no escopo: a data de abertura de
  uma empresa e a entrada de um sócio (cadastro da Receita lido em 2026), a assinatura em 2023 de um contrato
  publicado no PNCP em 2024 (a tabela é pela publicação), a competência de 2023 de um repasse pago em 2024
  (a tabela é pelo pagamento), o ano de inscrição de um resto a pagar na matriz de 2024, a lei em vigor, as
  listas de sanções e impedimentos do dia.
* **Fronteira** (fica, contada e listada até o usuário decidir; ``pendente_do_usuario`` na decisão):
  emendas de exercícios anteriores com restos a pagar pagos (o pagamento pode ter sido no escopo), convênios
  de emendas anteriores a 2024 (a fonte não dá a vigência), acórdãos do TCU de 2022 e 2023 sobre Goiânia
  (podem tratar de contrato vigente no escopo), contas irregulares de exercícios anteriores na lista do
  TCM-GO publicada agora e sanções que terminaram antes de 2024 no cadastro do dia. Se o usuário decidir
  tirar um caso, a regra passa de ``FRONTEIRA`` para ``REGRAS``.

Rastreio: a retirada é uma rodada nova, modo ``recorte_escopo``, aberta só quando há o que tirar. O
detalhe da rodada (que entra no hash dela) guarda a decisão, o começo do escopo e quantas linhas saíram de
cada tabela; o ``selar`` do fechamento marca como descartados por esta rodada os selos das linhas que
saíram. Nenhuma rodada antiga é reescrita: os selos continuam lá e a raiz de Merkle de cada rodada continua
conferindo (``python -m onisciente rastreio`` segue Íntegro). Só a API pública do rastreio é usada.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from . import escopo, partes, rastreio

MODO = "recorte_escopo"


@dataclass(frozen=True)
class Regra:
    tabela: str
    condicao: str          # SQL das linhas anteriores ao escopo; {mes} 'AAAA-MM', {ano} AAAA, {dia} 'AAAA-MM-DD'
    criterio: str
    nome: str = ""         # para a fronteira: o nome do caso

    def onde(self, desde: str) -> str:
        escopo.validar_mes(desde)
        return self.condicao.format(mes=f"'{desde}'", ano=int(desde[:4]), dia=f"'{desde}-01'")


_ANO_DA_DECISAO = "COALESCE(ano, CAST(substr(data, 1, 4) AS INTEGER))"
_EMENDA_EM_ABERTO = "((planilha = 'emendas' AND COALESCE(valor, 0) > 0) OR planilha = 'convenios')"

# O que sai. Os detalhes do PNCP vêm antes das compras e dos contratos de que dependem.
REGRAS: tuple[Regra, ...] = (
    Regra("coletas", "mes GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]*' AND mes < {mes}",
          "a coleta de um mês anterior ao escopo (as coletas sem mês, como o detalhe do PNCP e a Receita, ficam)"),
    Regra("coletas", "((mes GLOB '[0-9][0-9][0-9][0-9]-[0-9]' AND CAST(substr(mes, 1, 4) AS INTEGER) < {ano}) OR "
                     "(COALESCE(mes, '') = '' AND motor = 'siops' AND alvo GLOB 'escolha [0-9][0-9][0-9][0-9]' "
                     "AND CAST(substr(alvo, 9, 4) AS INTEGER) < {ano}))",
          "a coleta de um semestre (preços do PNCP) ou de um exercício (a escolha do SIOPS) anterior ao escopo"),
    Regra("siconfi_periodos", "exercicio < {ano}", "período fiscal (RREO, RGF, DCA) de exercício anterior"),
    Regra("siconfi_anexos", "exercicio < {ano}", "anexo de período fiscal de exercício anterior"),
    Regra("siconfi_itens", "exercicio < {ano}", "item de período fiscal de exercício anterior"),
    Regra("siconfi_entregas", "exercicio < {ano}", "entrega ao SICONFI de exercício anterior"),
    Regra("externos_periodos", "exercicio < {ano}", "bimestre do SIOPS ou do SIOPE de exercício anterior"),
    Regra("externos_itens", "exercicio < {ano}", "item do SIOPS ou do SIOPE de exercício anterior"),
    Regra("msc_meses", "mes < {mes}", "matriz de saldos contábeis de mês anterior"),
    Regra("msc_itens", "mes < {mes}", "conta da matriz de saldos de mês anterior (o ano de inscrição de um resto "
          "a pagar na matriz de 2024 é atributo e fica)"),
    Regra("diario_oficial", "mes < {mes}", "edição do Diário Oficial de mês anterior"),
    Regra("diario_oficial_mes", "mes < {mes}", "contagem mensal do Diário Oficial de mês anterior"),
    Regra("diario_oficial_dias", "mes < {mes}", "dias de edição do Diário Oficial de mês anterior"),
    Regra("repasses_fnas", "competencia < {mes}", "repasse do FNAS de competência anterior"),
    Regra("transferencias_federais", "mes < {mes}", "transferência federal de mês anterior"),
    Regra("transferencias_tesouro", "mes < {mes}", "transferência constitucional de mês anterior"),
    Regra("repasses_estado", "mes < {mes}", "cota de ICMS e IPVA de mês anterior"),
    Regra("repasses_fns", "ano < {ano}", "ordem bancária do FNS paga em ano anterior (a paga no escopo com "
          "competência anterior fica: a tabela é pelo pagamento)"),
    Regra("fns_acoes", "ano < {ano}", "ação do FNS de ano anterior"),
    Regra("fns_entidades", "ano < {ano}", "entidade que recebeu do FNS em ano anterior"),
    Regra("liberacoes_fnde", "ano < {ano}", "liberação do FNDE de ano anterior"),
    Regra("fnde_entidades", "ano < {ano}", "entidade que recebeu do FNDE em ano anterior"),
    Regra("fnde_pessoas", "ano < {ano}", "pessoa física da lista do FNDE de ano anterior"),
    Regra("repasse_dia_fns", "data < {dia}", "repasse diário do FNS de dia anterior"),
    Regra("repasse_dia_fns_dias", "data < {dia}", "dia lido do repasse diário do FNS anterior ao escopo"),
    Regra("despesa_eventos", "data < {dia}", "empenho, liquidação ou pagamento de Goiânia anterior ao escopo"),
    Regra("despesa_consultas", "dia < {dia}", "consulta ao portal da despesa de dia anterior"),
    Regra("ordens_tentativas", "dia < {dia}", "tentativa de leitura do popup de pagamento de dia anterior"),
    Regra("pncp_amparos", "compra_id IN (SELECT pncp_id FROM contratacoes_pncp WHERE mes < {mes})",
          "amparo legal de compra publicada no PNCP antes do escopo"),
    Regra("pncp_itens", "compra_id IN (SELECT pncp_id FROM contratacoes_pncp WHERE mes < {mes})",
          "item de compra publicada no PNCP antes do escopo"),
    Regra("pncp_contratos_detalhe", "contrato_id IN (SELECT pncp_id FROM contratos_pncp WHERE mes < {mes})",
          "detalhe de contrato publicado no PNCP antes do escopo"),
    Regra("pncp_termos", "contrato_id IN (SELECT pncp_id FROM contratos_pncp WHERE mes < {mes})",
          "termo aditivo de contrato publicado no PNCP antes do escopo"),
    # 03/12/2026: as tabelas do motor pncp_arquivos (procurações, pedido da titular de 01/12/2026) seguem o contrato.
    Regra("pncp_arquivos", "contrato_id IN (SELECT pncp_id FROM contratos_pncp WHERE mes < {mes})",
          "documento de contrato publicado no PNCP antes do escopo"),
    Regra("pncp_arquivos_listas", "contrato_id IN (SELECT pncp_id FROM contratos_pncp WHERE mes < {mes})",
          "lista de documentos de contrato publicado no PNCP antes do escopo"),
    # 03/12/2026: os documentos das contratações (motor pncp_compras_arquivos, lacuna L7) seguem a compra.
    Regra("pncp_compras_arquivos", "compra_id IN (SELECT pncp_id FROM contratacoes_pncp WHERE mes < {mes})",
          "documento de compra publicada no PNCP antes do escopo"),
    Regra("pncp_compras_arquivos_listas", "compra_id IN (SELECT pncp_id FROM contratacoes_pncp WHERE mes < {mes})",
          "lista de documentos de compra publicada no PNCP antes do escopo"),
    # 03/12/2026: a folha por servidor de Goiânia (motor folha_goiania, lacunas L1 e L2) segue o mês da folha.
    Regra("folha_servidores", "competencia < {mes}", "folha por servidor de Goiânia anterior ao escopo"),
    Regra("folha_planilhas", "competencia < {mes}", "planilha da folha de Goiânia anterior ao escopo"),
    Regra("pncp_cobrancas", "contrato_id IN (SELECT pncp_id FROM contratos_pncp WHERE mes < {mes})",
          "nota fiscal de contrato publicado no PNCP antes do escopo"),
    Regra("pncp_nf_itens", "contrato_id IN (SELECT pncp_id FROM contratos_pncp WHERE mes < {mes})",
          "item de nota fiscal de contrato publicado no PNCP antes do escopo"),
    # 03/12/2026 (frente M, todas as modalidades e a data exata): as datas seguem a compra e o contrato.
    Regra("pncp_contratacoes_datas", "compra_id IN (SELECT pncp_id FROM contratacoes_pncp WHERE mes < {mes})",
          "datas (publicação, propostas, instrumento) de compra publicada no PNCP antes do escopo"),
    Regra("pncp_contratos_datas", "contrato_id IN (SELECT pncp_id FROM contratos_pncp WHERE mes < {mes})",
          "data exata da publicação de contrato publicado no PNCP antes do escopo"),
    Regra("contratacoes_pncp", "mes < {mes}", "compra publicada no PNCP antes do escopo"),
    Regra("contratos_pncp", "mes < {mes}", "contrato publicado no PNCP antes do escopo (a assinatura anterior de "
          "um contrato publicado no escopo é atributo e fica)"),
    Regra("precos_referencia", "CAST(substr(semestre, 1, 4) AS INTEGER) < {ano}",
          "preço nacional de referência de semestre anterior"),
    Regra("decisoes_controle", f"{_ANO_DA_DECISAO} < {{ano}} AND NOT COALESCE(sobre_goiania, 0)",
          "decisão de tribunal de contas anterior ao escopo que não é sobre Goiânia"),
    Regra("emendas_municipio", f"ano < {{ano}} AND NOT {_EMENDA_EM_ABERTO}",
          "emenda, favorecido ou plano de exercício anterior, sem pagamento que possa ter caído no escopo"),
    Regra("transferegov_planos_especiais", "ano < {ano}", "plano de ação de emenda especial de ano anterior"),
    Regra("transferegov_registros", "ano < {ano}", "registro do Transferegov de ano anterior"),
    # Requisito 106: os indicadores de resultado dos planos (o motor já só guarda período de 2024 em diante).
    Regra("indicadores_linhas", "ano < {ano}", "linha de indicador de resultado de plano de período anterior"),
    Regra("indicadores_arquivos", "ano > 0 AND ano < {ano}", "arquivo de indicador de resultado de ano anterior"),
)

# O que fica, de propósito, com o porquê (a trava confere que toda tabela do banco está numa das listas).
FICA: dict[str, str] = {
    "cnpj_empresas": "cadastro da Receita lido no escopo: a data de abertura é atributo da empresa contratada",
    "cnpj_socios": "quadro de sócios lido no escopo: a data de entrada é atributo do sócio",
    "cnpj_historico": "bases mensais da Receita lidas no escopo",
    "cnpj_codigos": "tabelas de códigos da Receita",
    "cnpj_ausentes": "CNPJ procurado no escopo e não achado",
    "impedimentos": "lista do dia (CEPIM e inidôneos do TCU): retrato publicado no escopo",
    "sancoes": "CEIS e CNEP do dia: retrato publicado no escopo (as encerradas antes de 2024 são fronteira)",
    "contas_irregulares_tcm": "lista do TCM-GO publicada agora (as de exercício anterior são fronteira)",
    "normas": "lei federal em vigor: atributo da conferência, não período",
    "normas_municipais": "lei municipal em vigor",
    "normas_procura": "procura da lei em vigor no Diário Oficial",
    "fontes": "situação das fontes, lida no escopo",
    "fontes_federais": "situação das fontes federais, lida no escopo",
    "ipca_mensal": "índice de referência (IPCA): começa em janeiro do ano anterior ao escopo para medir a revisão "
                   "geral de 2024 contra os doze meses que a antecedem; não é dado de execução",
}

# Os casos de fronteira: ficam no banco, contados e listados, até o usuário decidir.
FRONTEIRA: tuple[Regra, ...] = (
    Regra("emendas_municipio", f"ano < {{ano}} AND {_EMENDA_EM_ABERTO}",
          "emenda de exercício anterior com restos a pagar pagos (o pagamento pode ter sido no escopo) ou convênio "
          "de emenda anterior a 2024 (a fonte não dá a vigência)", nome="emendas e convênios anteriores em aberto"),
    Regra("decisoes_controle", f"{_ANO_DA_DECISAO} < {{ano}} AND COALESCE(sobre_goiania, 0)",
          "acórdão do TCU de 2022 ou 2023 sobre Goiânia: pode tratar de contrato vigente no escopo",
          nome="acórdãos anteriores sobre Goiânia"),
    Regra("contas_irregulares_tcm", "CAST(substr(exercicio, -4) AS INTEGER) < {ano}",
          "conta de exercício anterior julgada irregular, na lista que o TCM-GO publica agora (o responsável segue "
          "na lista no escopo)", nome="contas irregulares de exercícios anteriores"),
    Regra("sancoes", "fim IS NOT NULL AND fim <> '' AND fim < {dia}",
          "sanção encerrada antes de 2024 que ainda está no cadastro do dia", nome="sanções encerradas antes"),
)

# Chaves de ``meta`` que guardam meses lidos (ou chaves com mês, ano ou semestre): perdem os anteriores.
META_DE_PERIODOS = ("tesouro_meses", "transferencias_meses", "fnas_do_arquivo", "pncp_janelas", "pncp_procura",
                    "pncp_detalhe_lidos", "pncp_procura_modalidades", "pncp_janelas_datas")
_PERIODO = re.compile(r"^(\d{4})(-\d{2}|-[12])?$")


def classificadas() -> set[str]:
    return {r.tabela for r in REGRAS} | set(FICA)


# --- Contar e tirar ------------------------------------------------------------------------------

def _tabelas(con) -> dict[str, str]:
    return partes.tabelas(con)


def _contar(con, regras, desde: str) -> dict[str, int]:
    existentes = _tabelas(con)
    saida: dict[str, int] = {}
    for r in regras:
        if r.tabela not in existentes:
            continue
        chave = r.nome or r.tabela
        try:
            n = con.execute(f'SELECT count(*) FROM "{r.tabela}" WHERE {r.onde(desde)}').fetchone()[0]
        except Exception as e:  # noqa: BLE001 (coluna que falta num banco antigo: a contagem diz)
            raise RuntimeError(f"recorte: a regra de {r.tabela} não roda neste banco: {e}") from e
        if n:
            saida[chave] = saida.get(chave, 0) + n
    return saida


def _antigo(valor: str, ano: int) -> bool:
    m = _PERIODO.match(valor)
    return bool(m) and int(m.group(1)) < ano


def _filtrar(valor, desde: str):
    """Tira de uma lista (ou de um dicionário de listas) os meses, anos e semestres anteriores ao escopo, e as
    chaves de lido que terminam num deles (``itens 1 2023-05``, ``preco 10 2023-2``)."""
    ano = int(desde[:4])
    if isinstance(valor, dict):
        if isinstance(valor.get("meses"), list):
            meses = [m for m in valor["meses"] if not (isinstance(m, str) and m < desde and _PERIODO.match(m))]
            return {**valor, "meses": meses} if meses else None
        return {k: _filtrar(v, desde) for k, v in valor.items()}
    if isinstance(valor, list):
        saida = []
        for x in valor:
            if isinstance(x, str) and any(_antigo(tok, ano) or (len(tok) == 7 and _PERIODO.match(tok) and tok < desde)
                                          for tok in x.split()):
                continue
            y = _filtrar(x, desde) if isinstance(x, (dict, list)) else x
            if y is not None:
                saida.append(y)
        return saida
    return valor


def _meta_novo(con, desde: str) -> dict[str, str]:
    """As chaves de ``meta`` que mudam com o recorte (só as que mudam)."""
    meta = dict(con.execute("SELECT chave, valor FROM meta")) if "meta" in _tabelas(con) else {}
    novo: dict[str, str] = {}
    intervalo = meta.get("intervalo") or ""
    if " a " in intervalo:
        a, b = (x.strip() for x in intervalo.split(" a ", 1))
        if a < desde:
            novo["intervalo"] = f"{desde} a {max(b, desde)}"
    for chave in META_DE_PERIODOS:
        if not meta.get(chave):
            continue
        try:
            antes = json.loads(meta[chave])
        except ValueError:
            continue
        depois = _filtrar(antes, desde)
        if depois != antes:
            novo[chave] = json.dumps(depois, ensure_ascii=False)
    return novo


def contar(con, desde: str | None = None) -> dict:
    """O que o recorte tiraria (``sai``), o que fica como fronteira e as chaves de ``meta`` que mudariam."""
    desde = escopo.validar_mes(desde or escopo.inicio())
    sai = _contar(con, REGRAS, desde)
    return {"desde": desde, "sai": sai, "total": sum(sai.values()), "fronteira": _contar(con, FRONTEIRA, desde),
            "meta": sorted(_meta_novo(con, desde))}


def auditar(caminho, desde: str | None = None) -> dict:
    """Para a trava: o que o banco ainda guarda de antes do escopo (sem gravar nada)."""
    con = partes.conectar_leitura(caminho)
    try:
        c = contar(con, desde)
        c["sem_regra"] = sorted(t for t in _tabelas(con)
                                if t not in classificadas() and t != "meta" and not t.startswith(rastreio.PREFIXO))
        return c
    finally:
        con.close()


def _conferir_desde(desde: str | None) -> str:
    comeco = escopo.inicio()
    desde = escopo.validar_mes(desde or comeco)
    if desde != comeco:
        raise ValueError(f"o recorte é no começo do escopo ({comeco}), pela decisão do usuário de 28/11/2026 "
                         f"(\"{escopo.TEXTO_DA_DECISAO}\"); {desde} tiraria {'dado do escopo' if desde > comeco else 'menos que o escopo pede'}")
    return desde


def recortar(caminho, desde: str | None = None, *, simular: bool = False) -> dict:
    """Tira do banco (e das partes) o que é anterior ao escopo, numa rodada ``recorte_escopo`` do rastreio.

    Sem nada a tirar, não abre rodada nem grava. Devolve as contagens e, quando tirou, o id e o hash da rodada."""
    from . import historico
    desde = _conferir_desde(desde)
    caminho = Path(caminho)
    con = partes.conectar_leitura(caminho)
    try:
        previa = contar(con, desde)
    finally:
        con.close()
    if simular or not (previa["total"] or previa["meta"]):
        return {**previa, "rodada": None, "simulado": simular}
    banco = historico.Banco.abrir(caminho)
    con = banco.con
    try:
        c = contar(con, desde)                      # depois das migrações da abertura
        detalhe = {"decisao": f"{escopo.DECISAO} (28/11/2026): {escopo.TEXTO_DA_DECISAO}", "desde": desde,
                   "sai": c["sai"], "total": c["total"], "fronteira_fica": c["fronteira"], "meta": c["meta"]}
        rid = rastreio.abrir_rodada(con, (), MODO, detalhe=detalhe)
        existentes = _tabelas(con)
        tiradas: dict[str, int] = {}
        for r in REGRAS:
            if r.tabela in existentes:
                n = con.execute(f'DELETE FROM "{r.tabela}" WHERE {r.onde(desde)}').rowcount
                if n:
                    tiradas[r.tabela] = tiradas.get(r.tabela, 0) + n
        for chave, valor in _meta_novo(con, desde).items():
            con.execute("INSERT OR REPLACE INTO meta (chave, valor) VALUES (?, ?)", (chave, valor))
        con.commit()
        fechada = rastreio.fechar_rodada(con, rid)
        if tiradas != c["sai"]:
            raise RuntimeError(f"recorte: contou {c['sai']} e tirou {tiradas}")
    except Exception:
        con.rollback()
        con.close()
        raise
    banco.fechar()                                   # .gz da despesa, VACUUM das partes e do rastreio
    return {**c, "rodada": rid, "hash": fechada["hash"], "simulado": False}


# --- Linha de comando ----------------------------------------------------------------------------

def cmd(args: argparse.Namespace) -> int:
    from . import historico
    caminho = Path(args.banco) if args.banco else historico.BANCO
    if not caminho.exists():
        print(f"Banco não encontrado: {caminho}", file=sys.stderr)
        return 1
    try:
        r = recortar(caminho, args.desde, simular=args.simular)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0
    verbo = "sairiam" if r.get("simulado") else "saíram"
    print(f"Escopo desde {r['desde']} (decisão {escopo.DECISAO}, 28/11/2026: \"{escopo.TEXTO_DA_DECISAO}\").")
    if not r["total"] and not r["meta"]:
        print("Nada anterior ao escopo no banco.")
    for t, n in sorted(r["sai"].items()):
        print(f"  {t}: {n} linha(s) {verbo}")
    if r["meta"]:
        print(f"  meta: {', '.join(r['meta'])} {'mudariam' if r.get('simulado') else 'mudaram'}")
    if r["fronteira"]:
        print("Fronteira (fica no banco até o usuário decidir):")
        for nome, n in sorted(r["fronteira"].items()):
            print(f"  {nome}: {n}")
    if r.get("rodada"):
        print(f"Rodada {r['rodada']} do rastreio ({MODO}), hash {r['hash']}. Confira: python -m onisciente rastreio")
    return 0
