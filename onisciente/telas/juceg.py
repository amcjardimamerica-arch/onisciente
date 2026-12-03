"""Os dados da tela JUCEG e procurações (juceg.html): o cruzamento das empresas com o CPF dos sócios e o que só
a Junta Comercial confirma.

Pedido da titular de 03/12/2026: "Considere colocar as novas etapas de cruzamento de dados com juceg e CPF de
empresas para validar". A tela junta o que o Onisciente já valida de graça (o quadro de sócios da Receita, com o
CPF que ela publica, e quem assina o contrato no PNCP) com o que só a certidão da JUCEG mostra (a procuração
arquivada, a entrada e a saída de sócios). Cada empresa da lista vem com o motivo e a certidão que responde.

A lista leva só a empresa (razão social e CNPJ) e o motivo, nunca o nome de pessoa: os nomes ficam na tela dos
grupos, publicada com o aval da titular. Nada aqui é pago nem pedido: a certidão é do titular pedir, se quiser.
"""

from __future__ import annotations

import re
from collections import Counter

# A tabela de preços DARE 2026 da JUCEG (pesquisa de 03/12/2026, relatorios/onisciente/procuracoes_viabilidade.md).
CERTIDOES = (
    {"nome": "Simplificada", "traz": "Resumo atualizado da empresa, pelos atos arquivados", "preco": "R$ 77,00 (ME e EPP R$ 76,00)",
     "prazo": "até 1 dia útil"},
    {"nome": "Inteiro teor", "traz": "Cópia fiel dos atos arquivados, procuração arquivada inclusive; cobrada por ato",
     "preco": "R$ 77,00 por ato na limitada (ME e EPP R$ 76,00)", "prazo": "até 4 dias úteis"},
    {"nome": "Específica", "traz": "Atos arquivados e empresas de uma pessoa, pelo CPF; até três informações por ato",
     "preco": "R$ 157,00 (ME e EPP R$ 154,00)", "prazo": "a combinar"},
)

# Motivo -> a certidão que responde. A ordem é a de prioridade na lista.
MOTIVOS = {
    "assinante": ("Quem assina o contrato no PNCP não está no quadro de sócios", "Inteiro teor"),
    "exterior": ("Sócio no exterior representado por procurador no Brasil", "Inteiro teor"),
    "representante": ("O mesmo representante legal em várias empresas", "Inteiro teor"),
    "agente": ("Representante legal que é agente público ou recebe como pessoa física", "Inteiro teor"),
    "cruzado": ("Representante legal que é sócio ou administrador de outra empresa", "Inteiro teor"),
    "menor": ("Sócio menor de idade, representado, em empresa que recebe", "Simplificada"),
    "laranja_forte": ("Sócio ou administrador com indício forte de laranja", "Específica"),
    "laranja_medio": ("Sócio ou administrador com indício médio de laranja", "Simplificada"),
}
_DO_TITULO = {
    "socio_menor": "menor", "exterior_procurador": "exterior", "representante_varias": "representante",
    "representante_socio": "cruzado", "representante_agente": "agente",
}
_EMPRESA = re.compile(r"^(?P<razao>.+) \((?P<raiz>\d{8})\)$")


def razoes_do_banco(con, raizes) -> dict[str, tuple[str, bool]]:
    """A razão social de cada raiz no cadastro da Receita do banco, e se é empresário individual (a razão dele
    é o nome de uma pessoa: na tela da JUCEG ele vai só pelo CNPJ, até a titular confirmar)."""
    out: dict[str, tuple[str, bool]] = {}
    raizes = sorted({r for r in raizes if r})
    for i in range(0, len(raizes), 500):
        parte = raizes[i:i + 500]
        try:
            linhas = con.execute(
                f"SELECT cnpj_basico, razao, natureza, mei, matriz FROM cnpj_empresas WHERE cnpj_basico IN "
                f"({','.join('?' * len(parte))}) ORDER BY matriz DESC", parte).fetchall()
        except Exception:  # noqa: BLE001 - banco sem o cadastro: a tela fica com o CNPJ
            return out
        for raiz, razao, natureza, mei, _m in linhas:
            if raiz in out or not razao:
                continue
            individual = "individual" in str(natureza or "").lower() or str(mei or "").upper() in ("S", "SIM", "1")
            out[raiz] = (razao, individual)
    return out


