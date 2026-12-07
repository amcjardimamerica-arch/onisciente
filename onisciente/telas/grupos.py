"""Os dados da tela Grupos e parentesco (grupos.html), a partir de ``conferencias/grupos.py``.

Cada número leva a chave da sua fonte, como no resto do painel. Um total é a soma de várias linhas: a fonte
dele abre o original da linha de maior valor (o endereço lido e o sha256 da resposta) e leva, como hash do
registro, a raiz de Merkle dos hashes de todas as linhas somadas (``rastreio.raiz_de``). Cada ligação, sinal,
indício e motivo traz as linhas de origem com o hash do registro no formato do rastreio, para conferir com
``python -m onisciente rastreio --hash``.
"""

from __future__ import annotations

from ..conferencias import grupos as G
from .base import N, limpa

LARANJAS_NA_TELA = 300
TITULOS_SINAIS = {
    "capital_baixo": "Capital baixo diante do recebido",
    "recente": "Empresa aberta pouco antes de receber",
    "inapta_recebendo": "Empresa inapta ou baixada recebendo",
    "concorrentes": "Empresas do grupo na mesma compra",
    "cnae_incompativel": "Atividade (CNAE) incompatível com o objeto",
    "endereco_residencial": "Sede com indício de endereço residencial ou virtual",
    "sancionada": "Sancionada ou impedida na data do contrato",
    "situacao_irregular": "Situação cadastral diferente de ATIVA",
    "socio_agente": "Sócio ou administrador que é agente público ou recebe como pessoa física",
    "socio_menor": "Sócio menor de idade, representado, em empresa que recebe",
    "exterior_procurador": "Sócio no exterior representado por procurador no Brasil",
    "representante_varias": "O mesmo representante legal em várias empresas",
    "representante_socio": "Representante legal que é sócio ou administrador de outra empresa",
    "representante_agente": "Representante legal que é agente público ou recebe como pessoa física",
}
TITULOS_LIGACAO = {"pessoa": "mesma pessoa no quadro", "socio_pj": "sócio pessoa jurídica",
                   "endereco": "mesmo endereço", "telefone": "mesmo telefone", "email": "mesmo correio eletrônico"}


def _coleta(o, motor: str, contem: str = "") -> tuple | None:
    """A leitura mais recente de um motor cujo alvo contém o trecho (em qualquer mês)."""
    achada = None
    for (m, _mes), linhas in o._carregar().items():
        if m != motor:
            continue
        for a, url, sha, quando, rowid in linhas:
            if contem and contem not in a:
                continue
            if achada is None or (quando or "") > (achada[3] or ""):
                achada = (a, url, sha, quando, rowid)
    return achada


def _fonte_soma(ctx, chave: str, rotulo: str, rs: list[G.Recebimento]) -> str:
    """Registra a fonte de um total: o original da linha de maior valor e a raiz das linhas somadas."""
    o = ctx.originais
    if chave in o.tabela:
        return chave
    raiz = G.resumo_hash([r.linha for r in rs])
    maior = max(rs, key=lambda r: r.valor) if rs else None
    url = sha = quando = ""
    if maior is not None:
        if maior.fonte == "goiania":
            url = maior.linha.url
        elif maior.fonte == "pncp":
            from . import originais as og
            orig = o.tabela[og.pncp(o, maior.pagador_id, maior.data[:7], maior.pagador)]
            url, sha, quando = orig.url, orig.sha256, orig.quando
        else:
            motor = {"fnde": "fnde", "fns": "fns", "transferencias": "transferencias"}.get(maior.fonte)
            achada = _coleta(o, motor, maior.cnpj if motor in ("fnde", "fns") else "") if motor else None
            if achada:
                url, sha, quando = achada[1], achada[2], achada[3]
    nota = (f"Soma de {len(rs)} linha(s) de 2024 a 2026. O clique abre o original da linha de maior valor; o hash "
            f"do registro é a raiz de Merkle dos hashes das linhas somadas (python -m onisciente rastreio --hash "
            f"confere cada linha).")
    return o.externo(chave, rotulo, url, nota=nota, sha256=sha, quando=quando, registro=raiz)


def _linhas(ls) -> list[dict]:
    vistos, out = set(), []
    for x in ls:
        if x.hash in vistos:
            continue
        vistos.add(x.hash)
        out.append({"t": x.tabela, "h": x.hash, "r": limpa(x.rotulo, 220), **({"u": x.url} if x.url else {})})
    return out


def _pessoa(p) -> dict:
    if isinstance(p, G.Pessoa):
        return {"nome": p.nome, "doc": p.mostrar, "papel": limpa(p.qualificacao, 80), "empresa": p.cnpj,
                "tipo": "socio", "l": _linhas([p.linha])}
    return {"nome": p.nome, "doc": p.cpf, "papel": limpa(p.papel, 200), "empresa": "", "tipo": "agente",
            "l": _linhas([p.linha])}


