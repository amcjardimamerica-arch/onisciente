"""Requisito 38: a dica mostra a fonte e o clique abre o original, com a cópia publicada junto quando bate.

O fluxo de publicação do painel baixa os artefatos de respostas cruas das coletas e monta o site com
``--brutos``; a cópia de uma resposta só vai junto quando o sha256 dela é a impressão digital que o banco
registrou para a fonte do número. O download só roda no GitHub Actions (rede e token); aqui fica travado o
que dá para conferir sem rede: o fluxo declara o download e passa ``--brutos``, os nomes dos artefatos são os
que a agenda guarda, a escolha dos artefatos e a publicação só das cópias que batem.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile

import yaml

from onisciente import RAIZ, brutos, site

FLUXO = RAIZ / ".github" / "workflows" / "publicar-painel.yml"


def _passos() -> list[dict]:
    return yaml.safe_load(FLUXO.read_text(encoding="utf-8"))["jobs"]["publicar"]["steps"]


def test_fluxo_do_painel_baixa_as_respostas_cruas_e_monta_com_brutos():
    fluxo = yaml.safe_load(FLUXO.read_text(encoding="utf-8"))
    assert fluxo["permissions"].get("actions") == "read"           # listar e baixar artefatos de outras execuções
    runs = [p.get("run", "") for p in _passos()]
    baixa = next(i for i, r in enumerate(runs) if "onisciente.brutos baixar" in r)
    monta = next(i for i, r in enumerate(runs) if "onisciente.site" in r)
    assert baixa < monta
    pasta = re.search(r'--destino\s+("[^"]+"|\S+)', runs[baixa]).group(1)
    assert f"--brutos {pasta}" in runs[monta]                          # a mesma pasta que o download encheu
    assert "GH_TOKEN" in (_passos()[baixa].get("env") or {})
    upload = next(i for i, p in enumerate(_passos()) if str(p.get("uses", "")).startswith("actions/upload-pages"))
    assert monta < upload


def test_artefatos_baixados_sao_os_que_a_agenda_guarda():
    nomes = brutos.nomes_dos_artefatos()
    for arq in sorted((RAIZ / ".github" / "workflows").glob("onisciente-agenda-*.yml")):
        fluxo = yaml.safe_load(arq.read_text(encoding="utf-8"))
        for job in fluxo["jobs"].values():
            for p in job.get("steps", []):
                if str(p.get("uses", "")).startswith("actions/upload-artifact") \
                        and str(p["with"]["name"]).endswith("-brutos"):
                    assert p["with"]["name"] in nomes
    assert "onisciente-agenda-diaria-brutos" in nomes and all(n.endswith("-brutos") for n in nomes)


def test_escolhe_os_mais_recentes_nao_expirados_de_cada_artefato():
    arts = [{"id": 1, "name": "a-brutos", "created_at": "2026-12-01T00:00:00Z", "size_in_bytes": 10},
            {"id": 2, "name": "a-brutos", "created_at": "2026-12-03T00:00:00Z", "size_in_bytes": 10},
            {"id": 3, "name": "a-brutos", "created_at": "2026-12-02T00:00:00Z", "size_in_bytes": 10, "expired": True},
            {"id": 4, "name": "b-brutos", "created_at": "2026-12-02T00:00:00Z", "size_in_bytes": 10 ** 12},
            {"id": 5, "name": "outro", "created_at": "2026-12-04T00:00:00Z", "size_in_bytes": 10}]
    assert [a["id"] for a in brutos.escolher(arts, ["a-brutos", "b-brutos"])] == [1, 2]   # o mais recente por último
    assert [a["id"] for a in brutos.escolher(arts, ["a-brutos"], por_nome=1)] == [2]


def test_extrai_o_zip_do_artefato_com_nomes_planos(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("msc_classe_6_0_2026-01", b"matriz")
        z.writestr("sub/../../fora", b"x")
    assert brutos.extrair(buf.getvalue(), tmp_path / "b") == 2
    assert (tmp_path / "b" / "msc_classe_6_0_2026-01").read_bytes() == b"matriz"
    assert (tmp_path / "b" / "fora").exists() and not (tmp_path / "fora").exists()


def _pagina(fontes: dict, tela: dict) -> str:
    js = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")  # noqa: E731
    return (f'<html><script type="application/json" id="d-fontes">{js(fontes)}</script>'
            f'<script type="application/json" id="d-tela">{js(tela)}</script></html>')


def _fontes(m: re.Match | None) -> dict:
    return json.loads(m.group(1))


def test_copia_do_original_vai_junto_so_quando_o_sha256_bate(tmp_path):
    bate, nao_bate = b"matriz de janeiro </script>", b"outra coisa"
    h_bate = hashlib.sha256(bate).hexdigest()
    h_registrado = hashlib.sha256(b"o que o banco registrou em fevereiro").hexdigest()
    docs = tmp_path / "docs"
    app = docs / "onisciente" / "app"
    app.mkdir(parents=True)
    fontes = {"msc:2026-01": {"r": "Matriz de janeiro", "u": "https://tesouro.gov.br/msc?m=1", "h": h_bate, "s": "azul"},
              "msc:2026-02": {"r": "Matriz de fevereiro", "u": "https://tesouro.gov.br/msc?m=2", "h": h_registrado},
              "sem": {"r": "Sem original", "n": "o original deste número não está guardado no banco"}}
    tela = {"hashes": [{"h": h_bate, "t": "resposta", "k": "msc:2026-01", "u": "https://tesouro.gov.br/msc?m=1"}]}
    (app / "index.html").write_text(_pagina(fontes, tela), encoding="utf-8")
    (app / "contas.html").write_text(_pagina({"x": {"r": "Outra", "h": h_registrado, "u": "https://y"}}, {}),
                                     encoding="utf-8")
    pasta = tmp_path / "brutos"
    pasta.mkdir()
    (pasta / "msc_classe_6_0_2026-01").write_bytes(bate)
    (pasta / "msc_classe_6_0_2026-02").write_bytes(nao_bate)          # mesmo motor e mês, conteúdo que não bate
    (pasta / "grande").write_bytes(b"0" * (brutos.LIMITE_COPIA + 1))
    saida = tmp_path / "_site"
    r = site.montar(saida, docs, pasta)
    assert r["copias"] == {"respostas": 2, "copias": 1, "fontes": 1, "paginas": 1}
    assert (saida / "originais" / h_bate).read_bytes() == bate
    assert sorted(p.name for p in (saida / "originais").iterdir()) == [h_bate]
    pagina = (saida / "index.html").read_text(encoding="utf-8")
    f = _fontes(re.search(r'id="d-fontes">(.*?)</script>', pagina, re.S))
    assert f["msc:2026-01"]["u"] == f"originais/{h_bate}" and f["msc:2026-01"]["c"] == 1
    assert f["msc:2026-01"]["o"] == "https://tesouro.gov.br/msc?m=1"   # o endereço lido continua na fonte
    assert f["msc:2026-02"] == fontes["msc:2026-02"] and f["sem"] == fontes["sem"]
    t = _fontes(re.search(r'id="d-tela">(.*?)</script>', pagina, re.S))
    assert t["hashes"][0]["u"] == f"originais/{h_bate}"
    assert (saida / "contas.html").read_text(encoding="utf-8") == (app / "contas.html").read_text(encoding="utf-8")
    # Sem a pasta das respostas cruas, nada muda (o clique abre o endereço lido).
    r2 = site.montar(tmp_path / "_site2", docs)
    assert r2["copias"] is None and not (tmp_path / "_site2" / "originais").exists()


def test_copia_publicada_tem_o_nome_que_as_telas_dao_ao_original():
    """O site publica a cópia com o mesmo caminho que as telas usam quando geram com --brutos (originais.py)."""
    from onisciente.telas import originais as og
    assert brutos.LIMITE_COPIA == og.LIMITE_COPIA
    assert og.Originais().prefixo_copia == brutos.PASTA_COPIAS + "/"
