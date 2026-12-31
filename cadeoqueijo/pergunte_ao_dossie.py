#!/usr/bin/env python3
"""Q5 — a pergunta ao dossiê, pronta para levar à avaliação externa (decisão A-01).
Uso: python3 cadeoqueijo/pergunte_ao_dossie.py "sua pergunta"
Monta o mesmo dossiê do domingo e grava, num arquivo só, a pergunta, o roteiro e o dossiê. Não chama modelo."""
import hashlib, sys
from datetime import date
from pathlib import Path
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "cadeoqueijo"))
from avaliacao_dominical import ROTEIRO, dossie


def main():
    if len(sys.argv) < 2:
        print('uso: pergunte_ao_dossie.py "pergunta"'); return 2
    pergunta = sys.argv[1]
    texto, _ = dossie(date.today())
    destino = RAIZ / "relatorios" / "perguntas"
    destino.mkdir(exist_ok=True)
    arq = destino / f"{date.today().isoformat()}_{hashlib.sha256(pergunta.encode()).hexdigest()[:8]}.md"
    arq.write_text(f"# Pergunta\n{pergunta}\n\nResponda apenas a ela, com selo e norma por extenso.\n\n"
                   f"# Roteiro\n{ROTEIRO}\n\n# Dossiê\n{texto}\n", encoding="utf-8")
    print(f"registrado em {arq.relative_to(RAIZ)}, pronto para a avaliação externa")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
