"""As emendas do Estado pelo sistema de indicações (SISLOG): cada parte, com o beneficiário, o local, o empenho e o pago.

Pedido do titular de 24/12/2026 (ler no navegador dele o destino do que a lista da lei deixa A DEFINIR) e de 25/12/2026
("O valor agora está completo?" e "Quero as emendas estaduais para todo o estado"). O sistema recusa o robô: a leitura foi feita uma vez, à mão, e está em
``capturas/emendas_sislog_*.json``. O valor de cada parte é o previsto nela. O empenho e o pago continuam sendo os dos dados
abertos do Estado, lidos pelo robô; o do sistema só completa o que eles não trazem.

O sistema mostra, em algumas partes, o empenho de outra emenda. Esse não entra: ficaria contado duas vezes.
"""

from __future__ import annotations

import functools
import re
from collections import defaultdict

from ..coletores.cnpj import so_cnpj
from . import emendas as M
from . import emendas_origem as O

ORGAO, FORA, AQUI, DEMAIS = "orgao", "fora", "goiania", "demais"      # DEMAIS: registradas em outro município
_ORGAO = re.compile(r"(?:SECRETARIA DE ESTADO|FUNDO ESTADUAL|POLICIA (?:MILITAR|CIVIL)|DELEGACIA GERAL|DIRETORIA GERAL|CORPO DE BOMBEIROS|AGENCIA GOIANA)\b")
_SITUACAO = {"Quitado": "Paga pelo Estado", "Empenhado": "Empenhada pelo Estado", "Emenda com Indicação": "Indicada, sem empenho",
             "Emenda Alterada": "Indicação alterada", "Em Análise": "Em análise no Estado"}


def _pai(n: str) -> str:
    return n.split(".")[0]


def _parecido(x: dict, linha: dict) -> int:
    """Quanto o empenho dos dados abertos combina com a linha do sistema: número da emenda, CNPJ e valor."""
    return (3 * (x["emenda"] == linha["n"]) + 2 * (x["cnpj"][:8] == linha["cnpj"][:8] != "")
            + (x["valor"] is not None and abs(x["valor"] - (linha["empenhado"] or 0)) < 0.01))


def emprestados(sis: dict, abertos: dict[str, dict]) -> dict[str, str]:
    """número da emenda -> o empenho que o sistema mostra nela e que é de outra. Só nos empenhos que aparecem em mais de uma linha."""
    por: dict[str, list] = defaultdict(list)
    for x in sis["linhas"]:
        if x.get("empenho"):
            por[x["empenho"]].append({"n": M._numero_estadual(x["numero"]), "cnpj": x.get("cnpj", ""), "empenhado": x.get("empenhado"), "texto": x.get("objeto_do_empenho", "")})
    out = {}
    for emp, ls in por.items():
        if len(ls) < 2:
            continue
        x = abertos.get(emp)
        if x:
            nota = {a["n"]: _parecido(x, a) for a in ls}
        else:                                     # sem o empenho nos dados abertos, vale o número que o texto do próprio empenho escreve
            from ..coletores.emendas_empenhos import numero_no_texto
            nota = {a["n"]: 3 * (numero_no_texto(a["texto"]) == a["n"]) for a in ls}
        dono = max(nota.values())
        if not x and sum(v == dono for v in nota.values()) > 1:      # nada diz de qual é: não entra em nenhuma
            dono += 1
        out |= {n: emp for n, v in nota.items() if v < dono}
    return out


