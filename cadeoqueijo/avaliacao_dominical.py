#!/usr/bin/env python3
"""Dossiê dominical das contas, às 6h de domingo em Goiânia (9h UTC).

O sistema levanta e confere por regra fixa; a avaliação é feita fora dele, no Duet (decisão A-01 do usuário,
31/12/2026: "avaliação deve ser feita de forma externa no duet"). Este script não chama modelo nenhum: ele monta o
dossiê e o roteiro da avaliação, prontos para levar.

Regra de calendário:
  - todo domingo: o que foi lançado na semana;
  - primeiro domingo após o encerramento de um mês com verificação mensal concluída: a competência consolidada,
    além da semana.

Uso: python3 cadeoqueijo/avaliacao_dominical.py [AAAA-MM-DD simulada]
Saída: relatorios/avaliacao_dominical/AAAA-MM-DD.md
"""
from __future__ import annotations
import json, sys
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
REL = RAIZ / "relatorios"
SAIDA = REL / "avaliacao_dominical"
MARCA_EXTERNA = "AVALIACAO_EXTERNA"      # onisciente/conferencias/heranca.py lê esta marca
sys.path.insert(0, str(RAIZ / "cadeoqueijo"))
from util import ler_json


def competencia_a_consolidar(hoje: date) -> str | None:
    """Primeiro domingo estritamente posterior ao fim do mês anterior."""
    primeiro_do_mes = hoje.replace(day=1)
    dias_desde_virada = (hoje - primeiro_do_mes).days
    if hoje.weekday() == 6 and dias_desde_virada < 7:
        anterior = primeiro_do_mes - timedelta(days=1)
        comp = f"{anterior:%Y-%m}"
        if (REL / "mensal" / f"verificacao_{comp}.json").exists():
            return comp
    return None


def dossie(hoje: date) -> tuple[str, dict]:
    consolidado = ler_json(REL / "achados_consolidados_2026.json", {})
    dupla = ler_json(REL / "dupla_etapa_2026.json", {})
    prec = ler_json(RAIZ / "referencias" / "transparencia"
                    / "precedentes.json", {"itens": []})
    semana_ini = (hoje - timedelta(days=7)).isoformat()
    novos_prec = [p for p in prec["itens"]
                  if p.get("capturado_em", "") >= semana_ini][:8]
    comp = competencia_a_consolidar(hoje)
    partes = [
        f"DOSSIÊ SEMANAL — domingo {hoje.isoformat()}",
        f"Consolidado do exercício: {consolidado.get('total')} achados — "
        f"{consolidado.get('por_severidade')} | selos "
        f"{consolidado.get('por_selo')} | documentos requisitados: "
        f"{consolidado.get('documentos_requisitados')}",
        f"Dupla etapa: {dupla.get('convergiram')} convergiram, "
        f"{dupla.get('divergiram')} divergiram, "
        f"{dupla.get('indisponiveis')} indisponíveis (de "
        f"{dupla.get('acionados')} acionados).",
    ]
    if comp:
        v = ler_json(REL / "mensal" / f"verificacao_{comp}.json", {})
        partes.append(
            f"CONSOLIDAÇÃO MENSAL DEVIDA — competência {comp} "
            f"({v.get('mes')}): {v.get('total_achados')} achados — "
            f"{v.get('por_severidade')} | selos {v.get('por_selo')} | "
            f"execução {v.get('execucao_do_mes')} | publicação do Diário "
            f"{v.get('publicacao_do_mes')}. Achados do mês: "
            + "; ".join(f"[{a['codigo']}|{a['selo']}] {a['titulo']}"
                        for a in v.get("achados", [])))
    if novos_prec:
        partes.append("Precedentes de outros estados capturados na semana "
                      "(direcionam pesquisa, não fundamentam parecer): "
                      + "; ".join(f"{p['titulo']} ({p['fonte']})"
                                  for p in novos_prec))
    top = [a for a in consolidado.get("achados", [])
           if a.get("severidade") == "critica"][:8]
    partes.append("Críticos vigentes: " + "; ".join(
        f"[{a['codigo']}|{a['selo']}] {a['titulo']}" for a in top))
    ele = ler_json(RAIZ / "referencias" / "eleitoral" / "cruzamentos.json",
                   None)
    if ele:
        partes.append("SEÇÃO FINAL — FASE ELEITORAL (Q3: só ao fim, para "
                      "economizar tokens; sempre INDICIÁRIA): "
                      + json.dumps(ele.get("resumo", {}),
                                   ensure_ascii=False)[:800])
    return "\n\n".join(partes), {"competencia_consolidada": comp,
                                 "precedentes_novos": len(novos_prec)}


ROTEIRO = """Você é assessor jurídico de fiscalização da assistência \
social de Goiânia, com rigor de auditor de tribunal de contas e de promotor. \
Avalie o dossiê e produza a AVALIAÇÃO DOMINICAL em markdown, com:
1. Juízo consolidado da semana (e do mês, se houver consolidação devida) — \
o que piorou, o que estagnou, o que os selos permitem afirmar em peça.
2. Três providências prioritárias para a semana, cada uma com a norma por \
extenso que a sustenta.
3. EVOLUÇÃO: proponha exatamente UM parâmetro novo de detecção, viável com \
os dados já coletados, com nome, gatilho determinístico e norma por extenso \
— será registrado em metodologia/EVOLUCAO.md para avaliação humana.
4. Se houver precedentes listados, diga qual merece estudo para replicação \
em Goiânia e por quê — sem tratá-lo como fundamento de parecer.
Regras invioláveis: só desconformidade; selo antes de qualquer afirmação; \
em peça, use apenas o confirmado por dupla via; norma por extenso; sem \
jurisprudência e sem doutrina; indício de sobrepreço é indício; nada é \
peça processual sem revisão de advogado, Artigo 32 da Lei 8.906/1994; \
trilhas SEMASDH e CMASGyn sempre separadas."""


def main():
    hoje = (date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1
            else date.today())
    texto, meta = dossie(hoje)
    SAIDA.mkdir(parents=True, exist_ok=True)
    destino = SAIDA / f"{hoje.isoformat()}.md"
    cab = (f"# Avaliação dominical — {hoje.isoformat()}\n\n"
           f"Competência consolidada neste domingo: "
           f"{meta['competencia_consolidada'] or 'nenhuma (domingo comum)'} · "
           f"precedentes novos na semana: {meta['precedentes_novos']}\n\n")
    corpo = (f"**{MARCA_EXTERNA}**: dossiê pronto. A avaliação é feita fora do sistema, no Duet "
             "(decisão A-01).\n\n## Dossiê\n\n```\n" + texto + "\n```\n\n## Roteiro da avaliação\n\n"
             + ROTEIRO + "\n")
    destino.write_text(cab + corpo, encoding="utf-8")
    print(f"  dossiê dominical: {destino.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
