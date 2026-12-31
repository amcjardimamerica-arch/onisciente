"""Travas da decisão da titular de 07/12/2026, 10:43Z (config/decisoes_usuario.yml, P-03): todo dado de pessoa
que as fontes públicas publicam entra integral e vai ao parecer e ao site sem ser suprimido, ocultado ou
transformado; nenhuma pergunta antes de publicar nome vindo dessas fontes."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
REGISTRO = RAIZ / "config" / "decisoes_usuario.yml"

# O que o sistema usava para esconder o nome da folha: a marca de anônimo, o "um(a) sócio", o nome trocado pelo
# hash na chave do achado e a espera do sim da titular para publicar nome.
OCULTADORES = (
    re.compile(r"(?<!SOCIEDADE )\banonim", re.I),                    # "sociedade anônima" é tipo de empresa
    re.compile(r"um\(a\) \{"),
    re.compile(r"sha256\(\s*nome"),
    re.compile(r"s[oó] vai ao site com o sim", re.I),
    re.compile(r"sem o nome da pessoa", re.I),
    re.compile(r"nenhum nome, matr[ií]cula ou CPF", re.I),
    re.compile(r"s[oó] contagens", re.I),
)


def test_decisao_p03_registrada():
    d = {x["id"]: x for x in yaml.safe_load(REGISTRO.read_text(encoding="utf-8"))["decisoes"]}["P-03"]
    assert d["data"] == "2026-12-07T10:43Z"
    assert "Quero dados integrais e sem qualquer alteração" in d["texto_do_usuario"]
    assert "Faça e não em pergunte novamente de dados pessoais" in d["texto_do_usuario"]
    assert "Regra absoluta" in d["regra"] and "sem ser suprimido, ocultado" in d["regra"]
    for trava in d["travas"]:
        assert (RAIZ / trava).exists(), trava
    for detalhe in d["travas_detalhe"]:
        arquivo, funcao = detalhe.split("::")
        assert f"def {funcao}(" in (RAIZ / arquivo).read_text(encoding="utf-8"), detalhe
    assert "2026-12-07: todo dado pessoal das fontes públicas entra integral" in \
        (RAIZ / "docs" / "onisciente" / "decisoes.md").read_text(encoding="utf-8")


def test_nenhum_modulo_oculta_o_nome_ou_o_dado_da_fonte():
    achados = []
    for arquivo in sorted([*(RAIZ / "onisciente").rglob("*.py"), *(RAIZ / "onisciente").rglob("*.js")]):
        texto = arquivo.read_text(encoding="utf-8")
        for padrao in OCULTADORES:
            for m in padrao.finditer(texto):
                linha = texto.count("\n", 0, m.start()) + 1
                achados.append(f"{arquivo.relative_to(RAIZ)}:{linha}: {m.group(0)}")
    assert achados == []


def test_pessoa_fisica_da_lista_do_fnde_entra_com_o_nome():
    """O SIMAD publica os bolsistas (pessoa física, sem CNPJ) na lista de entidades: entram com o nome."""
    from onisciente.coletores import fnde
    pagina = (RAIZ / "testes" / "dados" / "federais" / "fnde_entidades_real.html").read_text(encoding="latin-1")
    nomes = [p["nome"] for p in fnde.pessoas(pagina)]
    assert "PESSOA FICTICIA 1" in nomes and "PESSOA FICTICIA 2" in nomes
    assert all(p["cnpj"] == "" for p in fnde.pessoas(pagina))
    fonte = (RAIZ / "onisciente" / "coletores" / "motores_federais.py").read_text(encoding="utf-8")
    assert 'ctx.banco.inserir("fnde_pessoas"' in fonte


def test_atos_de_pessoal_do_diario_vao_a_tela_com_o_nome():
    fonte = (RAIZ / "onisciente" / "telas" / "dados.py").read_text(encoding="utf-8")
    assert 'r.get("nome_completo")' in fonte and '"atos":' in fonte
    js = (RAIZ / "onisciente" / "telas" / "estatico" / "app.js").read_text(encoding="utf-8")
    assert "nm.atos" in js and "<th>Nome</th>" in js


# --- P-05 (31/12/2026): dado encontrado é dado coletado, também no motor do Cadê o Queijo ------------------

def test_o_texto_do_diario_fica_como_publicado():
    import sys
    sys.path.insert(0, str(RAIZ / "cadeoqueijo"))
    import filtro
    texto = ("RESOLUÇÃO CMASGyn nº 045/2026. Beneficiária: Maria de Souza, RG 1234567, NIS 123.45678.90-1, "
             "(62) 99999-1234, maria@exemplo.com.")
    [t] = filtro.processar("x", texto, filtro.Lexico())
    assert t.texto == texto


def test_a_diaria_guarda_o_nome_inteiro_do_servidor():
    import sys
    sys.path.insert(0, str(RAIZ / "cadeoqueijo"))
    import pessoal
    ato = ("Conceder diárias ao servidor FULANO CARDOSO DA ROCHA, matrícula nº 2040, CPF nº ***.111.222-**, em virtude de "
           "viagem à cidade de Brasília/DF, no dia 11")
    [d] = pessoal.analisar([{"objeto": ato}], {})["diarias"]
    assert d["nome"] == "FULANO CARDOSO DA ROCHA" and "matrícula nº 2040" in d["texto_do_ato"]


def test_nenhum_codigo_reduz_nem_apaga_o_coletado():
    for f in sorted((RAIZ / "cadeoqueijo").glob("*.py")) + sorted((RAIZ / "config").glob("*.yml")):
        t = f.read_text(encoding="utf-8")
        if f.name == "decisoes_usuario.yml":
            continue
        assert "primeiro_nome" not in t and "-SUPRIMIDO]" not in t and "redacao_pessoal" not in t and "expurgar(" not in t, f.name
