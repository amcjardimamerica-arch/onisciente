"""Os dados da aba Emendas (emendas.html): cada emenda parlamentar do ano e o caminho do dinheiro dela.

Pedido do titular de 24/12/2026. As contas são de ``conferencias.emendas``; aqui elas viram as listas curtas que a
página desenha. O dado vai inteiro, como a fonte publicou, com o hash de cada linha da fonte. O contato é o da
entidade, do cadastro da Receita; no empresário individual o endereço e o telefone podem ser os da casa da pessoa, e
por isso ficam fora da tela, com o aviso.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from ..coletores.cnpj import so_cnpj
from ..conferencias import emendas as M
from ..conferencias import emendas_origem as O
from ..conferencias import emendas_sislog as S
from ..conferencias import emendas_totais as TT
from ..conferencias import entidades as N
from .base import limpa

_INDIVIDUAL = re.compile(r"empres[aá]rio \(?individual|microempreendedor|pessoa f[ií]sica", re.I)
_GRUPO_GRAVE = {"critica": 0, "alta": 1, "media": 2, "sem_dado": 3}


def _fontes(o, r: dict) -> dict[str, str]:
    """As fontes da aba, cada uma com o endereço e a data da leitura; devolve apelido -> chave."""
    p, a = r["painel"], r["anexo"]
    docs = {d.get("nome", ""): d.get("url", "") for d in a.get("documentos") or []}
    primeira = next(iter(docs.values()), "") if docs else ""
    port = a.get("portal_do_municipio") or {}
    eo, uo = (r.get("origem") or {}).get("estado") or {}, (r.get("origem") or {}).get("uniao") or {}
    return {
        "espelho": o.externo("emd:espelho", "Espelhos das emendas no SEI da Prefeitura de Goiânia (pesquisa pública)", N.PAGINA_DO_SEI,
                             quando=N.consulta_ao_sei().get("lida_em", ""),
                             nota="Pesquise pelo número do processo. O contato é o que a entidade declarou no espelho; a leitura foi feita no navegador, "
                                  "porque a pesquisa pede o código da imagem, e não se repete todo dia."),
        "painel_municipal": o.externo("emd:painel", p.get("fonte") or "Painel das emendas da Prefeitura",
                                      p.get("pagina", ""), quando=p.get("lida_em", ""),
                                      nota=f"Painel atualizado em {_dia(p.get('atualizado_em'))}. Lido "
                                           f"{'pelo robô, todo dia' if 'robô' in p.get('lida_por', '') else 'linha por linha no navegador'}; cada linha tem o seu hash na emenda."),
        "loa_municipal": o.externo("emd:loa", "Lei Orçamentária de 2026 de Goiânia (Lei 11.590/2026), anexo das emendas",
                                   "https://www.goiania.go.gov.br/html/gabinete_civil/sileg/dados/legis/2026/lo_20260109_000011590.html",
                                   nota="A lista das emendas impositivas aprovadas, no texto da lei: a finalidade e o valor de cada uma."),
        "anexo_estadual": o.externo("emd:anexo", a.get("fonte") or "Anexo das emendas estaduais", primeira or a.get("pagina", ""),
                                    quando=a.get("lida_em", ""), nota="Só as linhas com localização Goiânia."),
        "portal_municipio_estaduais": o.externo("emd:portal_estaduais", port.get("fonte") or "Emendas estaduais recebidas pelo Município",
                                                port.get("pagina", ""), quando=port.get("lida_em", "")),
        "empenho_estadual": o.externo("emd:empenho_estado", eo.get("fonte") or "Dados abertos de Goiás: empenhos e pagamentos",
                                      eo.get("pagina") or "https://dadosabertos.go.gov.br/dataset/empenhos", quando=eo.get("lida_em", ""),
                                      nota="A data do empenho vem dos meses em que o Estado publica a tabela dos empenhos; nos outros, só o pagamento."),
        "sislog": o.externo("emd:sislog", (r.get("sislog") or {}).get("fonte") or "Sistema das emendas parlamentares do Estado de Goiás (SISLOG)",
                            "https://sislog.go.gov.br/EmendasParlamentares/RelatorioIndicacaoAlteracao", quando=(r.get("sislog") or {}).get("lida_em", ""),
                            nota=f"Relatório de {_dia((r.get('sislog') or {}).get('atualizado_em'))}. O endereço recusa o robô: a leitura foi feita uma vez, no navegador, e não se repete todo dia."),
        "empenho_uniao": o.externo("emd:empenho_uniao", uo.get("fonte") or "Portal da Transparência da União: emendas por documentos de despesa",
                                   uo.get("pagina") or "https://portaldatransparencia.gov.br/download-de-dados/emendas-parlamentares-documentos",
                                   quando=uo.get("lida_em", ""), nota="Só os empenhos para quem tem sede em Goiânia ou com aplicação aqui."),
        "portal_uniao": o.de_coleta("emd:uniao", "Portal da Transparência da União: emendas parlamentares (arquivo único)",
                                    "transferegov", contem="emendas arquivo unico"),
        "despesa": o.externo("emd:despesa", "Portal da Transparência de Goiânia: empenho, liquidação e pagamento",
                             "https://www10.goiania.go.gov.br/transweb/Portal_Despesas.aspx",
                             nota="Cada empenho traz o hash da resposta em que foi lido."),
        "cadastro": o.externo("emd:cadastro", "Cadastro Nacional da Pessoa Jurídica (Receita Federal)",
                              "https://minhareceita.org/", nota="Dados abertos do CNPJ. O CPF dos dirigentes vem com os asteriscos da própria Receita."),
        "impedimentos": o.externo("emd:impedimentos", "Cadastros de impedidos: CEIS, CNEP e CEPIM (CGU) e inidôneos (TCU)",
                                  "https://portaldatransparencia.gov.br/sancoes"),
    }


def _dia(iso) -> str:
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)(?:T(\d\d):(\d\d))?", str(iso or ""))
    if not m:
        return "data não informada"
    return f"{m[3]}/{m[2]}/{m[1]}" + (f", {m[4]}h{m[5]}" if m[4] else "")


def _entidade(c: str, cad: dict | None, imp: list[dict], nome: str) -> dict:
    d: dict = {"n": limpa(nome)}
    if imp:
        d["im"] = [[i["cadastro"], i["inicio"], i["fim"], limpa(i["orgao"]), limpa(i["tipo"]), 1 if i["mesmo"] else 0,
                    1 if M.restringe(i) else 0, limpa(i.get("abrangencia")), limpa(i.get("fundamento"))] for i in imp]
    if not cad:
        return d | ({"es": es} if (es := do_espelho(c, d)) else {}) | ({"of": of} if (of := de_outra_fonte(c)) else {})
    d |= {"r": limpa(cad.get("razao")), "f": limpa(cad.get("nome_fantasia")), "s": cad.get("situacao") or "",
          "ds": cad.get("data_situacao") or "", "ab": cad.get("data_abertura") or "", "na": limpa(cad.get("natureza")),
          "cn": str(cad.get("cnae_principal") or ""), "mu": limpa(cad.get("municipio")), "uf": cad.get("uf") or "",
          "q": [[limpa(q[0]), limpa(q[1]), q[2], q[3]] for q in cad.get("qsa") or []],
          "em": (cad.get("email") or "").strip().lower(), "lido": str(cad.get("consultado_em") or cad.get("data_base") or "")[:10]}
    if cad.get("sha256"):
        d["h"] = cad["sha256"]
    if _INDIVIDUAL.search(d["na"]):
        d["ind"] = 1
        d["em"] = ""
    else:
        d["en"], d["te"] = limpa(cad.get("endereco")), telefones(cad.get("telefone"))
    if not d.get("ind") and (es := do_espelho(c, d)):
        d["es"] = es
    if not d.get("ind") and (of := de_outra_fonte(c)):
        d["of"] = of
    return {k: v for k, v in d.items() if v not in ("", None, [])}


def do_espelho(c: str, d: dict) -> dict:
    """O contato declarado no espelho da emenda (SEI da Prefeitura), com o processo e o documento de onde saiu."""
    x = N.espelhos().get(c)
    if not x:
        return {}
    es = {"te": x["telefones"], "em": x["emails"], "en": limpa(x.get("endereco")), "rs": limpa(x.get("representante")), "p": x["processo"],
          "d": x["documento"], "dt": x["data"], "im": 1 if x.get("lido_por_imagem") else 0,
          "df": N.difere_da_receita(x["telefones"], x["emails"], d.get("te", ""), d.get("em", ""))}
    return {k: v for k, v in es.items() if v not in ("", None, [], 0)}


def de_outra_fonte(c: str) -> dict:
    """O contato e o presidente que outra página pública traz, com a página de onde saíram."""
    x = N.outras_fontes().get(c)
    if not x:
        return {}
    p = x.get("presidente") or {}
    of = {"te": x["telefones"], "em": x["emails"], "fo": limpa(x.get("fonte")), "u": x.get("pagina", ""), "dt": x["lido_em"],
          "cf": 1 if x.get("a_conferir") else 0, "nt": limpa(x.get("nota")),
          "pr": [limpa(p["nome"]), limpa(p["cargo"]), limpa(p["desde"]), limpa(p["fonte"]), p["pagina"]] if p else []}
    return {k: v for k, v in of.items() if v not in ("", None, [], 0)}


def telefones(texto) -> str:
    """Os telefones do cadastro separados por barra: parte das fontes usa vírgula, e o vazio vem como zeros."""
    return " / ".join(t.strip() for t in re.split(r"[/,;]", str(texto or "")) if t.strip(" 0-()"))


def dados(ctx) -> dict:
    r = M.conferir(ctx.con)
    ems, emps = r["emendas"], r["empenhos"]
    f = _fontes(ctx.originais, r)
    lista, usados = [], set()
    nomes: dict[str, str] = {}
    for e in ems:
        for fv in e.favorecidos:
            if fv["cnpj"]:
                nomes.setdefault(fv["cnpj"], fv["nome"])
        for n, _v in e.empenhos:
            c = so_cnpj(emps[n].documento)
            if len(c) == 14:
                nomes.setdefault(c, emps[n].credor)
        for x in e.origem_empenhos:
            if len(x["cnpj"]) == 14:
                nomes.setdefault(x["cnpj"], x["credor"])
        if e.cnpj:
            nomes.setdefault(e.cnpj, e.entidade)
        lista.append(_linha(e, emps, f))
        usados |= {n for n, _v in e.empenhos}
    lista.sort(key=lambda x: (-(x.get("a") == M.EXERCICIO), x.get("g") == "s", -(x.get("v") or x.get("re") or x.get("ep") or 0), x["i"]))
    entidades = {c: _entidade(c, r["cadastros"].get(c), r["impedimentos"].get(c) or [], n) for c, n in sorted(nomes.items())}
    sem_lig = [n for n in r["federais_sem_numero"]]
    empenhos = {n: [e.data, limpa(e.orgao), limpa(e.credor), e.documento, e.valor, round(e.anulado, 2), round(e.liquidado, 2),
                    round(e.pago, 2), e.ultimo_pagamento, e.fonte, e.elemento, limpa(e.historico), e.sha256]
                for n, e in emps.items() if n in usados or n in sem_lig}
    do_ano = [e for e in ems if e.ano == M.EXERCICIO]
    resumo = {s: _resumo([e for e in do_ano if e.esfera == s], r) for s in M.ESFERAS}
    # Só as federais que vão para Goiás (pedido do titular de 25/12/2026). A chave antiga fica: outro sistema lê o arquivo.
    resumo["federal_destino"], resumo["federal_sede"] = resumo["federal"], _resumo([], r)
    resumo["estadual"]["sedes"] = S.lugares([e for e in do_ano if e.esfera == "estadual"])
    antes = [e for e in ems if e.ano != M.EXERCICIO]
    alertas = Counter(a for e in ems if e.ano == M.EXERCICIO for a in e.alertas)
    an = r["anexo"]
    return {
        "ano": M.EXERCICIO, "fontes": [{"fonte": k} for k in f.values()], "chaves": f,
        "resumo": resumo,
        "antes": {"n": len(antes), "recebido": round(sum(e.recebido or 0 for e in antes), 2),
                  "empenhado": round(sum(v for e in antes for _n, v in e.empenhos), 2)},
        "emendas": lista, "empenhos": empenhos, "entidades": entidades, "sem_ligacao": sem_lig,
        "alertas": [{"id": k, "g": g, "t": t, "d": d, "n": alertas.get(k, 0)}
                    for k, (g, t, d) in sorted(M.ALERTAS.items(), key=lambda kv: (_GRUPO_GRAVE[kv[1][0]], -alertas.get(kv[0], 0)))],
        "atualizado": {"painel": _dia(r["painel"].get("atualizado_em")), "estado": _dia(an.get("lida_em")), "sistema_do_estado": _dia((r.get("sislog") or {}).get("atualizado_em"))},
        "faltas": _faltas(r, resumo),
        "municipios": _municipios(do_ano),
        "quadro": TT.quadro(resumo, r["anexo"], r.get("destino"), r.get("federal")),
    }


def _municipios(ems: list) -> list[list]:
    """Cada município de Goiás: [nome, estaduais, valor, pago pelo Estado, federais que chegaram, recebido]. A federal conta para a
    cidade de quem recebeu, com a parte dela; a estadual, para o município em que o Estado a registra."""
    m: dict[str, list] = defaultdict(lambda: [0, 0.0, 0.0, 0, 0.0])
    for e in ems:
        if e.esfera == "estadual" and e.cidades:
            x = m[e.cidades[0]]
            x[0], x[1], x[2] = x[0] + 1, x[1] + (e.valor or 0), x[2] + sum(r["pago"] for r in e.origem_empenhos)
        elif e.esfera == "federal":
            por: dict[str, float] = defaultdict(float)
            for f in e.favorecidos:
                if f["tipo"] == "recebido" and f.get("cidade"):
                    por[f["cidade"]] += f["v"]
            for c, v in por.items():
                m[c][3], m[c][4] = m[c][3] + 1, m[c][4] + v
    return sorted(([k, a, round(b, 2), round(c, 2), d, round(e, 2)] for k, (a, b, c, d, e) in m.items()), key=lambda x: -(x[2] + x[5]))


def _linha(e: M.Emenda, emps: dict, f: dict[str, str]) -> dict:
    recebeu: dict[tuple[str, str], list] = {}
    for x in e.favorecidos:
        k = (x["tipo"], x["cnpj"] or x["nome"], x.get("ref", ""))
        if k in recebeu:
            recebeu[k][3] = round(recebeu[k][3] + x["v"], 2)
            if x.get("mes"):
                recebeu[k][4] = max(recebeu[k][4], x["mes"])
        else:
            recebeu[k] = [x["tipo"], x["cnpj"], limpa(x["nome"]), round(x["v"], 2), x.get("mes", "") or x.get("ref", ""),
                          limpa(x.get("objeto")), limpa(x.get("situacao"))]
    d = {"i": e.id, "e": e.esfera[0], "a": e.ano, "n": e.numero, "au": limpa(e.autor), "en": limpa(e.entidade), "c": e.cnpj,
         "cc": e.como_cnpj, "fi": limpa(e.finalidade), "ar": limpa(e.area), "si": limpa(e.situacao), "pr": e.processo,
         "v": e.valor, "vl": e.valor_loa if "valor_diverge" in e.alertas else None, "pp": e.pago_painel, "re": e.recebido,
         "ti": limpa(e.tipo), "rc": e.recorte, "o": f[e.origem], "h": e.sha256,
         "em": [[n, round(v, 2)] for n, v in sorted(e.empenhos, key=lambda x: emps[x[0]].data)],
         "fv": sorted(recebeu.values(), key=lambda x: (x[0], -x[3])), "al": e.alertas, "no": [limpa(x) for x in e.notas]}
    if {"cnpj_diverge", "recebedor_diverge", "cnpj_invalido"} & set(e.alertas):
        d["cp"] = e.cnpj_painel
    d["ob"], d["rd"] = limpa(e.objeto_painel), limpa(e.redestinacao)
    d["oe"] = [[x["numero"], x["data"], x["valor"], limpa(x["credor"]), x["cnpj"], limpa(x["objeto"]), x["pago"], x["primeiro"], x["ultimo"], x["sha256"],
                limpa(x.get("orgao")),
                # O texto inteiro do empenho só nas de Goiânia: no estado todo ele dobraria a página, e o objeto já sai dele.
                "" if e.lugar == S.DEMAIS else limpa(x["texto"])] for x in e.origem_empenhos]
    if e.esfera == "estadual" and e.origem_empenhos:
        d["op"] = round(sum(x["pago"] for x in e.origem_empenhos), 2)
    d["da"], d["sd"], d["ic"] = O.datas(e, emps), limpa(O.por_que_sem_data(e, emps)), [limpa(x) for x in e.indicou]
    if e.so_sede:
        d["g"] = "s"
    if e.lugar:
        d["lu"] = e.lugar[0]
    if e.cidades:
        d["ci"] = e.cidades
    if e.substituida:
        d["su"] = 1
    d["qr"] = [[c, v, p] for c, (v, p) in M.quem_recebeu(e, emps).items()]
    d["sn"] = [[s["cnpj"], s["cadastro"], limpa(s["tipo"]), limpa(s["orgao"]), s["inicio"], s["fim"], limpa(s["abrangencia"]),
                limpa(s["fundamento"]), s["quando"], s["periodos"], 1 if s["alcanca"] else 0] for s in e.sancoes]
    if e.empenhos:
        d |= {"ep": M.parte(e, emps, "liquido"), "lq": M.parte(e, emps, "liquidado"), "pg": M.parte(e, emps, "pago")}
    return {k: v for k, v in d.items() if v not in ("", None, [])}


def _resumo(ems: list, r: dict) -> dict:
    emps, cad = r["empenhos"], r["cadastros"]
    nums = {n for e in ems for n, _v in e.empenhos}
    contato = [e for e in ems if (c := cad.get(e.cnpj)) and (c.get("telefone") or c.get("email") or c.get("endereco"))]
    return {"n": len(ems), "valor": round(sum(e.valor or 0 for e in ems if not e.substituida), 2),
            "substituidas": sum(e.substituida for e in ems),
            "sumidas": [{"n": e.numero, "v": e.valor} for e in ems
                        if e.esfera == "municipal" and "fora_do_painel" in e.alertas and not e.substituida],
            "sem_valor": sum(e.valor is None for e in ems),
            "empenhado": round(sum(emps[n].liquido for n in nums), 2),
            "liquidado": round(sum(emps[n].liquidado for n in nums), 2), "pago": round(sum(emps[n].pago for n in nums), 2),
            "recebido": round(sum(e.recebido or 0 for e in ems), 2),
            **O.tres_dados(ems, emps),
            "pago_pelo_estado": round(sum(x["pago"] for e in ems for x in e.origem_empenhos), 2),
            "com_empenho": sum(bool(e.empenhos) for e in ems), "com_entidade": sum(bool(e.entidade) for e in ems),
            "com_cnpj": sum(bool(e.cnpj) for e in ems), "com_cadastro": sum(e.cnpj in cad for e in ems),
            "com_contato": len(contato), "com_alerta": sum(any(M.ALERTAS[a][0] != "sem_dado" for a in e.alertas) for e in ems)}


MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()


def _meses(ms: list[str]) -> str:
    n = [MESES[int(m) - 1] for m in ms]
    return ", ".join(n[:-1]) + " e " + n[-1] if len(n) > 1 else "".join(n)


def _do_sistema(r: dict, est: dict, lista: dict, de: dict) -> list[dict]:
    """O que o sistema de emendas do Estado ainda não resolve: o que segue sem indicação e o local que não é a cidade de quem recebe."""
    if not de.get("inteiro"):
        return [{"t": "Emendas do Estado ainda sem destino conhecido", "n": None,
                 "p": f"A lista de {_dia(lista['data'])} soma {TT.milhoes(lista['a_definir']['valor'])} como A DEFINIR."}]
    fora = (est.get("sedes") or {}).get("fora") or {"n": 0, "valor": 0.0}
    return [
        {"t": "Emendas do Estado ainda sem indicação completa", "n": None,
         "p": f"Dos {TT.milhoes(de['total'])} que a lista da lei de {_dia(lista['data'])} deixa A DEFINIR, o sistema do Estado já dá beneficiário e local a "
              f"{TT.milhoes(de['com_destino'])}. Restam {TT.milhoes(de['falta'])}."},
        {"t": "Local Goiânia com entidade de outra cidade", "n": fora["n"],
         "p": f"O Estado registra em Goiânia {TT.milhoes(fora['valor'])} de entidades que, na Receita, têm sede em outro município. O sistema não diz por quê. "
              "Elas estão na aba, com a cidade da sede em cada linha, e têm filtro próprio."
              + (f" No sentido contrário, {TT.milhoes(de['fora_com_sede_aqui'])} de entidade com sede em Goiânia estão registrados em outra cidade."
                 if de.get("fora_com_sede_aqui") else "")},
        {"t": "Emendas do Estado lidas uma vez, sem atualização diária", "n": None,
         "p": f"O sistema das emendas do Estado (sislog.go.gov.br) recusa o robô. Beneficiário, local e valor são os do relatório de {_dia(de['de'])}, lido no navegador "
              f"em {_dia(de['lida_em'])}. Os empenhos e pagamentos do Estado continuam lidos pelo robô, todo sábado."},
    ]


def _faltas(r: dict, resumo: dict) -> list[dict]:
    """O que não tem dado e por quê, em palavras diretas."""
    ems = [e for e in r["emendas"] if e.ano == M.EXERCICIO]
    n = defaultdict(int)
    for e in ems:
        for a in e.alertas:
            n[(e.esfera, a)] += 1
    m, est, de = resumo["municipal"], r["anexo"]["versoes"][-1], r["destino"]
    trocados = [k for k, v in sorted(((r["origem"].get("estado") or {}).get("meses") or {}).get("empenhos", {}).items()) if v != "lido"]
    out = [
        {"t": "Prestação de contas de cada emenda", "n": len(ems),
         "p": "Nenhuma das três esferas publica, junto da emenda, o relatório de cumprimento do objeto. O pedido está pronto na aba Dados sem Publicação."},
        {"t": "Certidões das entidades", "n": len(ems),
         "p": "Certidão federal, trabalhista, do FGTS e municipal não têm base aberta: cada consulta é individual e pede verificação humana. O pedido das certidões apresentadas está na aba Dados sem Publicação."},
        {"t": "Emendas municipais sem empenho", "n": n[("municipal", "sem_empenho")],
         "p": "Nenhum empenho do Portal da Transparência cita o número delas; quase todas ainda estão em análise de documento no painel."},
        {"t": "Entidade municipal sem CNPJ", "n": n[("municipal", "sem_cnpj")],
         "p": "O painel da Prefeitura deixa o CNPJ em branco ou com erro nestas linhas, e ainda não há empenho que o diga."},
        *_do_sistema(r, resumo["estadual"], est, de),
        {"t": "Emenda de comissão do Congresso com destino a Goiás", "n": None,
         "p": "A lei da União traz as emendas de comissão como Nacional, sem dizer o estado. Entra na aba a parte empenhada ou paga a prefeitura, fundo ou entidade sem fins lucrativos de Goiás; o que ainda não foi empenhado não aparece."},
        {"t": "Data do empenho das emendas do Estado", "n": resumo["estadual"]["n"] - resumo["estadual"]["com_data"],
         "p": f"Os arquivos de empenho do Estado de {_meses(trocados)} trazem a tabela de pagamentos no lugar da de empenhos. Nas emendas desses "
              "meses a data vem do sistema das emendas, quando ele a traz; sem ela, a aba mostra a do primeiro pagamento. As demais ainda não têm empenho."},
        {"t": "Quem indicou cada emenda de bancada", "n": sum(e.esfera == "federal" and "BANCADA" in e.autor.upper() and not e.indicou for e in ems),
         "p": "A União publica só o nome da bancada. O parlamentar que pediu aparece nas emendas de comissão, na planilha de apoiamento, e quando o empenho do Município o escreve."},
        {"t": "Empenhos com dinheiro de emenda federal sem o número da emenda", "n": len(r["federais_sem_numero"]),
         "p": "O histórico do empenho diz que é repasse de emenda e não escreve o número nem, às vezes, o parlamentar. Estão listados no fim desta aba."},
        {"t": "Cadastro da Receita ainda não lido", "n": sum(v for (_s, a), v in n.items() if a == "sem_cadastro"),
         "p": "O CNPJ é conhecido e entrou na lista do robô do cadastro, que lê na próxima coleta."},
        {"t": "Finalidade não localizada", "n": sum(v for (_s, a), v in n.items() if a == "sem_finalidade"),
         "p": "O arquivo federal dos favorecidos diz quem recebeu e quanto, e não traz o objeto da emenda. O detalhe da emenda leva à página dela no Portal da União, com a área e a ação."},
    ]
    if m["sem_valor"]:
        out.append({"t": "Emenda municipal sem valor", "n": m["sem_valor"], "p": "A linha do painel está sem o valor."})
    return [x for x in out if x["n"] is None or x["n"]]


def contagem(d: dict) -> dict:
    """O contador da aba: as emendas do ano com alerta que não é falta de publicação."""
    com = [e for e in d["emendas"] if e.get("a") == d["ano"]]
    grave = {a["id"] for a in d["alertas"] if a["g"] == "critica"}
    indicio = {a["id"] for a in d["alertas"] if a["g"] != "sem_dado"}
    return {"n": sum(bool(indicio & set(e.get("al", []))) for e in com),
            "critica": sum(bool(grave & set(e.get("al", []))) for e in com),
            "rotulo": f"emenda(s) de {d['ano']} com alerta a conferir"}


ARQUIVO = "emendas.json"
VERSAO = 1
CAMPOS = {
    "id": "identificador da linha; emendas.html#<id> abre a emenda no painel",
    "esfera": "municipal, estadual ou federal",
    "ano": "o exercício da emenda; fica de fora quando a fonte não o escreve",
    "grupo": "sempre destino desde 25/12/2026: as federais pagas a quem só tem sede em Goiânia saíram do arquivo",
    "valor": "o valor da emenda, quando a fonte publica",
    "empenhado, liquidado, pago": "a parte da emenda na despesa do Município, já sem o que foi anulado",
    "recebido": "o que o Portal da União diz que os favorecidos receberam",
    "situacao": "a situação como o painel da Prefeitura ou o Estado escreve, na data de leitura em atualizado",
    "pago_no_painel": "o pago que o painel da Prefeitura mostra, que pode divergir da despesa",
    "fora_da_soma": "verdadeiro na emenda da lei que saiu do painel: o valor dela já está em outra emenda, e somar as duas conta duas vezes",
    "objeto_no_painel": "o objeto que o painel da Prefeitura publica, quando difere do da lei",
    "redestinacao": "o que o painel da Prefeitura escreve sobre troca de entidade, órgão, objeto ou valor",
    "quadro": "percentual da norma, total por lei para Goiás e o que falta; as emendas de Goiás fora de Goiânia não entram em resumo",
    "parlamentar": "quem enviou a emenda; na de bancada ou de comissão, o nome dela",
    "indicada_por": "comissão: os parlamentares que apoiaram o pedido, na planilha da União; bancada: o parlamentar que o empenho do Município cita",
    "finalidade": "o objeto na lei do orçamento; na estadual, o da indicação no sistema do Estado; na federal, o da parceria ou a ação do empenho",
    "datas_de_empenho": "todos os dias em que a emenda foi empenhada, pelo Município, pelo Estado ou pela União",
    "sem_data_de_empenho": "por que a data do empenho não aparece",
    "empenhos": "os empenhos do Município; historico é o que o empenho escreve",
    "empenhos_na_origem": "os empenhos do Estado ou da União; não se somam aos do Município, porque é o mesmo dinheiro em outra etapa",
    "pago_pelo_estado": "a soma dos pagamentos do Estado que citam a emenda",
    "sede_de_quem_recebe": "nas estaduais que o Estado registra em Goiânia, pelo cadastro da Receita: Goiânia, órgão do Estado ou outra cidade; nas demais, registrada em outro município",
    "municipios": "nas estaduais, o município em que o Estado registra a emenda; nas federais, os de Goiás que receberam ou tiveram empenho",
    "por_municipio": "cada município de Goiás com as emendas estaduais e federais do ano; não se soma às municipais, que são só de Goiânia",
    "alertas": "os códigos estão em alertas, com o texto de cada um",
    "entidades": "por CNPJ, o cadastro, o contato e os dirigentes da Receita; destinado e pago_ou_recebido são a parte dela nas emendas do exercício, "
                 "duas etapas do mesmo dinheiro, que não se somam; emendas traz os id das emendas dela; contato_no_espelho é o que a "
                 "entidade declarou no espelho da emenda municipal, com o processo, o documento e a data no SEI da Prefeitura; contato_em_outra_fonte é o que outra página pública traz, "
                 "com o endereço da página, e a_conferir marca o que veio de guia ou não bateu por inteiro; osc diz se é organização da sociedade civil (Lei 13.019/2014)",
}


_ESPELHO = {"te": "telefones", "em": "emails", "en": "endereco", "rs": "representante", "p": "processo_sei", "d": "documento_sei", "dt": "data",
            "df": "diferente_da_receita"}


def _outra(of: dict) -> dict:
    nome = {"te": "telefones", "em": "emails", "fo": "fonte", "u": "pagina", "dt": "lido_em", "nt": "nota"}
    x = {n: of[k] for k, n in nome.items() if k in of} | ({"a_conferir": True} if of.get("cf") else {})
    return x | ({"presidente": dict(zip(("nome", "cargo", "desde", "fonte", "pagina"), of["pr"]))} if of.get("pr") else {})


def exportar(d: dict, gerado_em: str, por_entidade: dict[str, dict] | None = None) -> dict:
    """O mesmo dado da aba com os nomes por extenso, para outro sistema ler (pedido do titular de 24/12/2026).

    Só reorganiza o que a aba já mostra: nenhuma conta nova, e o que falta na fonte fica de fora da linha."""
    esfera = {s[0]: s for s in M.ESFERAS}
    nome = {"i": "id", "a": "ano", "n": "numero", "au": "parlamentar", "en": "entidade", "c": "cnpj", "fi": "finalidade",
            "ar": "area", "si": "situacao", "pr": "processo", "ti": "tipo", "v": "valor", "ep": "empenhado",
            "lq": "liquidado", "pg": "pago", "re": "recebido", "pp": "pago_no_painel", "ob": "objeto_no_painel", "rd": "redestinacao", "al": "alertas", "h": "sha256",
            "ic": "indicada_por", "da": "datas_de_empenho", "sd": "sem_data_de_empenho", "op": "pago_pelo_estado"}
    cad = {"n": "nome", "r": "razao_social", "f": "nome_fantasia", "s": "situacao", "ds": "situacao_desde", "ab": "aberta_em",
           "na": "natureza", "cn": "cnae", "mu": "municipio", "uf": "uf", "en": "endereco", "te": "telefone", "em": "email",
           "lido": "lido_em"}
    emendas = []
    for e in d["emendas"]:
        x = {n: e[k] for k, n in nome.items() if k in e}
        x["esfera"], x["grupo"] = esfera[e["e"]], "sede" if e.get("g") == "s" else "destino"
        if e.get("su"):
            x["fora_da_soma"] = True
        if e.get("lu"):
            x["sede_de_quem_recebe"] = {"g": "Goiânia", "o": "órgão do Estado", "f": "outra cidade", "d": "registrada em outro município"}[e["lu"]]
        if e.get("ci"):
            x["municipios"] = e["ci"]
        x["empenhos"] = [{"numero": n, "parte": v} | dict(zip(
            ("data", "orgao", "credor", "documento", "valor", "anulado", "liquidado", "pago", "ultimo_pagamento"), d["empenhos"][n])) | {"historico": d["empenhos"][n][11]}
            for n, v in e.get("em", [])]
        if e.get("oe"):
            x["empenhos_na_origem"] = [{k: v for k, v in zip(("numero", "data", "valor", "credor", "documento", "objeto", "pago", "primeiro_pagamento", "ultimo_pagamento",
                                                              "sha256", "orgao"), o) if v not in ("", None)} for o in e["oe"]]
        emendas.append(x)
    entidades = {c: {n: e[k] for k, n in cad.items() if k in e} | {"responsaveis": [{"nome": q[0], "cargo": q[1], "desde": q[2]}
                                                                                     for q in e.get("q", [])]}
                 | ({"contato_no_espelho": {n: e["es"][k] for k, n in _ESPELHO.items() if k in e["es"]}} if e.get("es") else {})
                 | ({"contato_em_outra_fonte": _outra(e["of"])} if e.get("of") else {})
                 for c, e in d["entidades"].items()}
    for c, x in (por_entidade or {}).items():
        entidades.setdefault(c, {"responsaveis": []}).update({k: v for k, v in x.items() if v not in ("", [])})
    return {"versao": VERSAO, "gerado_em": gerado_em, "pagina": "https://amcjardimamerica-arch.github.io/onisciente/emendas.html",
            "exercicio": d["ano"], "atualizado": d["atualizado"], "campos": CAMPOS, "resumo": d["resumo"],
            "alertas": {a["id"]: {"titulo": a["t"], "texto": a["d"], "gravidade": a["g"]} for a in d["alertas"]},
            "faltas": [{"titulo": f["t"], "quantas": f["n"], "motivo": f["p"]} for f in d["faltas"]],
            "quadro": d.get("quadro"),
            "por_municipio": [dict(zip(("municipio", "estaduais", "valor_estaduais", "pago_pelo_estado", "federais", "recebido_da_uniao"), x)) for x in d.get("municipios") or []],
            "emendas": emendas, "entidades": entidades}
