"""Trava: os fluxos que gravam o banco guardam o rastreio e as partes e não enviam banco grande demais.

O GitHub recusa arquivo acima de 100 MiB, e um envio recusado perde a rodada inteira. Todo fluxo do
grupo onisciente-banco confere o tamanho de cada .db e de cada parte comprimida antes do commit: acima de
95 MB, sobe os bancos como artefato da execução, escreve no resumo qual arquivo passou e falha sem tentar
o push. As partes do banco (precos.db e sancoes.db, onisciente/partes.py) entram no mesmo commit do banco.
Acima de 70 MB, a guarda avisa no resumo, para o arquivo ser dividido antes de chegar ao limite.

Desde 06/12/2026, por decisão do titular (docs/onisciente/decisoes.md), o rastreio por hash vai ao ramo
comprimido em partes (dados/onisciente/rastreio/, onisciente/rastreio_partes.py): cada fluxo exporta as
partes antes da guarda, a guarda confere as partes e pula o rastreio.db (o SQLite de trabalho, fora do
git), e o envio tira o rastreio.db do índice e adiciona a pasta inteira.
"""
import os
import re
import subprocess
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
GRANDE = "steps.tamanho.outputs.grande"


def _fluxos_do_banco():
    for p in sorted((RAIZ / ".github" / "workflows").glob("*.yml")):
        dados = yaml.safe_load(p.read_text(encoding="utf-8"))
        if (dados.get("concurrency") or {}).get("group") == "onisciente-banco":
            yield p, dados


def _passos(dados):
    for job in dados["jobs"].values():
        yield job["steps"]


def test_todo_fluxo_do_banco_tem_a_guarda_de_tamanho_e_adiciona_o_rastreio():
    fluxos = list(_fluxos_do_banco())
    assert len(fluxos) >= 7
    for p, dados in fluxos:
        for passos in _passos(dados):
            ids = {s.get("id"): i for i, s in enumerate(passos)}
            assert "tamanho" in ids, p.name
            exporta = [i for i, x in enumerate(passos)
                       if "python -m onisciente.rastreio_partes exportar dados/onisciente/historico.db" in str(x.get("run", ""))]
            assert exporta and exporta[0] < ids["tamanho"], p.name                     # as partes antes da guarda
            guarda = passos[ids["tamanho"]]
            assert "95000000" in guarda["run"] and "GITHUB_STEP_SUMMARY" in guarda["run"], p.name
            assert "grande=1" in guarda["run"] and "dados/onisciente/*.db" in guarda["run"], p.name
            assert "70000000" in guarda["run"], p.name                                 # o aviso antes do limite
            assert "dados/onisciente/despesa/*.jsonl.gz" in guarda["run"], p.name
            assert "dados/onisciente/rastreio/*.jsonl.gz" in guarda["run"], p.name     # cada parte do rastreio
            # O passo que publica (o último que faz commit e push; o boletim da coleta em andamento, que só
            # envia relatorios/onisciente/boletim_coleta.md de outra cópia do ramo, vem antes e não conta).
            envios = [i for i, s in enumerate(passos) if "git commit" in str(s.get("run", ""))
                      and "git push" in str(s.get("run", ""))]
            assert envios, p.name
            commit = [envios[-1]]
            assert not any(re.search(r"git add[^\n]*dados/onisciente", passos[i]["run"]) for i in envios[:-1]), p.name
            for i in commit:
                assert ids["tamanho"] < i, p.name
                assert f"{GRANDE} != '1'" in passos[i].get("if", ""), p.name        # não envia se passou
                laco = re.search(r"for f in ([^;]+); do\s+\[ ! -f \"\$f\" \] \|\| git add \"\$f\"", passos[i]["run"])
                assert laco, p.name
                assert set(laco.group(1).split()) >= {f"dados/onisciente/{n}.db"
                                                      for n in ("precos", "sancoes", "series")}
                assert "dados/onisciente/rastreio.db" not in laco.group(1), p.name    # o SQLite de trabalho não vai
                envio = passos[i]["run"]
                assert "git rm -q --cached --ignore-unmatch dados/onisciente/rastreio.db" in envio, p.name
                assert "git add -A dados/onisciente/rastreio" in envio, p.name        # as partes do rastreio
                assert "git add -A dados/onisciente/despesa" in passos[i]["run"], p.name   # a despesa comprimida
            artefato = [i for i, s in enumerate(passos) if str(s.get("uses", "")).startswith("actions/upload-artifact")
                        and f"{GRANDE} == '1'" in s.get("if", "")]
            assert artefato and ids["tamanho"] < artefato[0] < commit[0], p.name
            assert "dados/onisciente/*.db" in passos[artefato[0]]["with"]["path"], p.name
            assert "dados/onisciente/rastreio/" in passos[artefato[0]]["with"]["path"], p.name
            falha = [i for i, s in enumerate(passos) if f"{GRANDE} == '1'" in s.get("if", "")
                     and "exit 1" in str(s.get("run", ""))]
            assert falha and falha[0] > ids["tamanho"], p.name


