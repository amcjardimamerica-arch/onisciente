"""Trava: a leitura de uma URL nunca levanta exceção (docstring de base.ler). Em 03/12/2026 a sondagem do
Balanço Geral de Goiânia caiu inteira porque o servidor cortou o PDF no meio do corpo (IncompleteRead, que
não é OSError); a resposta cortada tem de virar falha descrita, como as outras."""
import http.client

from onisciente.coletores import base


class _Cortada:
    status = 200

    def read(self):
        raise http.client.IncompleteRead(b"%PDF-1.4 parte", 1000)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_resposta_cortada_vira_falha_descrita(monkeypatch):
    monkeypatch.setattr(base.urllib.request, "urlopen", lambda *a, **k: _Cortada())
    lida = base.ler("https://exemplo.gov.br/arquivo.pdf")
    assert lida.ok is False and "IncompleteRead" in lida.erro