def estado(sis: dict, anexo: dict, lido: dict) -> tuple[dict[str, M.Emenda], dict]:
    """As emendas do Estado, de todos os municípios, com os empenhos, e a conta do destino do que a lei deixa A DEFINIR."""
    lista = {M._numero_estadual(x["numero"]): x for x in anexo.get("numeros") or []}
    da_lei = M.estaduais(anexo)
    abertos = {x["empenho"]: x for x in lido.get("empenhos") or []}
    de_outra = emprestados(sis, abertos)
    est: dict[str, M.Emenda] = {}
    linha: dict[str, dict] = {}
    por_pai: dict[str, list[str]] = defaultdict(list)
    dono: dict[str, str] = {}
    do_estado: dict[str, bool] = {}
    for x in sis["linhas"]:
        n = M._numero_estadual(x["numero"])
        lei, velha = lista.get(n) or lista.get(_pai(n)) or {}, da_lei.get(n)
        est[n] = e = M.Emenda(
            id=f"E-{n}", esfera="estadual", ano=M.EXERCICIO, numero=str(x["numero"]), autor=str(lei.get("autor") or x.get("parlamentar") or ""),
            entidade=x.get("beneficiario", ""), cnpj=so_cnpj(x.get("cnpj")), como_cnpj="emenda", finalidade=x.get("objeto") or (velha.finalidade if velha else ""),
            area=x.get("area", ""), valor=x.get("previsto"), origem="sislog", sha256=x["sha256"], tipo="Emenda impositiva estadual",
            situacao=_SITUACAO.get(x.get("situacao", ""), x.get("situacao") or "Indicada, sem empenho"), recorte="", cidades=[nome_da_cidade(x["local"])] if x.get("local") else [],
            notas=[t for t in (velha.notas if velha else []) if t.startswith("A lista de")])
        aqui = x.get("local") == "GOIANIA"
        if not aqui:
            e.lugar, e.recorte = DEMAIS, f"Registrada em {e.cidades[0]}" if e.cidades else "Sem beneficiário nem local no sistema do Estado"
        do_estado[n] = x.get("tipo") in ("Órgãos Estaduais", "UEG") or bool(_ORGAO.match(M.chato(e.entidade)))
        if aqui and do_estado[n]:
            e.lugar = ORGAO
        if x["na_lei"] == "a definir":
            e.notas.append(f"Na lista da lei, a emenda {_pai(n)} está A DEFINIR. A entidade, o objeto e o valor desta parte são os do sistema do Estado.")
        linha[n] = x
        por_pai[_pai(n)].append(n)
        if n in de_outra:
            e.notas.append(f"O sistema do Estado mostra aqui o empenho {de_outra[n]}, que aparece em mais de uma emenda e não é desta, ou não dá para saber. Ele não entra aqui.")
        elif x.get("empenho"):
            y = abertos.get(x["empenho"])
            if y and y["cnpj"] and y["cnpj"][:8] != e.cnpj[:8] and not do_estado[n]:
                de_outra[n] = x["empenho"]
                e.notas.append(f"O sistema do Estado mostra aqui o empenho {x['empenho']}, que nos dados abertos é de {y['credor']}. Ele não entra nesta.")
            else:
                dono[x["empenho"]] = n
    sobra = []
    for num, x in abertos.items():
        n = x["emenda"]
        alvo = dono.get(num)
        if not alvo and n in est and (x["cnpj"][:8] == est[n].cnpj[:8] or do_estado[n]):
            alvo = n
        if not alvo:                              # o empenho escreve só o número da emenda, sem o da parte: vale a parte do mesmo CNPJ
            iguais = [k for k in por_pai.get(_pai(n), []) if x["cnpj"] and est[k].cnpj == x["cnpj"] and (n == _pai(n) or n not in est)]
            alvo = iguais[0] if len(iguais) == 1 and not (linha[iguais[0]].get("empenho") and iguais[0] not in de_outra) else None
        if alvo:
            est[alvo].origem_empenhos.append(O._registro(x))
        elif O._quanto(x) > 0:
            sobra.append(num)
    # O empenho que só escreve o número da emenda-mãe vai para a única parte do mesmo CNPJ ainda sem empenho e com valor que o comporte.
    for num in list(sobra):
        x = abertos[num]
        livres = [k for k in por_pai.get(_pai(x["emenda"]), []) if x["emenda"] not in est and x["cnpj"] and est[k].cnpj == x["cnpj"] and not est[k].origem_empenhos
                  and O._quanto(x) <= (est[k].valor or 0) + 0.01 and (k in de_outra or not linha[k].get("empenho"))]
        if len(livres) == 1:
            est[livres[0]].origem_empenhos.append(O._registro(x))
            sobra.remove(num)
    # A compra feita por órgão do Estado tem como credor o fornecedor: vale a única parte de órgão ainda sem empenho, dentro do valor dela.
    for num in list(sobra):
        x = abertos[num]
        livres = [k for k in por_pai.get(_pai(x["emenda"]), []) if x["emenda"] not in est and do_estado[k] and not est[k].origem_empenhos
                  and O._quanto(x) <= (est[k].valor or 0) + 0.01]
        if len(livres) == 1:
            est[livres[0]].origem_empenhos.append(O._registro(x))
            sobra.remove(num)
    for n, e in est.items():
        x = linha[n]
        if x.get("empenho") and n not in de_outra and x["empenho"] not in abertos:
            if sum(O._quanto(r) for r in e.origem_empenhos) >= (e.valor or 0) > 0:     # os dados abertos já trazem o valor inteiro noutro empenho
                e.notas.append(f"O sistema do Estado mostra o empenho {x['empenho']}, que não está nos dados abertos; o desta aba é o dos dados abertos, no mesmo valor.")
            else:
                texto = x.get("objeto_do_empenho") or x.get("objeto", "")
                e.origem_empenhos.append({"numero": x["empenho"], "data": x.get("data_empenho", ""), "valor": x.get("empenhado"), "credor": e.entidade, "cnpj": e.cnpj,
                                          "objeto": O.objeto(texto), "texto": texto, "pago": x.get("pago") or 0.0, "primeiro": x.get("data_pagamento", ""),
                                          "ultimo": x.get("data_pagamento", ""), "sha256": x["sha256"], "fonte": "estado"})
        for r in e.origem_empenhos:               # nos meses em que o Estado não publica a tabela dos empenhos, a data vem do sistema
            if r["numero"] == x.get("empenho") and not r["data"]:
                r["data"], r["valor"] = x.get("data_empenho", ""), x.get("empenhado") if r["valor"] is None else r["valor"]
        if sum(r["pago"] for r in e.origem_empenhos) > (e.valor or 0) + 1:
            e.alertas.append("estado_pagou_acima")
        e.origem_empenhos.sort(key=lambda r: (r["data"] or r["primeiro"], r["numero"]))
        if x.get("local") == "GOIANIA" and any(O.cidade(r["texto"], r["credor"]) == "outra" for r in e.origem_empenhos):
            e.alertas.append("cidade_diverge")
    return est, conta(sis, anexo) | {"sobra": sobra, "emprestados": len(de_outra)}


