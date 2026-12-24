"""Requisito 335: a publicação de cada rodada sobrevive ao main mudar durante a rodada (24/12/2026).

A rodada das filas das 14h23 de 24/12/2026 perdeu o banco: outro PR juntado regerou as páginas do painel, o rebase da
publicação parou em conflito e as duas tentativas seguintes não podiam puxar com o rebase pela metade. Toda rodada que
grava o banco no main puxa com -X theirs (os trechos em conflito ficam com a versão da rodada; o painel é refeito logo
depois) e desfaz um rebase que falhe antes de tentar de novo.
"""

import glob

import yaml

from onisciente import RAIZ


def _fluxos():
    return sorted(glob.glob(str(RAIZ / ".github" / "workflows" / "onisciente-agenda-*.yml"))) + \
        [str(RAIZ / ".github" / "workflows" / "onisciente-historico.yml")]


def test_publicacao_de_cada_rodada_resolve_o_conflito_e_desfaz_o_rebase():
    vistos = 0
    for f in _fluxos():
        d = yaml.safe_load(open(f, encoding="utf-8"))
        passos = [p for job in d["jobs"].values() for p in job.get("steps", []) if "git pull --rebase" in p.get("run", "")]
        for p in passos:
            vistos += 1
            assert "git pull --rebase -X theirs origin" in p["run"], f
            assert "git rebase --abort" in p["run"], f
    assert vistos >= 8