def _rodar_guarda(pasta: Path, tamanhos: dict[str, int]) -> tuple[str, str]:
    p, dados = next(_fluxos_do_banco())
    passos = next(_passos(dados))
    script = next(s for s in passos if s.get("id") == "tamanho")["run"].replace("${{ github.run_id }}", "123")
    (pasta / "dados" / "onisciente").mkdir(parents=True)
    for nome, t in tamanhos.items():
        (pasta / "dados" / "onisciente" / nome).parent.mkdir(parents=True, exist_ok=True)
        with open(pasta / "dados" / "onisciente" / nome, "wb") as f:
            f.truncate(t)                                   # arquivo esparso: não ocupa o disco
    saida, resumo = pasta / "saida", pasta / "resumo"
    subprocess.run(["bash", "-e", "-c", script], cwd=pasta, check=True,
                   env={**os.environ, "GITHUB_OUTPUT": str(saida), "GITHUB_STEP_SUMMARY": str(resumo)})
    ler = (lambda x: x.read_text(encoding="utf-8") if x.exists() else "")
    return ler(saida), ler(resumo)


def test_a_guarda_aponta_o_banco_grande_e_deixa_passar_o_normal(tmp_path):
    saida, resumo = _rodar_guarda(tmp_path / "normal", {"historico.db": 31_285_248, "precos.db": 48_312_320,
                                                        "sancoes.db": 19_054_592, "rastreio.db": 16_801_792})
    assert "grande=1" not in saida and resumo == ""
    saida, resumo = _rodar_guarda(tmp_path / "grande", {"historico.db": 96_000_000, "rastreio.db": 20_000_000})
    assert "grande=1" in saida
    assert "historico.db" in resumo and "rastreio.db" not in resumo and "onisciente-bancos-123" in resumo


def test_a_guarda_avisa_acima_de_70_mb_sem_parar_o_envio(tmp_path):
    saida, resumo = _rodar_guarda(tmp_path / "aviso", {"historico.db": 31_000_000, "precos.db": 75_000_000})
    assert "grande=1" not in saida
    assert "precos.db passou de 70 MB" in resumo and "historico.db" not in resumo


def test_a_guarda_confere_cada_parte_do_rastreio_e_pula_o_sqlite_de_trabalho(tmp_path):
    # O rastreio.db de trabalho não vai ao ramo: mesmo acima de 95 MB, não para o envio.
    saida, resumo = _rodar_guarda(tmp_path / "trabalho", {"historico.db": 48_000_000, "rastreio.db": 160_000_000,
                                                          "rastreio/rastreio_selos_0.jsonl.gz": 2_800_000})
    assert "grande=1" not in saida and "rastreio.db" not in resumo
    # Uma parte do rastreio acima de 95 MB para o envio.
    saida, resumo = _rodar_guarda(tmp_path / "parte", {"historico.db": 48_000_000,
                                                       "rastreio/rastreio_selos_a.jsonl.gz": 96_000_000})
    assert "grande=1" in saida and "rastreio_selos_a.jsonl.gz" in resumo