def sedes(ems: list[M.Emenda], cadastros: dict[str, dict]) -> None:
    """Onde fica quem recebe, pelo cadastro da Receita: o local do sistema do Estado diz Goiânia também para entidade de outra cidade."""
    for e in ems:
        if e.origem != "sislog" or e.lugar == DEMAIS:
            continue
        cidade = str((cadastros.get(e.cnpj) or {}).get("municipio") or "")
        if e.lugar != ORGAO and cidade:
            e.lugar = AQUI if M.chato(cidade) == "GOIANIA" else FORA
        e.recorte = {ORGAO: "Órgão do Estado, registrada em Goiânia", AQUI: "Quem recebe tem sede em Goiânia",
                     FORA: f"Registrada em Goiânia, com sede em {nome_da_cidade(cidade)}"}.get(e.lugar, e.recorte)
        if e.lugar == FORA and "cidade_diverge" in e.alertas:     # a sede já diz: o empenho e a Receita concordam
            e.alertas.remove("cidade_diverge")


@functools.lru_cache(maxsize=1)
def _acentos() -> dict[str, str]:
    """O nome de cada município de Goiás com os acentos, do arquivo da União: o cadastro da Receita vem sem eles."""
    uniao = O.ler("goias", prefixo="uniao")
    return {M.chato(x["municipio"]): x["municipio"] for x in (uniao.get("portal") or {}).get("recebido_em_goias") or []} | {"BRASILIA": "BRASÍLIA"}


def nome_da_cidade(t: str) -> str:
    t = _acentos().get(M.chato(t), t)
    return " ".join(p if p in ("de", "do", "da", "dos", "das", "e") else p.capitalize() for p in t.lower().split())


def lugares(ems: list[M.Emenda]) -> dict[str, dict]:
    """As do sistema do Estado pela sede de quem recebe: quantas, o valor e o pago pelo Estado."""
    out = {k: {"n": 0, "valor": 0.0, "pago": 0.0} for k in (AQUI, ORGAO, FORA, "sem_cadastro", DEMAIS)}
    for e in ems:
        if e.origem == "sislog":
            x = out[e.lugar or "sem_cadastro"]
            x["n"] += 1
            x["valor"] = round(x["valor"] + (e.valor or 0), 2)
            x["pago"] = round(x["pago"] + sum(r["pago"] for r in e.origem_empenhos), 2)
    return {k: v for k, v in out.items() if v["n"]}


def conta(sis: dict, anexo: dict) -> dict:
    """Para onde foi o que a lista da lei deixa A DEFINIR, somando o previsto de cada parte do sistema inteiro."""
    total = round(sum(float(x["valor"]) for x in anexo.get("numeros") or [] if x["cidade"] == "A DEFINIR"), 2)
    com_local = [x for x in sis["linhas"] if x.get("local") and x.get("previsto")]
    definir = [x for x in com_local if x["na_lei"] == "a definir"]

    def soma(ls: list) -> dict:
        return {"n": len(ls), "v": round(sum(x["previsto"] for x in ls), 2)}
    com = soma(definir)["v"]
    return {"total": total, "com_destino": com, "goiania": soma([x for x in definir if x["local"] == "GOIANIA"]),
            "outras": soma([x for x in definir if x["local"] != "GOIANIA"]), "falta": round(max(total - com, 0), 2), "linhas": len(sis["linhas"]),
            "inteiro": {"tudo": soma(com_local)["v"], "goiania": soma([x for x in com_local if x["local"] == "GOIANIA"])["v"],
                        "outras": soma([x for x in com_local if x["local"] != "GOIANIA"])["v"]},
            "cidades": len({x["local"] for x in com_local}), "lida_em": sis["lida_em"], "de": sis["atualizado_em"],
            "fora_com_sede_aqui": round(sum(x["previsto"] for x in (sis.get("sede_aqui_registrada_fora") or {}).get("linhas") or []), 2)}
