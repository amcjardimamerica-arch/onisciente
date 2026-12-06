"""Trava: o rastreio comprimido em partes volta inteiro, linha por linha (decisão do titular de 06/12/2026).

O rastreio.db é o SQLite de trabalho, fora do git; no ramo vão as partes de dados/onisciente/rastreio/
(onisciente/rastreio_partes.py). A remontagem tem de devolver o mesmo rastreio, com os selos íntegros, e
uma exportação sem mudança não pode regravar arquivo nenhum.
"""
from __future__ import annotations

import shutil
import sqlite3

from onisciente import rastreio, rastreio_partes

from test_rastreio import _rodar, sem_rede  # noqa: F401  (fixture)


def _conteudo(db):
    con = sqlite3.connect(db)
    try:
        tabelas = [n for (n,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {t: sorted(con.execute(f'SELECT * FROM "{t}"').fetchall(), key=repr) for t in tabelas}
    finally:
        con.close()


def _banco_com_rastreio(tmp_path):
    from test_historico import _ler_falso
    caminho = tmp_path / "historico.db"
    _rodar(caminho, ("siconfi", "sileg"), ler=_ler_falso).fechar()
    return caminho


def test_ida_e_volta_devolve_o_rastreio_linha_por_linha(tmp_path, sem_rede):
    caminho = _banco_com_rastreio(tmp_path)
    db = rastreio.caminho_do_rastreio(caminho)
    antes = _conteudo(db)
    assert antes["rastreio_selos"]
    contagem = rastreio_partes.exportar(caminho)
    pasta = rastreio_partes.pasta(caminho)
    assert (pasta / rastreio_partes.ESQUEMA).exists()
    assert {f"rastreio_selos_{d}.jsonl.gz" for d in rastreio_partes.DIGITOS} <= set(contagem)
    assert sum(n for a, n in contagem.items() if a.startswith("rastreio_selos_")) == len(antes["rastreio_selos"])
    # Sem o rastreio.db (o ramo novo), ele é remontado das partes e fica igual.
    db.unlink()
    assert rastreio_partes.refazer_se_preciso(caminho)
    assert _conteudo(db) == antes
    con = sqlite3.connect(caminho)
    assert rastreio.verificar(con)["integro"]
    con.close()


def test_exportar_de_novo_sem_mudanca_nao_regrava_nenhuma_parte(tmp_path, sem_rede):
    caminho = _banco_com_rastreio(tmp_path)
    rastreio_partes.exportar(caminho)
    datas = {a.name: a.stat().st_mtime_ns for a in rastreio_partes.arquivos(caminho)}
    rastreio_partes.exportar(caminho)
    assert {a.name: a.stat().st_mtime_ns for a in rastreio_partes.arquivos(caminho)} == datas
    assert rastreio_partes.atualizado(caminho) and not rastreio_partes.refazer_se_preciso(caminho)


def test_parte_que_mudou_refaz_o_rastreio_e_guarda_o_que_era_mais_novo(tmp_path, sem_rede):
    caminho = _banco_com_rastreio(tmp_path)
    db = rastreio.caminho_do_rastreio(caminho)
    rastreio_partes.exportar(caminho)
    # Outra cópia do ramo (outra coleta) muda as partes: o rastreio local é remontado delas.
    outro = tmp_path / "outro"
    outro.mkdir()
    shutil.copytree(rastreio_partes.pasta(caminho), outro / "rastreio")
    rodadas = outro / "rastreio" / "rastreio_rodadas.jsonl.gz"
    import gzip
    import json
    linhas = [json.loads(x) for x in gzip.open(rodadas, "rt", encoding="utf-8") if x.strip()]
    assert linhas
    shutil.copyfile(rodadas, rastreio_partes.pasta(caminho) / "rastreio_rodadas.jsonl.gz")
    assert rastreio_partes.atualizado(caminho)             # mesmo conteúdo: nada a refazer
    # Um rastreio.db gravado depois da exportação fica guardado antes de ser refeito.
    con = sqlite3.connect(db)
    con.execute("DELETE FROM rastreio_tabelas")
    con.commit()
    con.close()
    (rastreio_partes.pasta(caminho) / "rastreio_tabelas.jsonl.gz").write_bytes(
        gzip.compress(b"", mtime=0))
    assert not rastreio_partes.atualizado(caminho)
    rastreio_partes.refazer(caminho)
    assert db.with_name(db.name + rastreio_partes.SUFIXO_ANTERIOR).exists()


def test_banco_sem_a_pasta_fica_como_esta(tmp_path, sem_rede):
    caminho = _banco_com_rastreio(tmp_path)
    db = rastreio.caminho_do_rastreio(caminho)
    antes = db.stat().st_mtime_ns
    assert not rastreio_partes.comprimido(caminho)
    assert not rastreio_partes.refazer_se_preciso(caminho)
    assert db.stat().st_mtime_ns == antes
