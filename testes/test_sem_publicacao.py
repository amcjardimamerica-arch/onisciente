"""Travas da decisão L-01 (config/decisoes_usuario.yml), pedido da titular de 06/12/2026, 21:03Z.

A aba "Dados sem Publicação" fica no grupo Consulta, ao lado de Desconformidades, Secretarias e Normas; cada
lacuna do sistema diz o dado exato a pedir e vira item de ofício do órgão que guarda o dado; nada é enviado.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from onisciente import RAIZ
from onisciente import sem_publicacao as sp
from onisciente.lai import orgao_competente
from onisciente.nucleo.ausencias import Ausencia
from onisciente.telas import dados as D


def _requisitos() -> set[int]:
    ids = set()
    for nome in ("requisitos_onisciente.yml", "requisitos_ampliacao.yml"):
        d = yaml.safe_load((RAIZ / "config" / nome).read_text(encoding="utf-8"))
        lista = d.get("requisitos", d) if isinstance(d, dict) else d
        for r in lista or []:
            if isinstance(r, dict) and r.get("id") is not None:
                ids.add(int(r["id"]))
    return ids


def test_aba_fica_na_consulta_ao_lado_de_desconformidades_secretarias_e_normas():
    consulta = [p for p in D.PAGINAS if p[2] == "Consulta"]
    ids = [p[0] for p in consulta]
    assert ids[:3] == ["indicios", "secretarias", "leis"]
    assert "sem_publicacao" in ids and ids.index("sem_publicacao") == ids.index("leis") + 1
    titulo = next(p[1] for p in consulta if p[0] == "sem_publicacao")
    assert titulo == "Dados sem Publicação"
    js = (RAIZ / "onisciente" / "telas" / "estatico" / "app.js").read_text(encoding="utf-8")
    assert "T.sem_publicacao = function" in js


def test_cada_lacuna_diz_o_dado_exato_e_vira_item_de_oficio():
    pedidos = sp.carregar_registro()
    assert len(pedidos) >= 10
    conhecidos = _requisitos()
    ids = [p.id for p in pedidos]
    assert len(ids) == len(set(ids)), "id repetido no registro"
    for p in pedidos:
        a = p.ausencia
        assert len(a.o_que_falta) >= 40, (p.id, "o dado a pedir tem de ser exato, não um rótulo")
        assert a.conferencia_impedida and a.onde_deveria_estar and a.fundamento and a.orgao, p.id
        assert p.requisitos and set(p.requisitos) <= conhecidos, (p.id, p.requisitos)
        assert "—" not in a.o_que_falta + a.conferencia_impedida, p.id
    oficios = sp.oficios(pedidos)
    por_orgao = {o.destinatario: o for o in oficios}
    for p in pedidos:
        of = por_orgao[orgao_competente(p.ausencia)]
        assert p.ausencia.o_que_falta in of.texto(), p.id
    # O detalhamento da fonte vai à SEFIN e pede exatamente os códigos que a tabela do TCM-GO deixa sem ponte.
    eq = yaml.safe_load((RAIZ / "config" / "equivalencia_fontes.yml").read_text(encoding="utf-8"))
    ddd = next(p for p in pedidos if p.id == "fonte_ddd_empenho")
    codigos = re.findall(r"\b([12]\d\d)\b", ddd.ausencia.o_que_falta)
    assert {"100", "101", "103", "190"} <= set(codigos)
    for c in codigos:
        assert c not in eq["codigos"] and c[1:] in eq["sem_ponte_unica"], c
    assert "SEFIN" in orgao_competente(ddd.ausencia)


def test_conferencias_do_mes_entram_sozinhas_sem_repetir(tmp_path: Path):
    registro = tmp_path / "r.yml"
    registro.write_text(yaml.safe_dump({"pedidos": [{
        "id": "x", "o_que_falta": "Relatório do controle interno de 2025", "periodo": "2025",
        "conferencia_impedida": "c", "onde_deveria_estar": "o", "fundamento": "f",
        "orgao": "Controladoria Geral do Município de Goiânia", "requisitos": [90]}]}), encoding="utf-8")
    aus = {"o_que_falta": "Folha de pagamento por servidor", "conferencia_impedida": "piso",
           "onde_deveria_estar": "Portal", "periodo": "janeiro de 2026"}
    repetida = {"o_que_falta": "Relatório do controle interno de 2025", "conferencia_impedida": "c",
                "onde_deveria_estar": "o", "periodo": "2025"}
    panoramas = {"2026-01": {"dominio": "assistencia", "ausencias": [aus, repetida]},
                 "2026-02": {"dominio": "assistencia", "ausencias": [aus]}}
    municipio = [{"o_que_falta": "SIOPE do 5º bimestre de 2026", "prazo": "2026-11-30", "mes": "2026-10",
                  "onde": "SIOPE", "fundamento": "Lei 14.113/2020, art. 38"}]
    normas = [Ausencia(o_que_falta="Texto oficial de Decreto 963/2022", conferencia_impedida="c",
                       onde_deveria_estar="Sileg", bloco="Normas")]
    ps = sp.montar(panoramas=panoramas, municipio=municipio, normas=normas, registro=registro)
    assert [p.tipo for p in ps] == ["registro", "panorama", "prazo", "norma"]
    assert ps[0].competencias == ["2026-01"]
    assert ps[1].competencias == ["2026-01", "2026-02"]
    assert "Educação" in ps[2].orgao and "Casa Civil" in ps[3].orgao
    destinos = {o.destinatario for o in sp.oficios(ps)}
    assert len(destinos) == 4


def test_nada_e_enviado_por_aqui():
    fonte = (RAIZ / "onisciente" / "sem_publicacao.py").read_text(encoding="utf-8")
    for proibido in ("smtplib", "requests", "urllib", "http.client", "email.mime", "gmail"):
        assert proibido not in fonte, proibido
    assert "Nenhum pedido é enviado por aqui" in sp.AVISO
    for o in sp.oficios(sp.carregar_registro()):
        assert "[nome de quem assina]" in o.texto()


def test_o_mesmo_pedido_em_meses_seguidos_e_os_nomes_do_mesmo_orgao_viram_um_so(tmp_path: Path):
    registro = tmp_path / "r.yml"
    registro.write_text(yaml.safe_dump({"pedidos": [{
        "id": "folha", "o_que_falta": "A data de crédito de cada folha mensal de 2024 a 2026", "periodo": "2024 a 2026",
        "conferencia_impedida": "c", "onde_deveria_estar": "o", "fundamento": "f",
        "orgao": "Secretaria Municipal de Administração de Goiânia", "requisitos": [117],
        "cobre": ["Data de crédito da folha"]}]}), encoding="utf-8")

    def aus(texto, periodo, orgao=""):
        return {"o_que_falta": texto, "conferencia_impedida": "c", "onde_deveria_estar": "o", "periodo": periodo,
                "orgao": orgao}
    panoramas = {f"2026-0{m}": {"dominio": "assistencia", "ausencias": [
        aus(f"Receita realizada de {nome} de 2026 não publicada", f"2026-0{m}"),
        aus(f"Área, laudo e valor mensal de {m + 2} locação(ões) de imóveis", f"até 0{m}/2026", "Fundo Municipal X"),
        aus("Data de crédito da folha de cada competência", "exercício 2026"),
        aus("Prestação de contas de gestão de 2024 do Instituto", "exercício 2024",
            "Instituto De Previdencia Dos Servidores Do Municipio De Goiania - Goianiaprev"),
        aus("Comprovantes de repasse ao regime próprio", "exercício 2026",
            "Instituto de Previdência dos Servidores do Município de Goiânia (GOIANIAPREV)"),
    ]} for m, nome in ((1, "janeiro"), (2, "fevereiro"), (3, "março"))}
    ps = sp.montar(panoramas=panoramas, registro=registro)
    folha = ps[0]
    assert folha.id == "folha" and folha.competencias == ["2026-01", "2026-02", "2026-03"]
    assert not any("Data de crédito da folha de cada" in p.ausencia.o_que_falta for p in ps)
    receita = next(p for p in ps if p.ausencia.o_que_falta.startswith("Receita realizada"))
    assert receita.ausencia.o_que_falta == "Receita realizada de cada mês não publicada"
    assert receita.ausencia.periodo == "2026-01 a 2026-03"
    loc = next(p for p in ps if "locação" in p.ausencia.o_que_falta)
    assert "5 locação" in loc.ausencia.o_que_falta and loc.ausencia.periodo == "até 03/2026"
    assert len(ps) == 5
    previdencia = {p.orgao for p in ps if "Previd" in p.orgao}
    assert previdencia == {"Instituto de Previdência dos Servidores do Município de Goiânia (GOIANIAPREV)"}
    assert len([o for o in sp.oficios(ps) if "Previd" in o.destinatario]) == 1