def dados(ctx, resultado: G.Resultado | None = None) -> dict:
    res = resultado if resultado is not None else G.conferir(ctx.con)
    o = ctx.originais
    nomes_fonte = {f: r for f, (r, _n) in G.FONTES.items()}
    grupos = []
    indicios = [{"a": _pessoa(i.a), "b": _pessoa(i.b), "sob": [[s, w, n] for s, w, n in i.sobrenomes],
                 "ctx": [limpa(c.split(":", 1)[-1], 200) for c in i.contextos],
                 "cor": [[c, G.TEXTO_CORROBORA.get(c, c)] for c in i.corroboracoes], "nota": i.nota, "faixa": i.faixa}
                for i in res.indicios]
    for g in res.grupos:
        por_fonte: dict[str, list[G.Recebimento]] = {}
        for r in g.recebimentos:
            por_fonte.setdefault(r.fonte, []).append(r)
        k = {f: _fonte_soma(ctx, f"grupo:{g.id}:{f}", f"{nomes_fonte[f]}: grupo {g.id} ({limpa(g.nome, 60)})", rs)
             for f, rs in por_fonte.items()}
        pagos = [r for r in g.recebimentos if G.FONTES[r.fonte][1] == "pago"]
        contr = [r for r in g.recebimentos if G.FONTES[r.fonte][1] == "contratado"]
        kp = _fonte_soma(ctx, f"grupo:{g.id}:pago", f"Pago ao grupo {g.id} ({limpa(g.nome, 60)}), todas as fontes", pagos)
        kc = _fonte_soma(ctx, f"grupo:{g.id}:contratado", f"Contratado no PNCP pelo grupo {g.id}", contr)
        membros = []
        for m in g.membros:
            rs = [r for r in g.recebimentos if r.raiz == m.raiz]
            mp = [r for r in rs if G.FONTES[r.fonte][1] == "pago"]
            mc = [r for r in rs if G.FONTES[r.fonte][1] == "contratado"]
            kcap = None
            if m.capital is not None:
                achada = _coleta(o, "cnpj", m.cnpjs[0])
                kcap = o.externo(f"cnpj:{m.cnpjs[0]}", f"Receita Federal: cadastro do CNPJ {m.cnpjs[0]}",
                                 achada[1] if achada else "", sha256=achada[2] if achada else "",
                                 quando=achada[3] if achada else "", registro=m.linha.hash,
                                 nota="Cadastro da Receita (cnpj_empresas); o hash do registro é o da linha do banco.")
            membros.append({
                "raiz": m.raiz, "cnpjs": m.cnpjs, "razao": limpa(m.razao, 120), "situacao": m.situacao,
                "desde": m.data_situacao, "abertura": m.abertura, "natureza": m.natureza,
                "capital": N(m.capital, kcap) if kcap else None, "endereco": limpa(m.endereco, 160),
                "telefone": m.telefone, "email": m.email,
                "pago": N(sum(r.valor for r in mp), _fonte_soma(ctx, f"emp:{m.raiz}:pago", f"Pago a {limpa(m.razao, 60)}", mp)),
                "contratado": N(sum(r.valor for r in mc), _fonte_soma(ctx, f"emp:{m.raiz}:contratado",
                                                                       f"Contratado no PNCP com {limpa(m.razao, 60)}", mc)),
                "l": _linhas([m.linha])})
        anos = {}
        for ano, fs in g.por_ano().items():
            anos[str(ano)] = {f: N(v, k[f]) for f, v in fs.items()}
        nomes_g = {m.raiz for m in g.membros}
        parentes = [n for n, i in enumerate(res.indicios)
                    if any(isinstance(p, G.Pessoa) and p.raiz in nomes_g for p in (i.a, i.b))]
        grupos.append({
            "id": g.id, "nome": limpa(g.nome, 120), "n": len(g.membros), "volume": round(g.volume, 2),
            "pago": N(g.total("pago"), kp), "contratado": N(g.total("contratado"), kc), "anos": anos,
            "membros": membros,
            "ligacoes": [{"tipo": x.tipo, "a": x.a, "b": x.b, "texto": limpa(x.texto, 300), "l": _linhas(x.linhas)}
                         for x in g.ligacoes],
            "pagadores": [[f, limpa(p, 120), N(v, k[f])] for f, p, v in g.pagadores()],
            "objetos": [[limpa(t, 160), N(v, _fonte_soma(ctx, f"grupo:{g.id}:todos", f"Tudo o que o grupo {g.id} "
                                                         "recebeu ou contratou", g.recebimentos))] for t, v in g.objetos()],
            "sinais": [{"tipo": s["tipo"], "titulo": TITULOS_SINAIS.get(s["tipo"], s["tipo"]), "texto": limpa(s["texto"], 400),
                        "l": _linhas(s.get("linhas") or [])} for s in g.sinais],
            "parentes": parentes})
    laranjas = [{"nome": x.pessoa.nome, "doc": x.pessoa.mostrar, "papel": limpa(x.pessoa.qualificacao, 80),
                 "empresas": [limpa(e, 120) for e in x.empresas], "nota": x.nota, "faixa": x.faixa,
                 "motivos": [{"t": limpa(t, 400), "l": _linhas(ls)} for t, ls in x.motivos]}
                for x in res.laranjas[:LARANJAS_NA_TELA]]
    representacoes = [{"tipo": x["tipo"], "titulo": TITULOS_SINAIS.get(x["tipo"], x["tipo"]), "raiz": x["raiz"],
                       "texto": limpa(x["texto"], 500), "l": _linhas(x.get("linhas") or [])}
                      for x in res.representacoes]
    cob = dict(res.cobertura)
    return {"aviso": G.AVISO, "fontes_nome": nomes_fonte, "titulos_ligacao": TITULOS_LIGACAO,
            "grupos": grupos, "indicios": indicios, "laranjas": laranjas, "total_laranjas": len(res.laranjas),
            "representacoes": representacoes,
            "por_faixa": res.por_faixa(), "laranjas_por_faixa": res.laranjas_por_faixa(),
            "cobertura": {"empresas": cob.get("empresas", 0), "pessoas": cob.get("pessoas", 0),
                          "grupos": cob.get("grupos", 0), "empresas_em_grupos": cob.get("empresas_em_grupos", 0),
                          "agentes": cob.get("agentes", {}), "nomes": cob.get("nomes_para_frequencia", 0),
                          "limiar_comum": cob.get("limiar_sobrenome_comum", 0)},
            "limites": [limpa(x, 900) for x in res.limites]}
