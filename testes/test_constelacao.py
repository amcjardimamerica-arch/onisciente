"""Travas da tela Constelação e Mosaico (pedido da titular de 21/12/2026: implantar o modelo de layout e, ao
selecionar um órgão, o mosaico da direita mostrar todos os contratos daquele órgão por volume financeiro)."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from onisciente.linguagem import METAFORA
from onisciente.telas import constelacao as C

ESTATICO = C.ESTATICO


def _paginas():
    comum = {"competencias": ["2026-01", "2026-02"], "gerado_em": "2026-12-21",
             "secretarias": [{"id": "11111111000111", "nome": "Secretaria Municipal de Saude", "funcao": "10",
                              "pasta": False}],
             "funcoes": {"10": "Saúde"}}
    contratos = [
        ["C1", "2026-01", "11111111000111", "EMPRESA PEQUENA LTDA", "22222222000122", "Objeto pequeno",
         {"v": 10.5, "f": "x"}, "", 0, "", "", "K1"],
        ["C2", "2026-02", "11111111000111", "EMPRESA GRANDE LTDA", "33333333000133", "Objeto grande",
         {"v": 1000.25, "f": "x"}, "", 0, "", "", "K2"],
        ["C3", "2026-02", "11111111000111", "EMPRESA MEDIA LTDA", "44444444000144", "Objeto médio",
         {"v": 300.0, "f": "x"}, "", 0, "", "", "K3"],
    ]
    paginas = {"precos": {"contratos": contratos},
               "origem": {"especies": [{"nome": "ISS", "esfera": "municipal"}],
                          "meses": {"2026-01": {"a": [[0, "livre", 5.0]], "b": [["livre", "10", 4.0]],
                                                "fv": [["1500", "Livres", "livre", 5.0, 4.0]]}}},
               "secretarias": {"execucao": {"10": {"2026-01": {"emp": {"v": 4.0}, "liq": {"v": 3.0},
                                                               "pago": {"v": 2.0}}}}},
               "grupos": {"grupos": []}, "pisos": {"por_c": {}}, "leis": {"regras": [], "normas": []}}
    fichas = [{"codigo": "F1", "familia": "PRC", "titulo": "Preço acima, CNPJ 33.333.333/0001-33",
               "gravidade": "alta", "como_esta": "Na fonte 1500.", "secretarias": ["11111111000111"],
               "cs": ["2026-02"], "tema": "precos", "etapa": "contratacao", "condicao": "alerta"},
              {"codigo": "S1", "familia": "SYS", "titulo": "Falha de leitura", "gravidade": "media",
               "tema": "sistema", "etapa": "", "condicao": "sem_dado", "cs": []}]
    return comum, paginas, fichas


def _banco():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE contratacoes_pncp (pncp_id TEXT, modalidade TEXT, objeto TEXT)")
    con.execute("CREATE TABLE pncp_contratos_detalhe (contrato_id TEXT, compra_id TEXT)")
    con.executemany("INSERT INTO contratacoes_pncp VALUES (?,?,?)",
                    [("K1", "Dispensa", "x"), ("K2", "Pregão - Eletrônico", "x"), ("K3", "Leilão - Eletrônico", "x")])
    con.executemany("INSERT INTO pncp_contratos_detalhe VALUES (?,?)", [("C1", "K1"), ("C2", "K2"), ("C3", "K3")])
    return con


def test_contratos_vao_com_o_valor_da_fonte_e_a_modalidade_publicada_no_pncp():
    comum, paginas, fichas = _paginas()
    d = C.dados(comum, paginas, fichas, _banco())
    por_id = {c[7]: c for c in d["cont"]}
    assert set(por_id) == {"C1", "C2", "C3"}
    assert por_id["C2"][4] == 1000.25 and por_id["C1"][4] == 10.5      # o valor como a fonte publicou
    assert d["mods"][por_id["C1"][6]] == "Dispensa"
    assert d["mods"][por_id["C2"][6]] == "Pregão eletrônico"
    assert d["mods"][por_id["C3"][6]] == "Leilão eletrônico"            # fora da lista do modelo: entra no fim
    assert len(d["mods"]) == len(d["modc"]) == len(C.MODALIDADES) + 1
    assert d["orgs"] == ["Secretaria Municipal de Saude"] and d["omap"] == [0]
    assert d["meses"] == ["2026-01", "2026-02"]


def test_contrato_sem_contratacao_de_origem_fica_sem_modalidade_no_pncp():
    comum, paginas, fichas = _paginas()
    d = C.dados(comum, paginas, fichas, None)
    assert {d["mods"][c[6]] for c in d["cont"]} == {"Sem modalidade no PNCP"}


def test_fichas_levam_etapa_gravidade_meses_cnpj_e_fonte_e_deixam_de_fora_as_falhas_do_sistema():
    comum, paginas, fichas = _paginas()
    d = C.dados(comum, paginas, fichas, _banco())
    assert len(d["fichas"]) == 1
    f = d["fichas"][0]
    assert f[0] == C.ETAPAS.index("contratacao") and f[2] == 1 and f[3] == "precos"
    assert f[4] == [0] and f[5] == [1] and f[8] == ["33333333000133"] and f[9] == ["1500"] and f[11] == "F1"


def test_ao_selecionar_um_orgao_o_mosaico_mostra_todos_os_contratos_por_volume_financeiro():
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    org = js[js.index(" org:(oi)=>{"):js.index(" emp:(cn)=>{")]
    assert "o.ct.slice().sort((x,y)=>y[4]-x[4])" in org          # do maior para o menor valor
    assert "children:ct.map(" in org and "contratos:ct" in org     # um bloco por contrato e a lista inteira
    assert "o.ct.push(c)" in js                                    # cada órgão guarda todos os seus contratos
    assert "function tabelaContratos(" in js and "ct.map((c,i)=>" in js


def test_a_pagina_leva_os_dados_e_nao_tem_travessao_nem_metafora():
    comum, paginas, fichas = _paginas()
    texto = C.html(C.dados(comum, paginas, fichas, _banco()))
    m = re.search(r"const D=(\{.*?\});\n</script>", texto, re.S)
    assert m and json.loads(m.group(1).replace("<\\/", "</"))["cont"]
    sem_d3 = texto.replace((ESTATICO / "d3.v7.min.js").read_text(encoding="utf-8"), "")
    assert "—" not in sem_d3
    for parte in ("corpo.html", "constelacao.js", "constelacao.css"):
        assert not METAFORA.search((ESTATICO / parte).read_text(encoding="utf-8")), parte


def test_a_constelacao_e_a_entrada_e_toda_tela_leva_a_ela(tmp_path):
    """Decisão L-02 da titular (22/12/2026, config/decisoes_usuario.yml): o painel só com o desenho novo. A
    Constelação e Mosaico é a entrada (index.html); toda tela de detalhe leva a ela pela marca e pelas abas; o
    endereço antigo constelacao.html leva à entrada; e a entrada lista todas as telas de detalhe, por aba, a um
    clique (o menu Telas e as telas da aba no cabeçalho do mosaico). Revoga a ligação de 21/12/2026, que só
    punha a Constelação como mais uma tela no rodapé da Consulta."""
    pagina = (Path(C.__file__).parent / "pagina.py").read_text(encoding="utf-8")
    assert '<a class="marca" href="index.html"' in pagina and 'f"index.html#{aid}"' in pagina and 'src="escudo.webp"' in pagina
    corpo = (ESTATICO / "corpo.html").read_text(encoding="utf-8")
    assert "<!--TOPO-->" in corpo and "<!--CONSULTA-->" in corpo          # o topo é o de pagina.topo (L-03)
    assert "Painel completo" not in corpo                                   # nada leva ao desenho antigo
    comum, paginas, fichas = _paginas()
    comum["paginas"] = [{"id": i, "titulo": i.title(), "grupo": "x", "pergunta": "y"} for i in
                        ("panorama", "origem", "pisos", "tempo", "licitacao", "empresas", "precos", "grupos",
                         "juceg", "trilha", "pessoal", "contas", "transparencia", "indicios", "secretarias",
                         "leis", "emendas", "portal", "sem_publicacao")]
    d = C.dados(comum, paginas, fichas, None)
    C.escrever(tmp_path, d, comum)
    entrada = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "Constelação e Mosaico" in entrada
    for p in comum["paginas"]:
        assert f'href="{p["id"]}.html"' in entrada, p["id"]
    assert [t[0] for t in d["telas"]["contratacao"]] == ["licitacao", "empresas", "precos"]
    assert [t[0] for t in d["telas"]["cruzamento"]] == ["grupos", "juceg"]
    assert "Procurar por hash" in entrada and "Pareceres mensais" in entrada and "Rastreio por hash" in entrada
    for h in ('href="../index.html"', 'href="../banco/index.html"', 'href="../ux/estudo_ux.md"'):
        assert h in entrada, h                       # como no rodapé das telas; site.py troca no site publicado
    antigo = (tmp_path / "constelacao.html").read_text(encoding="utf-8")
    assert 'url=index.html' in antigo and 'location.replace("index.html"+location.search+location.hash)' in antigo
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    assert "history.replaceState(null,'','#'+id)" in js and "addEventListener('hashchange'" in js
    assert "function telasDet(id)" in js and "${telasDet(a.id)}" in js


def test_a_selecao_fora_da_constelacao_e_refeita_com_o_periodo_novo():
    """Revisão de 21/12/2026: o órgão escolhido que some do período não pode ficar com os contratos do anterior."""
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    assert "S.sel=n||S.sel" not in js
    assert "S.sel=n||(f?f(S.sel):null)" in js
    refaz = js[js.index("const REFAZ={"):js.index("};", js.index("const REFAZ={"))]
    for tipo in ("esp", "cat", "fonte", "fun", "org", "emp", "grupo", "tema", "etapa", "sec", "piso", "norma", "area"):
        assert f"{tipo}:n=>NO." in refaz, tipo


def test_texto_das_fontes_entra_escapado_no_html():
    """Revisão de 21/12/2026: empresa, objeto, ficha e norma vêm das fontes e nunca entram como HTML."""
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    assert "const E=s=>String(s??'').replace(/[&<>\"']/g" in js
    for trecho in ("<b>${E(tt(c[2]))}</b>", "${E(c[5])}", "<div>${E(f.tit)}<small>", "${E(f.txt)}",
                   "<b>${E(n.nome)}</b>", "<b>${E(d.data.nome)}</b>", "<h3>${E(n?n.nome:a.nome)}</h3>"):
        assert trecho in js, trecho
    for cru in ("${f.tit}", "${f.txt}", "<b>${n.nome}</b>", "<b>${d.data.nome}</b>", "${c[5]}"):
        assert cru not in js, cru


def test_escolher_outro_ponto_limpa_a_lista_do_bloco_e_o_filtro_fica_na_entrada_do_mosaico():
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    assert "function selecionar(n,centra){S.sel=n;S.pilha=[];S.lista=null;" in js
    assert "g.attr('data-o',apaga?.25:1);" in js and "attr('data-o')||1" in js


def test_mosaico_abre_dois_niveis_seguidos_e_os_pisos_dizem_o_mes_de_referencia():
    """Revisão de 21/12/2026: a pilha do mosaico guarda a profundidade relativa ao recorte já aberto, e os
    medidores dos pisos, que são da competência mais recente, dizem que mês é esse."""
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    assert "S.pilha.push({data:g.data,depth:g.depth});" in js
    assert "S.pilha[S.pilha.length-1].depth" not in js
    assert "const PISOS_EM=D.pisos_ref?" in js and "Pisos e tetos apurados em ${E(PISOS_EM)}" in js
    comum, paginas, fichas = _paginas()
    paginas["pisos"] = {"por_c": {"2026-01": {"medidas": [{"titulo": "Saúde", "percentual": {"v": 18.1}, "limite": 15,
                                                            "tipo": "minimo", "situacao": "cumpre"}]},
                                  "2026-02": {"medidas": []}}}
    d = C.dados(comum, paginas, fichas, None)
    assert d["pisos_ref"] == "2026-01" and d["pisos"][0][1] == 18.1


def test_fornecedor_sem_documento_tem_chave_propria_e_os_grupos_dizem_que_valem_todo_o_periodo():
    """Revisão de 21/12/2026: dois fornecedores sem documento publicado não se fundem, e o volume dos grupos,
    que soma 2024 a 2026, diz que não muda com o período escolhido."""
    comum, paginas, fichas = _paginas()
    paginas["precos"]["contratos"][0][4] = ""
    paginas["precos"]["contratos"][2][4] = ""
    d = C.dados(comum, paginas, fichas, None)
    por_id = {c[7]: c for c in d["cont"]}
    assert por_id["C1"][3] == "" and por_id["C3"][3] == ""                  # o documento como a fonte publicou
    assert por_id["C1"][8] == "nome:EMPRESA PEQUENA LTDA" and por_id["C3"][8] == "nome:EMPRESA MEDIA LTDA"
    assert por_id["C2"][8] == "33333333000133"
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    assert "let e=emps.get(c[8]);" in js and "o.emps.set(c[8]," in js and "no:()=>NO.emp(c[8])" in js
    assert "emps.get(c[3])" not in js
    assert js.count("todo o período coletado (2024 a 2026)") == 2


def test_sem_mes_no_banco_a_tela_avisa_em_vez_de_quebrar():
    """Revisão de 22/12/2026: site gerado antes da primeira coleta (meses vazios) não pode quebrar a página."""
    d = C.dados({"competencias": [], "secretarias": [], "funcoes": {}}, {}, [], None)
    assert d["meses"] == [] and d["cont"] == []
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    assert "if(!D.meses.length){$('#palco').innerHTML=" in js
    assert "else{tamanho();$('#per').textContent=" in js
    assert "addEventListener('resize',()=>{if(!D.meses.length)return;" in js


def test_contrato_mais_novo_que_a_ultima_competencia_entra_no_painel():
    """Revisão de 22/12/2026: o contrato do PNCP de um mês sem competência fiscal ainda entra, até o mês da geração."""
    comum, paginas, fichas = _paginas()
    paginas["precos"]["contratos"].append(["C4", "2026-12", "11111111000111", "EMPRESA NOVA LTDA", "55555555000155",
                                           "Objeto novo", {"v": 7.0, "f": "x"}, "", 0, "", "", "K4"])
    paginas["precos"]["contratos"].append(["C5", "2027-01", "11111111000111", "EMPRESA FUTURA LTDA", "66666666000166",
                                           "Objeto futuro", {"v": 9.0, "f": "x"}, "", 0, "", "", "K5"])
    d = C.dados(comum, paginas, fichas, None)
    assert d["meses"][-1] == "2026-12"                    # gerado em 21/12/2026: nada depois de dezembro
    assert "C4" in {c[7] for c in d["cont"]} and "C5" not in {c[7] for c in d["cont"]}


def test_banda_vazia_do_inicio_mostra_aviso_e_nao_quebra_o_mosaico():
    """Revisão de 22/12/2026: mês com contratos e sem execução deixa uma banda vazia no Início."""
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    assert ".data(h.value?h.leaves():[])" in js and "Nada neste período" in js


def test_mostrar_todas_as_empresas_na_contratacao_mostra_todas():
    """Revisão de 22/12/2026: o botão "todas" (S.qt = 0) não pode voltar ao limite de 260."""
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    assert "topEmp(S.qt||260)" not in js and "topEmp((S.qt??260)||Infinity)" in js


def test_decisao_l02_registrada():
    """A decisão da titular de 22/12/2026 (o painel só com o desenho novo) fica no registro, com o texto dela, a
    regra, o que revoga e as travas que a defendem; cada trava listada existe."""
    import yaml
    raiz = Path(C.__file__).resolve().parents[2]
    d = {x["id"]: x for x in yaml.safe_load((raiz / "config" / "decisoes_usuario.yml").read_text(encoding="utf-8"))
         ["decisoes"]}["L-02"]
    assert "Não quero o design antigo" in d["texto_do_usuario"] and "Faça apenas com o novo" in d["texto_do_usuario"]
    assert "index.html" in d["regra"] and "Nenhuma função das telas antigas sai" in d["regra"]
    assert d["revoga"] and d["travas_detalhe"]
    for trava in d["travas_detalhe"]:
        arq, nome = trava.split("::")
        assert f"def {nome}(" in (raiz / arq).read_text(encoding="utf-8"), trava


def test_o_recorte_vai_e_volta_entre_as_telas_e_as_abas():
    """Revisão do PR 27: o mês e a secretaria escolhidos numa tela de detalhe seguem pelas abas até a Constelação
    (o mês fecha o período dela) e voltam nos links de detalhe; as abas das etapas contam pelos temas da etapa,
    como a Constelação, e não pela soma das telas (a Execução traz temas da liquidação e do pagamento)."""
    js = (ESTATICO / "constelacao.js").read_text(encoding="utf-8")
    assert "const Q=new URLSearchParams(location.search),QS=Q.get('s')||''" in js
    assert "if(D.meses.indexOf(Q.get('c'))>=0)S.b=D.meses.indexOf(Q.get('c'))" in js
    assert js.index("S.b=D.meses.indexOf(Q.get('c'))") < js.index("let A=soma()")      # antes de somar o período
    assert "(QS?'&s='+encodeURIComponent(QS):'')" in js
    app = (Path(C.__file__).parent / "estatico" / "app.js").read_text(encoding="utf-8")
    moldura = app[app.index("function atualizarMoldura()"):app.index("function desenhar()")]
    assert "L.contarEtapas(IND, S.c, S.s, C.etapas || [], null)" in moldura
    assert "'index.html' + qs() + '#' + a.dataset.aba" in moldura


def test_toda_variavel_de_cor_usada_nas_telas_existe():
    """Conferência no site publicado de 22/12/2026: o triângulo de Preço e entrega saía preto porque pedia uma
    variável de cor que não existe mais (--agua, do tempo da metáfora do rio); e o botão Recorte, escondido no
    computador, aparecia porque .bt passava por cima do hidden."""
    est = Path(C.__file__).parent / "estatico"
    css = "".join((est / f).read_text(encoding="utf-8") for f in ("app.css", "topo.css"))
    js = (est / "app.js").read_text(encoding="utf-8")
    definidas = set(re.findall(r"(--[a-z0-9-]+)\s*:", css)) | {"--alto-topo", "--c"}   # do app.js; --c, a cor da etapa, de pagina.py
    usadas = set(re.findall(r"var\((--[a-z0-9-]+)", css + js))
    assert usadas <= definidas, usadas - definidas
    assert ".bt[hidden]{display:none}" in css


def test_no_celular_a_tabela_vira_cartao_com_celula_em_bloco():
    """Requisito 321 (verificação de 23/12/2026): no celular a tabela vira cartões e cada célula é um bloco, com o
    rótulo em cima; a célula longa (Receita Federal, com selos) não é espremida em itens lado a lado."""
    css = (Path(C.__file__).parent / "estatico" / "app.css").read_text(encoding="utf-8")
    i = css.index(".t.cartoes thead{display:none}")
    bloco = css[css.rindex("@media", 0, i):css.index("\n}", i)]
    assert "max-width:640px" in bloco
    assert re.search(r"\.t\.cartoes td\{display:block", bloco)
    assert not re.search(r"\.t\.cartoes td\{display:flex", bloco)
    assert re.search(r"\.t\.cartoes td::before\{[^}]*display:block", bloco)


def test_a_entrada_tem_icone_e_nao_pede_favicon_inexistente(tmp_path):
    """Requisito 323 (verificação de 23/12/2026): a página inicial declara o escudo como ícone, como as demais
    telas; sem ele o navegador pedia /favicon.ico, que não existe, e o console da entrada registrava erro 404."""
    comum, paginas, fichas = _paginas()
    d = C.dados(comum, paginas, fichas, None)
    C.escrever(tmp_path, d, comum)
    entrada = (tmp_path / "index.html").read_text(encoding="utf-8")
    cabeca = entrada[:entrada.index("</head>")]
    assert '<link rel="icon" href="escudo.webp" type="image/webp">' in cabeca
    assert (Path(C.__file__).parent / "estatico" / "escudo.webp").exists()


def test_a_descricao_saiu_de_cima_do_grafico_e_a_busca_foi_para_o_pe():
    """Pedido do titular de 01/01/2027: sem a faixa de título e descrição sobre a trilha, o gráfico começa no topo do
    quadro; a busca por CNPJ fica embaixo, à direita, do lado oposto ao da legenda."""
    js, css, corpo = ((ESTATICO / n).read_text(encoding="utf-8") for n in ("constelacao.js", "constelacao.css", "corpo.html"))
    assert "cartao" not in js + css + corpo and "da trilha'" not in js
    assert "H=r.height-TL;" in js and 'class="busca" id="busca"' in js
    canto, leg = (css.split(f"\n{c}{{", 1)[1].split("}", 1)[0] for c in (".canto", ".leg"))
    assert "right:12px;bottom:106px" in canto and "left:12px;bottom:106px" in leg
    assert "empenhou mais do que recebeu',1]" in js          # o anel vermelho, que só a descrição explicava, está na legenda


def test_a_marca_e_oni_azul_sciente_amarelo_e_a_barra_nao_tem_o_guia():
    """Decisão L-05 do titular (01/01/2027)."""
    from onisciente.telas import pagina
    css = (ESTATICO.parent / "topo.css").read_text(encoding="utf-8")
    barra = pagina.topo([], "inicio", "")
    assert '<span class="nm">Oni<span>sciente</span></span>' in barra and "Guia" not in barra
    assert ".marca .nm{" in css and "color:#0E1C52" in css and ".marca .nm span{color:#B57C05}" in css
    inicio = C.html({}, {"paginas": []})
    assert ">Guia<" not in inicio and inicio.index('id="menu-telas"') < inicio.index('id="abreCons"') < inicio.index("</details>", inicio.index('id="menu-telas"'))
