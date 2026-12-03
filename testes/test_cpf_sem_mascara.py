"""Travas da decisão do usuário de 03/12/2026, 15:32Z (config/decisoes_usuario.yml, P-02): nenhum CPF
mascarado em nenhum item do sistema. O que a fonte publica mascarado fica registrado como dado incompleto da
fonte, com a fonte que publica o CPF inteiro; o que outra fonte publica inteiro aparece inteiro na tela."""
import re
import sqlite3

import pytest
import yaml

from onisciente import RAIZ, cpf_sem_mascara as csm

REGISTRO = RAIZ / "config" / "decisoes_usuario.yml"


def _decisao():
    dados = yaml.safe_load(REGISTRO.read_text(encoding="utf-8"))
    return {d["id"]: d for d in dados["decisoes"]}["P-02"]


def test_decisao_registrada_com_data_texto_regra_e_travas():
    d = _decisao()
    assert d["data"].startswith("2026-12-03")
    assert "O CPF não deve ser mascarado em nenhum item do sistema" in d["texto_do_usuario"]
    assert "dado essencial de fiscalização" in d["texto_do_usuario"]
    assert "Nenhum item do sistema mascara" in d["regra"]
    assert "testes/test_cpf_sem_mascara.py" in d["travas"]
    nomes = {n.split("::")[1] for n in d["travas_detalhe"]}
    assert nomes <= set(globals()), f"trava listada sem teste: {nomes - set(globals())}"


def test_a_mascara_reconhece_as_formas_de_cpf_e_nao_outras():
    for f in ("***.123.456-**", "***123456**", "***12345***", "07***.***-***", "[CPF-SUPRIMIDO]"):
        assert csm.MASCARA.search(f), f
    for f in ("***.038.0071.****", "**Por favor", "Aparecida (***)", "*******", "123.456.789-09"):
        assert not csm.MASCARA.search(f), f


def test_registro_da_fonte_tem_fonte_e_onde_buscar_inteiro():
    reg = csm.registro()
    assert reg["no_banco"]
    for f in reg["no_banco"]:
        assert f["fonte"] and f["forma"] and f["fonte_que_publica_inteiro"], f
    # O PNCP e a despesa de Goiânia publicam o CPF inteiro: não podem estar registrados como fonte mascarada.
    assert not {f["tabela"] for f in reg["no_banco"]} & {"contratos_pncp", "pncp_itens", "despesa_eventos"}


def _banco(tmp_path, linhas):
    pasta = tmp_path / "onisciente"
    pasta.mkdir()
    con = sqlite3.connect(pasta / "historico.db")
    con.execute("CREATE TABLE contratos_pncp (fornecedor_ni TEXT, fornecedor TEXT, objeto TEXT)")
    con.execute("CREATE TABLE cnpj_socios (cnpj TEXT, nome TEXT, cpf_cnpj TEXT, representante TEXT, "
                "representante_cpf TEXT)")
    for tabela, valores in linhas:
        con.execute(f"INSERT INTO {tabela} VALUES ({','.join('?' * len(valores))})", valores)
    con.commit()
    con.close()
    return pasta


def test_mascara_no_pncp_e_do_sistema_e_a_da_receita_e_da_fonte(tmp_path):
    pasta = _banco(tmp_path, [
        ("contratos_pncp", ("***.268.388-**", "FULANA DE TAL ***.268.388-**", "IPTU ***.038.0071.****")),
        ("cnpj_socios", ("12345678000195", "FULANO DE TAL", "***456789**", "", "")),
    ])
    assert csm.do_sistema(pasta) == {("contratos_pncp", "fornecedor_ni"): 1, ("contratos_pncp", "fornecedor"): 1}
    assert csm.inventario(pasta)[("cnpj_socios", "cpf_cnpj")]["da_fonte"] is True


def test_toda_mascara_do_banco_e_da_fonte_e_esta_registrada():
    if not (csm.DADOS / "historico.db").exists():
        pytest.skip("banco real ausente")
    assert csm.do_sistema() == {}