def dados(grupos: dict, procuracoes: dict | None, fornecedores: list[dict] | None = None, *,
          oficio: bool = False, banco_razoes: dict[str, tuple[str, bool]] | None = None) -> dict:
    """``grupos`` é o que a tela dos grupos recebe; ``procuracoes`` é a entrada da frente Q (ou ``None``);
    ``banco_razoes`` vem de :func:`razoes_do_banco` para as empresas que as outras telas não nomeiam."""
    grupos = grupos or {}
    membros: dict[str, dict] = {}
    for g in grupos.get("grupos") or []:
        for m in g.get("membros") or []:
            membros[m["raiz"]] = {**m, "grupo": g.get("id"), "grupo_nome": g.get("nome")}
    razoes = {str(f.get("ni") or "")[:8]: f.get("nome") for f in fornecedores or [] if f.get("ni")}
    empresas: dict[str, dict] = {}

    def marca(raiz: str, motivo: str, razao: str | None = None):
        if not raiz or motivo not in MOTIVOS:
            return
        e = empresas.setdefault(raiz, {"raiz": raiz, "motivos": set()})
        e["motivos"].add(motivo)
        if razao and not e.get("razao"):
            e["razao"] = razao

    for r in grupos.get("representacoes") or []:
        marca(str(r.get("raiz") or ""), _DO_TITULO.get(r.get("tipo"), ""))
    for p in grupos.get("laranjas") or []:
        if p.get("faixa") not in ("forte", "medio"):
            continue
        for texto in p.get("empresas") or []:
            m = _EMPRESA.match(texto or "")
            if m:
                marca(m["raiz"], f"laranja_{p['faixa']}", m["razao"])
    coleta_procuracoes = bool(procuracoes) and not (procuracoes.get("cobertura") or {}).get("coleta_nao_feita")
    for i in (procuracoes or {}).get("indicios") or []:
        cnpj = re.sub(r"\D", "", str(i.get("cnpj") or ""))
        if len(cnpj) >= 8:
            marca(cnpj[:8], "assinante")

    def _do_banco(raiz: str) -> str:
        razao, individual = (banco_razoes or {}).get(raiz, ("", False))
        if not razao:
            return f"CNPJ raiz {raiz}"
        return f"Empresário individual, CNPJ raiz {raiz}" if individual else razao

    ordem = list(MOTIVOS)
    lista = []
    for raiz, e in empresas.items():
        m = membros.get(raiz) or {}
        motivos = sorted(e["motivos"], key=ordem.index)
        item = {
            "raiz": raiz, "razao": m.get("razao") or e.get("razao") or razoes.get(raiz) or _do_banco(raiz),
            "cnpjs": m.get("cnpjs") or [], "situacao": m.get("situacao") or "",
            "grupo": m.get("grupo") or "", "grupo_nome": m.get("grupo_nome") or "",
            "motivos": [MOTIVOS[k][0] for k in motivos],
            "certidao": MOTIVOS[motivos[0]][1], "prioridade": ordem.index(motivos[0]),
        }
        for chave in ("pago", "contratado"):
            if isinstance(m.get(chave), dict) and "v" in m[chave]:
                item[chave] = m[chave]
        lista.append(item)

    def volume(i):
        return max((i.get("pago") or {}).get("v") or 0, (i.get("contratado") or {}).get("v") or 0)

    lista.sort(key=lambda i: (i["prioridade"], -volume(i), i["raiz"]))
    por_motivo = Counter(k for e in empresas.values() for k in e["motivos"])
    cob = grupos.get("cobertura") or {}
    return {
        "aviso": ("Indício a conferir, não acusação. A lista leva só a empresa e o motivo; quem é cada pessoa está na "
                  "tela dos grupos. A certidão da Junta é paga e pedida por uma pessoa identificada: o Onisciente não "
                  "pede nada sozinho."),
        "empresas": lista,
        "total": len(lista),
        "por_motivo": [{"motivo": MOTIVOS[k][0], "n": por_motivo[k], "certidao": MOTIVOS[k][1]}
                       for k in ordem if por_motivo.get(k)],
        "validado": {
            "empresas_receita": int(cob.get("empresas") or 0), "pessoas_receita": int(cob.get("pessoas") or 0),
            "grupos": int(cob.get("grupos") or 0),
            "procuracoes": "lida" if coleta_procuracoes else "coleta_nao_feita",
            "contratos_pncp": int(((procuracoes or {}).get("cobertura") or {}).get("contratos") or 0),
        },
        "certidoes": list(CERTIDOES),
        "oficio": bool(oficio),
    }


def contagem(d: dict) -> dict:
    """O número da etapa no fluxo: empresas que só a Junta confirma (cinza, sem dado da Junta)."""
    return {"n": int(d.get("total") or 0), "semdado": 1,
            "rotulo": "empresa(s) a confirmar na Junta Comercial"}
