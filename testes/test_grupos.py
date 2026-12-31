"""Travas dos grupos empresariais, dos indícios de parentesco por sobrenome, da nota de possível laranja e da
representação legal (onisciente/conferencias/grupos.py e a tela grupos.html).

Pedidos da titular: 28/11/2026 (grupos de empresas pelos sócios e administradores, totais recebidos e para onde
vai o dinheiro) e 01/12/2026 (sobrenomes que indicam parentesco, para avaliar a condição de laranja). Tudo é
indício a conferir, com a linha de origem e o hash do registro.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

import pytest
import yaml

from onisciente import historico, rastreio
from onisciente.coletores import cnpj as coletor_cnpj
from onisciente.conferencias import grupos as G

AQUI = Path(__file__).parent
RAIZ = AQUI.parent
BANCO_REAL = RAIZ / "dados" / "onisciente" / "historico.db"
SEM = AQUI / "nao-existe.json"     # sem nomeações nem vereadores: o cruzamento fica só no banco de teste

A, B, C, D, E, F = ("11111111000101", "22222222000102", "33333333000103", "44444444000104", "55555555000105",
                    "66666666000106")
H1, H2, H3 = "77777777000107", "88888888000108", "99999999000109"
ORGAO = "01612092000123"


def _empresa(cnpj, razao, *, capital=100000.0, abertura="2010-01-01", situacao="ATIVA", telefone="",
             logradouro="", numero="", natureza="206-2 - Sociedade Empresária Limitada"):
    return {"cnpj": cnpj, "cnpj_basico": cnpj[:8], "razao": razao, "matriz": 1, "situacao": situacao,
            "data_situacao": "2010-01-01", "data_abertura": abertura, "natureza": natureza,
            "capital_social": capital, "cnae_principal": "4930202", "logradouro": logradouro, "numero": numero,
            "cep": "74000000" if logradouro else "", "telefone": telefone, "endereco": f"{logradouro}, {numero}",
            "uf": "GO", "municipio": "GOIANIA", "fonte": "teste", "data_base": "2026-11"}


def _socio(cnpj, nome, doc, qualificacao="Sócio-Administrador", *, identificador="PESSOA FISICA",
           entrada="2015-01-01", representante="", representante_cpf="", qualificacao_representante="",
           faixa="5"):
    return {"cnpj": cnpj, "nome": nome, "cpf_cnpj": doc, "identificador": identificador,
            "qualificacao": qualificacao, "data_entrada": entrada, "representante": representante,
            "representante_cpf": representante_cpf, "qualificacao_representante": qualificacao_representante,
            "faixa_etaria": faixa, "fonte": "teste", "data_base": "2026-11"}


def _inserir(con, tabela, linhas):
    for r in linhas:
        con.execute(f"INSERT INTO {tabela} ({','.join(r)}) VALUES ({','.join('?' * len(r))})", list(r.values()))


def _contrato(pid, cnpj, data, valor, objeto="Serviço de limpeza"):
    return {"pncp_id": pid, "mes": data[:7], "data_assinatura": data, "orgao_cnpj": ORGAO,
            "orgao": "SECRETARIA MUNICIPAL DE TESTE", "fornecedor_ni": cnpj, "fornecedor": cnpj, "objeto": objeto,
            "valor_global": valor, "da_pasta": 1}


def montar(con: sqlite3.Connection) -> sqlite3.Connection:
    con.executescript(historico.ESQUEMA)
    con.executescript(coletor_cnpj.ESQUEMA)
    _inserir(con, "cnpj_empresas", [
        _empresa(A, "ALFA SERVICOS LTDA", capital=1000.0, abertura="2024-06-01", telefone="6233330001",
                 logradouro="RUA UM", numero="10"),
        _empresa(B, "BETA COMERCIO LTDA", capital=500000.0),
        _empresa(C, "GAMA OBRAS LTDA"),
        _empresa(D, "DELTA ENGENHARIA LTDA"),
        _empresa(E, "EPSILON SAUDE LTDA"),
        _empresa(F, "ZETA LOGISTICA LTDA"),
        # três empresas com o mesmo telefone: com o limite de duas por contato, ele não une ninguém
        _empresa(H1, "CONTADOR CLIENTE UM LTDA", telefone="6299990000"),
        _empresa(H2, "CONTADOR CLIENTE DOIS LTDA", telefone="6299990000"),
        _empresa(H3, "CONTADOR CLIENTE TRES LTDA", telefone="6299990000"),
    ])
    _inserir(con, "cnpj_socios", [
        # A e B: a mesma pessoa (nome inteiro e os seis dígitos) no quadro das duas -> um grupo
        _socio(A, "JOAO PEREIRA KRAEMBERG", "***123456**", entrada="2024-06-01"),
        _socio(B, "JOAO PEREIRA KRAEMBERG", "***123456**", "Sócio"),
        # sobrenome raro (ZWICKER) dentro do grupo: indício de parentesco
        _socio(A, "PEDRO ZWICKER NAVES", "***333333**", "Sócio", entrada="2024-06-01"),
        _socio(B, "MARIA ZWICKER LOPES", "***222222**", "Sócio"),
        # C e D disputam a mesma compra; os sócios só dividem SILVA, o sobrenome mais comum
        _socio(C, "JOSE DA SILVA", "***444444**"),
        _socio(D, "ANA SILVA", "***555555**"),
        # homônimos: o mesmo nome com dígitos do meio diferentes não é a mesma pessoa
        _socio(E, "CARLOS HOMONIMO TESTE", "***111111**"),
        _socio(F, "CARLOS HOMONIMO TESTE", "***999999**"),
        # representação: sócio menor representado pela mãe em empresa que recebe
        _socio(C, "LUCAS MENOR ORTIGOSA", "***666666**", "Sócio Menor (Assistido/Representado)", faixa="1",
               representante="RITA MAE ORTIGOSA", representante_cpf="***777777**",
               qualificacao_representante="Mãe"),
        # sócio no exterior representado por procurador; o mesmo procurador representa sócio em E e é sócio de F
        _socio(D, "FOREIGN HOLDING SA", "", "Sócio Pessoa Jurídica Domiciliado no Exterior",
               identificador="ESTRANGEIRO", representante="PAULO PROCURADOR WEISSHEIMER",
               representante_cpf="***888888**", qualificacao_representante="Procurador"),
        _socio(E, "OUTRA HOLDING SA", "", "Sócio Pessoa Jurídica Domiciliado no Exterior",
               identificador="ESTRANGEIRO", representante="PAULO PROCURADOR WEISSHEIMER",
               representante_cpf="***888888**", qualificacao_representante="Procurador"),
        _socio(F, "PAULO PROCURADOR WEISSHEIMER", "***888888**", "Sócio"),
    ])
    _inserir(con, "contratos_pncp", [
        _contrato(f"{ORGAO}-2-000001/2025", A, "2025-03-10", 1_000_000.0),
        _contrato(f"{ORGAO}-2-000002/2024", B, "2024-05-02", 200_000.0),
        _contrato(f"{ORGAO}-2-000003/2023", B, "2023-05-02", 9_000_000.0),   # fora de 2024 a 2026
        _contrato(f"{ORGAO}-2-000004/2026", C, "2026-02-01", 300_000.0, "Obra de pavimentação"),
        _contrato(f"{ORGAO}-2-000005/2026", D, "2026-02-01", 310_000.0, "Obra de pavimentação"),
        _contrato(f"{ORGAO}-2-000006/2025", E, "2025-02-01", 50_000.0),
        _contrato(f"{ORGAO}-2-000007/2025", F, "2025-02-01", 40_000.0),
    ])
    _inserir(con, "despesa_eventos", [
        {"tipo": "pagamento", "empenho": "2025NE1", "data": "2025-04-01", "orgao": "SECRETARIA MUNICIPAL DE TESTE",
         "credor": "ALFA SERVICOS LTDA", "documento": A, "valor": 400_000.0, "elemento": "339039",
         "url": "https://exemplo.gov.br/despesa/1"},
    ])
    compra = f"{ORGAO}-1-000010/2026"
    _inserir(con, "pncp_itens", [
        {"compra_id": compra, "numero_item": 1, "orgao_cnpj": ORGAO, "descricao": "pavimentação",
         "fornecedor_ni": C},
        {"compra_id": compra, "numero_item": 2, "orgao_cnpj": ORGAO, "descricao": "pavimentação",
         "fornecedor_ni": D},
    ])
    con.commit()
    return con


def _limiares(**troca):
    cfg = G.carregar_limiares()
    cfg = {**cfg, "limiares": {**cfg["limiares"]}}
    cfg["limiares"]["max_empresas_por_contato"] = {**cfg["limiares"]["max_empresas_por_contato"], "valor": 2}
    for k, v in troca.items():
        cfg["limiares"][k] = {**cfg["limiares"][k], "valor": v}
    return cfg


@pytest.fixture(scope="module")
def res() -> G.Resultado:
    con = montar(sqlite3.connect(":memory:"))
    return G.conferir(con, limiares=_limiares(), nomeacoes=SEM, vereadores=SEM, achados_empresas=[])


def _grupo_de(res, raiz):
    return next((g for g in res.grupos if raiz in {m.raiz for m in g.membros}), None)


# ---------------------------------------------------------------------------------------------
# Grupos
# ---------------------------------------------------------------------------------------------

def test_mesma_pessoa_no_quadro_une_as_empresas_num_grupo(res):
    g = _grupo_de(res, A[:8])
    assert g is not None and {m.raiz for m in g.membros} >= {A[:8], B[:8]}
    lig = [x for x in g.ligacoes if x.tipo == "pessoa"]
    assert lig and "JOAO PEREIRA KRAEMBERG" in lig[0].texto
    assert all(len(x.hash) == 64 for x in lig[0].linhas)


def test_homonimos_com_digitos_do_meio_diferentes_nao_viram_a_mesma_pessoa(res):
    assert G.chave_pessoa("CARLOS HOMONIMO TESTE", "***111111**") != \
        G.chave_pessoa("CARLOS HOMONIMO TESTE", "***999999**")
    assert G.chave_pessoa("CARLOS HOMONIMO TESTE", "") is None          # o nome sozinho não identifica
    g = _grupo_de(res, E[:8])
    assert g is None or F[:8] not in {m.raiz for m in g.membros} or \
        all("CARLOS HOMONIMO" not in x.texto for x in g.ligacoes)
    for g in res.grupos:
        for x in g.ligacoes:
            assert "CARLOS HOMONIMO TESTE" not in x.texto


def test_contato_de_escritorio_nao_une_empresas(res):
    for raiz in (H1[:8], H2[:8], H3[:8]):
        assert _grupo_de(res, raiz) is None
    assert any("telefone" in k for k in res.cobertura["contatos_excluidos"])


def test_totais_do_grupo_por_ano_so_de_2024_a_2026(res):
    g = _grupo_de(res, A[:8])
    por_ano = g.por_ano()
    assert set(por_ano) <= {2024, 2025, 2026}
    assert por_ano[2025]["pncp"] == 1_000_000.0 and por_ano[2024]["pncp"] == 200_000.0
    assert por_ano[2025]["goiania"] == 400_000.0
    assert g.total("contratado") == 1_200_000.0 and g.total("pago") == 400_000.0
    assert g.volume == 1_200_000.0                       # o maior entre pago e contratado, sem somar os dois
    assert res.cobertura["fora_do_total"].get(f"pncp: fora de 2024 a {date.today().year}") == 1
    pag = g.pagadores()
    assert pag and pag[0][1] == "SECRETARIA MUNICIPAL DE TESTE"


def test_sinais_de_fachada_capital_baixo_e_empresa_recente(res):
    g = _grupo_de(res, A[:8])
    tipos = {s["tipo"] for s in g.sinais}
    assert {"capital_baixo", "recente"} <= tipos
    for s in g.sinais:
        assert s.get("linhas") and all(len(x.hash) == 64 for x in s["linhas"]), s


def test_socio_pessoa_juridica_liga_as_empresas():
    con = montar(sqlite3.connect(":memory:"))
    _inserir(con, "cnpj_socios", [_socio(F, "BETA COMERCIO LTDA", B[:8], "Sócio", identificador="PESSOA JURIDICA")])
    r = G.conferir(con, limiares=_limiares(), nomeacoes=SEM, vereadores=SEM, achados_empresas=[])
    g = _grupo_de(r, F[:8])
    assert g is not None and B[:8] in {m.raiz for m in g.membros}
    assert any(x.tipo == "socio_pj" for x in g.ligacoes)
    # o nome da empresa sócia nunca entra no cruzamento de sobrenomes
    assert all("BETA COMERCIO" not in (i.a.nome + i.b.nome) for i in r.indicios)


# ---------------------------------------------------------------------------------------------
# Parentesco por sobrenome
# ---------------------------------------------------------------------------------------------

def test_sobrenome_raro_no_mesmo_grupo_e_indicio_de_parentesco(res):
    i = next(i for i in res.indicios if {i.a.nome, i.b.nome} == {"PEDRO ZWICKER NAVES", "MARIA ZWICKER LOPES"})
    assert "ZWICKER" in [s for s, _w, _n in i.sobrenomes]
    assert i.nota >= 40 and i.faixa in ("medio", "forte")
    assert "mesmo_grupo" in i.corroboracoes


def test_sobrenome_comum_sozinho_nao_da_nota_alta(res):
    silva = [i for i in res.indicios if {i.a.nome, i.b.nome} == {"JOSE DA SILVA", "ANA SILVA"}]
    assert all(i.nota <= 15 for i in silva)
    s = G.Sobrenomes.de_nomes(["JOSE DA SILVA", "ANA SILVA", "PEDRO ZWICKER NAVES", "MARIA ZWICKER LOPES"],
                              G.carregar_limiares())
    assert s.peso("SILVA") <= 0.05 < s.peso("ZWICKER")
    assert G.nota_par([0.05], ["mesma_compra", "mesmo_grupo", "capital_baixo"]) <= 15


def test_prenome_nao_conta_como_sobrenome():
    assert "PEDRO" not in G.sobrenomes("PEDRO ZWICKER NAVES")
    assert "FILHO" not in G.sobrenomes("JOAO ZWICKER FILHO") and "ZWICKER" in G.sobrenomes("JOAO ZWICKER FILHO")


def test_possivel_laranja_tem_nota_motivos_e_linhas(res):
    assert res.laranjas
    for x in res.laranjas:
        assert 0 <= x.nota <= 100 and x.motivos
        for _t, linhas in x.motivos:
            assert all(len(l.hash) == 64 for l in linhas)
    pedro = next(x for x in res.laranjas if x.pessoa.nome == "PEDRO ZWICKER NAVES")
    textos = " ".join(t for t, _ in pedro.motivos)
    assert "ZWICKER" in textos


# ---------------------------------------------------------------------------------------------
# Representação legal (o que o QSA publica)
# ---------------------------------------------------------------------------------------------

def _repr(res, tipo):
    return [x for x in res.representacoes if x["tipo"] == tipo]


def test_socio_menor_representado_em_empresa_que_recebe(res):
    m = _repr(res, "socio_menor")
    assert len(m) == 1 and "LUCAS MENOR ORTIGOSA" in m[0]["texto"] and "RITA MAE ORTIGOSA" in m[0]["texto"]
    assert m[0]["raiz"] == C[:8] and all(len(x.hash) == 64 for x in m[0]["linhas"])


def test_socio_no_exterior_representado_por_procurador_no_brasil(res):
    m = _repr(res, "exterior_procurador")
    assert {x["raiz"] for x in m} == {D[:8], E[:8]}
    assert all("PAULO PROCURADOR WEISSHEIMER" in x["texto"] for x in m)


def test_o_mesmo_representante_em_varias_empresas_e_socio_de_outra(res):
    v = _repr(res, "representante_varias")
    assert len(v) == 1 and "2 empresas" in v[0]["texto"]
    s = _repr(res, "representante_socio")
    assert len(s) == 1 and "ZETA LOGISTICA" in s[0]["texto"]
    # a representação liga as empresas: o procurador é a mesma pessoa (nome e seis dígitos) em D, E e F
    g = _grupo_de(res, D[:8])
    assert g is not None and {E[:8], F[:8]} <= {m.raiz for m in g.membros}
    assert any("representante legal" in x.texto for x in g.ligacoes)
    assert any(s["tipo"] == "exterior_procurador" for s in g.sinais)


def test_consulta_da_pessoa_pelo_nome_e_seis_digitos():
    con = montar(sqlite3.connect(":memory:"))
    papeis = G.papeis_da_pessoa("PAULO PROCURADOR WEISSHEIMER", "***888888**", con)
    assert {(x["cnpj"], x["papel"]) for x in papeis} == {(D, "representante"), (E, "representante"), (F, "socio")}
    assert all(len(x["hash"]) == 64 for x in papeis)
    assert G.papeis_da_pessoa("PAULO PROCURADOR WEISSHEIMER", "***000001**", con) == []   # outro CPF, outra pessoa
    assert G.papeis_da_pessoa("PAULO PROCURADOR WEISSHEIMER", "", con) == []             # nome sozinho não basta
    indice = G.indice_de_pessoas(G.ler_pessoas(con), G.ler_empresas(con)[0])
    assert G.papeis_da_pessoa("CARLOS HOMONIMO TESTE", "***111111**", indice=indice)[0]["cnpj"] == E


def test_todo_indicio_tem_hash_do_registro_que_o_rastreio_reconhece(res):
    con = montar(sqlite3.connect(":memory:"))
    linha = dict(zip([c[0] for c in con.execute("SELECT * FROM cnpj_socios LIMIT 1").description],
                     con.execute("SELECT * FROM cnpj_socios LIMIT 1").fetchone()))
    esperado = rastreio.hash_registro("cnpj_socios", linha)
    assert any(p.linha.hash == esperado for p in res.pessoas)
    for i in res.indicios:
        assert len(i.a.linha.hash) == 64


# ---------------------------------------------------------------------------------------------
# A tela
# ---------------------------------------------------------------------------------------------

def test_tela_grupos_com_numeros_com_fonte_e_a_dois_cliques(tmp_path):
    import json
    import test_telas as T
    from onisciente.telas import gerar
    from onisciente.telas.dados import PAGINAS
    banco = T._banco(tmp_path / "historico.db")
    con = sqlite3.connect(banco)
    con.executescript(coletor_cnpj.ESQUEMA)
    montar(con)
    con.close()
    destino = tmp_path / "site"
    gerar(destino, banco=banco, panoramas={"2026-02": T.PANORAMA}, hoje=date(2026, 11, 27), entradas={})
    assert "grupos" in [p[0] for p in PAGINAS]
    assert 'href="grupos.html"' in (destino / "index.html").read_text(encoding="utf-8")   # um clique da capa
    d = T._dados(destino / "grupos.html")
    tela = d["d-tela"]
    assert tela["grupos"] and tela["representacoes"] and tela["indicios"]
    numeros = T._numeros(tela)
    assert numeros and all(n.get("f") in d["d-fontes"] for n in numeros)
    for chave, f in d["d-fontes"].items():
        if chave.startswith("grupo:") and "Soma de 0 linha" not in f["n"]:
            assert len(f.get("hr", "")) == 64 and "raiz de Merkle" in f["n"], chave
    if T.NODE:
        g = next(x for x in tela["grupos"] if A[:8] in [m["raiz"] for m in x["membros"]])
        r = T._desenhar(destino / "grupos.html", f"2026-02||g={g['id']}")
        saida = r[f"2026-02||g={g['id']}"]
        assert not saida["erros"], saida["erros"]
        html = saida["tela"]
        for trecho in ("Empresas ligadas entre si", "ALFA SERVICOS LTDA", "ZWICKER", "Quem representa os sócios",
                       "O que os dados não sustentam", f'id="g-{g["id"]}" open'):
            assert trecho in html, trecho
    json.dumps(tela)


# ---------------------------------------------------------------------------------------------
# Requisitos
# ---------------------------------------------------------------------------------------------

def test_propostas_de_requisitos_da_frente_s_tem_trava_que_existe():
    itens = yaml.safe_load((RAIZ / "config" / "requisitos_propostas" / "s-pessoas.yml").read_text(encoding="utf-8"))
    assert itens and all(i["id"] >= 300 for i in itens)
    from onisciente import requisitos
    assert requisitos.problemas_ampliacao(itens) == []
    for i in itens:
        assert i["evidencia"].strip(), i["id"]
        if i["situacao"] != "cumprido":
            assert i["falta"].strip(), i["id"]
        arquivo, _, funcao = i["trava"].partition("::")
        assert f"def {funcao}(" in (RAIZ / arquivo).read_text(encoding="utf-8"), i["id"]


# ---------------------------------------------------------------------------------------------
# O banco real
# ---------------------------------------------------------------------------------------------

@pytest.mark.skipif(not BANCO_REAL.exists(), reason="banco histórico real ausente")
def test_real_grupos_sem_homonimos_e_com_hash():
    r = G.conferir(BANCO_REAL)
    assert r.grupos, "o banco real tem empresas ligadas por sócio"
    for g in r.grupos:
        assert len(g.membros) >= 2
        for x in g.ligacoes:
            assert x.linhas and all(len(l.hash) == 64 for l in x.linhas)
            if x.tipo == "pessoa":
                assert "***000000**" not in x.texto
        for rr in g.recebimentos:
            assert rr.ano in (2024, 2025, 2026)
    # a mesma chave nunca junta dois CPFs diferentes
    por_chave = {}
    for p in r.pessoas:
        if p.ligavel and not p.pj:
            por_chave.setdefault(p.chave, set()).add(G.miolo_cpf(p.doc))
    assert all(len(v) == 1 for v in por_chave.values())
    for i in r.indicios:
        assert i.nota >= 20 and i.sobrenomes
        if max(w for _s, w, _n in i.sobrenomes) <= 0.05 and sum(w for _s, w, _n in i.sobrenomes) < 0.2:
            assert i.nota <= 15
    assert {x["tipo"] for x in r.representacoes} >= {"socio_menor", "exterior_procurador"}