def test_nenhuma_supressao_de_cpf_na_leitura_do_diario():
    termos = yaml.safe_load((RAIZ / "config" / "termos.yml").read_text(encoding="utf-8"))
    for r in termos.get("redacao_pessoal", []):
        assert r["nome"] != "cpf" and "CPF" not in r["substituto"], r
        assert not re.search(r["padrao"], "CPF 123.456.789-09"), r
    # Nenhum código do sistema troca CPF por máscara ou supressão.
    proibidos = re.compile(r"CPF-SUPRIMIDO|\[CPF")
    for base in ("onisciente", "cadeoqueijo"):
        for p in (RAIZ / base).rglob("*.py"):
            if p.name in ("cpf_sem_mascara.py",):
                continue
            assert not proibidos.search(p.read_text(encoding="utf-8")), p


def test_tela_mostra_o_cpf_inteiro_que_outra_fonte_publica():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE contratos_pncp (fornecedor_ni TEXT, fornecedor TEXT)")
    con.execute("INSERT INTO contratos_pncp VALUES ('52998224725', 'Fulano de Tal')")
    inteiros = csm.inteiros_do_banco(con)
    # O mesmo nome e os mesmos seis do meio: mostra o inteiro, com a fonte e a forma da Receita.
    texto = csm.mostrar("FULANO DE TAL", "***982247**", inteiros)
    assert texto.startswith("529.982.247-25") and "PNCP" in texto and "***982247**" in texto
    # Outro nome com os mesmos seis do meio: não é a mesma pessoa, fica como a fonte publicou.
    assert csm.mostrar("BELTRANO DE TAL", "***982247**", inteiros) == "***982247**"
    # Já inteiro, ou CNPJ: fica como está.
    assert csm.mostrar("FULANO DE TAL", "52998224725", inteiros) == "52998224725"
    assert csm.mostrar("EMPRESA", "12345678000195", inteiros) == "12345678000195"


def test_pessoas_dos_grupos_e_das_empresas_usam_o_cpf_inteiro():
    from onisciente.conferencias import empresas, grupos
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE contratos_pncp (fornecedor_ni TEXT, fornecedor TEXT)")
    con.execute("INSERT INTO contratos_pncp VALUES ('52998224725', 'FULANO DE TAL')")
    con.execute("CREATE TABLE cnpj_socios (cnpj TEXT, nome TEXT, cpf_cnpj TEXT, identificador TEXT, "
                "qualificacao TEXT, data_entrada TEXT, representante TEXT, representante_cpf TEXT, "
                "qualificacao_representante TEXT, faixa_etaria TEXT, fonte TEXT, data_base TEXT)")
    con.execute("INSERT INTO cnpj_socios VALUES ('12345678000195', 'FULANO DE TAL', '***982247**', '2', "
                "'Sócio-Administrador', '2024-01-01', '', '***000000**', '', '5', 'receita', '2026-11')")
    p = grupos.ler_pessoas(con)[0]
    assert p.doc == "***982247**" and p.mostrar.startswith("529.982.247-25")
    socios = empresas._empresas(con)[1]
    assert socios["12345678000195"][0]["cpf_cnpj_mostrar"].startswith("529.982.247-25")
    assert empresas.pessoas_da_empresa(socios["12345678000195"])[0].mostrar.startswith("529.982.247-25")


def test_nenhum_publicado_com_mascara_do_sistema():
    """Nenhuma página ou relatório publicado mostra mascarado o CPF que o sistema já tem inteiro da mesma
    pessoa. Ficam fora as páginas antigas que transcrevem o Diário Oficial como ele publica (registradas)."""
    if not (csm.DADOS / "historico.db").exists():
        pytest.skip("banco real ausente")
    antigos = tuple(a for x in csm.registro().get("nos_publicados_antigos", []) for a in x["arquivos"])
    achados = [x for x in csm.nos_publicados() if not x["arquivo"].startswith(antigos)]
    assert achados == [], achados[:5]
