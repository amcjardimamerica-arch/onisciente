"""Travas da decisão G-01 do titular (24/12/2026, 21:01Z, config/decisoes_usuario.yml): nenhuma consulta paga.

Certidão da JUCEG, busca da CENSEC, cartório e registro civil não entram em tela, requisito, ofício ou relatório
como caminho; toda informação vem de fonte gratuita da internet."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]

# Marcas de consulta paga: o preço da tabela DARE, a CENSEC, a certidão da Junta e o pedido pago.
PAGAS = re.compile(r"(?i)(\bDARE\b|CENSEC|Central de Escrituras|certid[õo]es? (?:de atos arquivados |pagas? )?da (?:JUCEG|Junta)"
                   r"|certid[ãa]o da Junta|R\$ ?(?:76|77|154|157),00|pedido pago|consulta paga como)")


def _arquivos():
    for pasta, padroes in (("onisciente", ("*.py", "*.js", "*.html")), ("config", ("*.yml", "*.json")),
                           ("dominios", ("*.toml",)), ("alvos", ("*.toml",))):
        for padrao in padroes:
            yield from (RAIZ / pasta).rglob(padrao)


def test_decisao_g01_registrada():
    d = yaml.safe_load((RAIZ / "config" / "decisoes_usuario.yml").read_text(encoding="utf-8"))
    g = next(x for x in d["decisoes"] if x["id"] == "G-01")
    assert "consultas que são pagas" in g["texto_do_usuario"] and "juceg" in g["texto_do_usuario"]
    assert "Nenhuma consulta paga" in g["regra"]
    assert "testes/test_gratuidade.py" in g["travas"]


def test_nenhuma_consulta_paga_no_sistema():
    achados = []
    for f in _arquivos():
        if f.name in ("decisoes_usuario.yml", "requisitos_ampliacao.yml", "requisitos_onisciente.yml"):
            continue   # o registro guarda o que foi revogado e por quê
        for n, linha in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if PAGAS.search(linha) and "G-01" not in linha:
                achados.append(f"{f.relative_to(RAIZ)}:{n}: {linha.strip()[:120]}")
    assert not achados, "\n".join(achados)


def test_tela_das_procuracoes_indica_so_fonte_gratuita():
    from onisciente.telas import juceg as J
    grupos = {"representacoes": [{"tipo": "exterior_procurador", "raiz": "22222222"}],
              "laranjas": [{"faixa": "forte", "empresas": ["EMPRESA UM LTDA (11111111)"]}]}
    d = J.dados(grupos, {"indicios": [{"cnpj": "33333333000133"}]})
    texto = json.dumps(d, ensure_ascii=False)
    assert not PAGAS.search(texto) and "preco" not in texto and "certid" not in texto.lower()
    fontes = {f["nome"] for f in d["fontes"]}
    assert all(e["onde"] in fontes for e in d["empresas"]) and len(d["empresas"]) == 3
    assert all(m[1] in fontes for m in J.MOTIVOS.values())


def test_requisitos_nao_pedem_consulta_paga():
    reqs = yaml.safe_load((RAIZ / "config" / "requisitos_ampliacao.yml").read_text(encoding="utf-8"))
    por_id = {r["id"]: r for r in reqs}
    for i in (277, 315):
        r = por_id[i]
        assert "G-01" in r["evidencia"] and r["situacao"] == "cumprido", i
        assert not re.search(r"(?i)titular pode pedir|pedir a certid|pedida por pessoa|CENSEC|certid[ãa]o da JUCEG",
                             r["falta"] + r["requisito"]), i


def test_o_pedido_gratuito_das_procuracoes_esta_na_aba_dados_sem_publicacao():
    """A tela das procurações manda o titular à aba Dados sem Publicação para o pedido gratuito; o pedido tem de estar lá."""
    from onisciente import sem_publicacao as S
    from onisciente.telas import juceg as J
    assert any("Dados sem Publicação" in f["traz"] for f in J.FONTES_GRATUITAS)
    pedidos = S.montar()
    p = next(x for x in pedidos if x.id == "procuracoes_das_contratadas")
    assert "procuração" in p.ausencia.o_que_falta and 277 in p.requisitos
