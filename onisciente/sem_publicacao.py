"""Dados sem publicação: o dado exato a pedir para fechar cada lacuna e o ofício pronto, um por órgão.

Pedido da titular de 06/12/2026: a aba "Dados sem Publicação" (no grupo Consulta) é onde ficam os pedidos de
acesso à informação. O sistema monta a lista do que pedir e o texto de cada ofício; nada é enviado daqui, o
texto fica pronto para a titular assinar e protocolar.

A lista junta quatro origens, sem repetir o mesmo dado:

1. o registro ``config/dados_sem_publicacao.yml``: as lacunas que a investigação conhece, com o dado exato;
2. as ausências que as conferências gravam nos panoramas de cada mês;
3. os demonstrativos vencidos e não entregues (matriz de saldos no SICONFI, SIOPS e SIOPE);
4. as normas que o mapa legal e o Sileg não localizam.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

import yaml

from . import RAIZ
from .lai import ESCADA, Oficio, esfera, oficios_por_orgao, orgao_competente
from .nucleo.ausencias import FUNDAMENTO_PADRAO, Ausencia

REGISTRO = RAIZ / "config" / "dados_sem_publicacao.yml"
ASSUNTO = "Dados sem publicação: pedido de acesso à informação para a fiscalização das contas de 2024 a 2026"
AVISO = ("Nenhum pedido é enviado por aqui. Cada ofício fica pronto para quem assina conferir, assinar e "
         "protocolar no Serviço de Informação ao Cidadão do órgão.")

SAUDE = "Secretaria Municipal de Saúde de Goiânia (gestora do Fundo Municipal de Saúde)"
EDUCACAO = "Secretaria Municipal de Educação de Goiânia"
SEFIN = "Secretaria Municipal de Finanças de Goiânia (SEFIN)"


@dataclass
class Pedido:
    """Um dado a pedir, com a lacuna que ele fecha."""

    id: str
    ausencia: Ausencia
    origem: str
    tipo: str                          # registro, panorama, prazo, norma
    requisitos: list[int] = field(default_factory=list)
    competencias: list[str] = field(default_factory=list)
    cobre: list[str] = field(default_factory=list)      # o que as conferências apuram e este item já pede
    periodos: list[str] = field(default_factory=list)   # os períodos que as conferências apontaram

    @property
    def orgao(self) -> str:
        return orgao_competente(self.ausencia)

    def como_dict(self) -> dict:
        a = self.ausencia
        return {"id": self.id, "o_que_falta": a.o_que_falta, "periodo": a.periodo,
                "conferencia_impedida": a.conferencia_impedida, "onde": a.onde_deveria_estar,
                "fundamento": a.fundamento, "orgao": self.orgao, "esfera": esfera(self.orgao), "tipo": self.tipo,
                "origem": self.origem, "requisitos": list(self.requisitos), "competencias": list(self.competencias)}


def _texto(v) -> str:
    return " ".join(str(v or "").split())


def carregar_registro(caminho: Path = REGISTRO) -> list[Pedido]:
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}
    out = []
    for p in dados.get("pedidos") or []:
        a = Ausencia(o_que_falta=_texto(p["o_que_falta"]), conferencia_impedida=_texto(p["conferencia_impedida"]),
                     onde_deveria_estar=_texto(p["onde_deveria_estar"]),
                     fundamento=_texto(p.get("fundamento")) or FUNDAMENTO_PADRAO,
                     periodo=_texto(p.get("periodo")), orgao=_texto(p.get("orgao")))
        out.append(Pedido(id=p["id"], ausencia=a, origem=_texto(p.get("origem")), tipo="registro",
                          requisitos=[int(r) for r in p.get("requisitos") or []],
                          cobre=[_sem_acento(c) for c in p.get("cobre") or []]))
    return out


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").upper()


_MESES = "janeiro|fevereiro|março|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
_MES_DO_TEXTO = re.compile(rf"\b(de|em) ({_MESES}) de \d{{4}}\b", re.I)
_CONTAGEM = re.compile(r"\b\d+ (?=(locação|locacao|parceria|contrato))", re.I)


def _familia(texto: str) -> str:
    """O mesmo pedido em meses diferentes: tira o mês do texto e a contagem que cresce mês a mês (o ano fica,
    porque a conta de 2024 e a de 2025 são pedidos diferentes)."""
    return " ".join(_sem_acento(_CONTAGEM.sub("", _MES_DO_TEXTO.sub("", texto))).split())


def _orgao_canonico(nome: str) -> str:
    """Os nomes do mesmo órgão escritos de jeitos diferentes pelas fontes (com e sem acento, com a sigla depois
    do hífen ou entre parênteses, com e sem o nome da cidade) viram uma chave só."""
    t = re.sub(r"\(.*?\)", " ", _sem_acento(nome))
    t = re.split(r" - |-(?=[A-Z]+$)", t)[0]
    t = re.sub(r"[^A-Z ]", " ", t)
    return " ".join(w for w in t.split() if w != "GOIANIA")


def _nome_preferido(a: str, b: str) -> str:
    """Fica o nome escrito como o órgão se chama: com acento e com a sigla entre parênteses."""
    def nota(n: str) -> tuple:
        return (any(ord(c) > 127 for c in n), "(" in n)
    return a if nota(a) >= nota(b) else b


def _chave(a: Ausencia) -> str:
    return " ".join(f"{a.o_que_falta}|{a.periodo}".lower().split())


def _orgao_do_demonstrativo(texto: str) -> str:
    t = texto.upper()
    if "SIOPS" in t:
        return SAUDE
    if "SIOPE" in t:
        return EDUCACAO
    return SEFIN


def montar(*, panoramas: dict[str, dict] | None = None, municipio: list[dict] | None = None,
           normas: list[Ausencia] | None = None, registro: Path = REGISTRO) -> list[Pedido]:
    """A lista completa do que pedir, sem repetição, com a origem de cada item.

    O que as conferências apuram e um item do registro já pede com o dado exato (``cobre``) soma só a
    competência a esse item. O mesmo pedido em meses diferentes vira um item só, com o texto do mês mais recente
    e os períodos juntos."""
    pedidos = carregar_registro(registro)
    por_familia: dict[tuple[str, str], Pedido] = {
        (_familia(p.ausencia.o_que_falta), _orgao_canonico(orgao_competente(p.ausencia))): p for p in pedidos}

    def coberto(a: Ausencia) -> Pedido | None:
        t = _sem_acento(a.o_que_falta)
        return next((p for p in pedidos if p.tipo == "registro" and any(c in t for c in p.cobre)), None)

    def somar(p: Pedido, competencia: str = "") -> None:
        dono = coberto(p.ausencia)
        if dono is None:
            chave = (_familia(p.ausencia.o_que_falta), _orgao_canonico(orgao_competente(p.ausencia)))
            dono = por_familia.get(chave)
            if dono is None:
                por_familia[chave] = p
                pedidos.append(p)
                dono = p
            elif dono.tipo != "registro" and competencia >= max(dono.competencias or [""]):
                dono.ausencia = replace(p.ausencia)        # o texto do mês mais recente
        if competencia and competencia not in dono.competencias:
            dono.competencias.append(competencia)
        if p.ausencia.periodo and p.ausencia.periodo not in dono.periodos:
            dono.periodos.append(p.ausencia.periodo)

    campos = ("o_que_falta", "conferencia_impedida", "onde_deveria_estar", "fundamento", "periodo", "orgao", "bloco")
    for c, pan in sorted((panoramas or {}).items()):
        for a in pan.get("ausencias") or []:
            valores = {k: _texto(a.get(k)) for k in campos if a.get(k)}
            for k in ("o_que_falta", "conferencia_impedida", "onde_deveria_estar"):
                valores.setdefault(k, "")
            if not valores["o_que_falta"]:
                continue
            somar(Pedido(id=f"panorama:{len(pedidos)}", ausencia=Ausencia(**valores), tipo="panorama",
                         origem=f"Conferência do panorama ({_texto(pan.get('dominio'))})"), c)
    for m in municipio or []:
        aus = Ausencia(o_que_falta=_texto(m.get("o_que_falta")),
                       conferencia_impedida="Execução, pisos e limites do período pelo demonstrativo oficial",
                       onde_deveria_estar=_texto(m.get("onde")), fundamento=_texto(m.get("fundamento")),
                       periodo=f"prazo {m.get('prazo', '')}", orgao=_orgao_do_demonstrativo(m.get("o_que_falta", "")))
        somar(Pedido(id=f"prazo:{len(pedidos)}", ausencia=aus, tipo="prazo",
                     origem="Demonstrativo vencido e não entregue, conferido no banco"), m.get("mes") or "")
    for a in normas or []:
        somar(Pedido(id=f"norma:{len(pedidos)}", ausencia=a, tipo="norma", requisitos=[98],
                     origem="Norma do mapa legal não localizada no acervo nem no Sileg"))
    for p in pedidos:
        _juntar_periodos(p)
    _unificar_orgaos(pedidos)
    return pedidos


def _juntar_periodos(p: Pedido) -> None:
    """O período de um pedido que se repete: o acumulado mais recente ("até"), o intervalo dos meses, ou os
    exercícios juntos. O texto que nomeia um mês passa a falar de cada mês."""
    if p.tipo == "registro" or len(p.periodos) < 2:
        return
    ps = p.periodos
    if all(x.lower().startswith("até") for x in ps):
        periodo = ps[-1]
    elif all(re.fullmatch(r"\d{4}-\d{2}", x) for x in ps):
        periodo = f"{min(ps)} a {max(ps)}"
    else:
        periodo = "; ".join(ps)
    texto = _MES_DO_TEXTO.sub(lambda m: f"{m.group(1)} cada mês", p.ausencia.o_que_falta)
    p.ausencia = replace(p.ausencia, periodo=periodo, o_que_falta=texto)


def _unificar_orgaos(pedidos: list[Pedido]) -> None:
    nomes: dict[str, str] = {}
    for p in pedidos:
        o = orgao_competente(p.ausencia)
        k = _orgao_canonico(o)
        nomes[k] = _nome_preferido(nomes[k], o) if k in nomes else o
    for p in pedidos:
        o = orgao_competente(p.ausencia)
        certo = nomes[_orgao_canonico(o)]
        if certo != o:
            p.ausencia = replace(p.ausencia, orgao=certo)


def oficios(pedidos: list[Pedido], hoje: date | None = None) -> list[Oficio]:
    return oficios_por_orgao([p.ausencia for p in pedidos], ASSUNTO)


def escada() -> list[dict]:
    return [{"n": d.numero, "nome": d.nome, "fundamento": d.fundamento, "agir": d.prazo_para_agir,
             "decidir": d.prazo_para_decidir, "obs": d.observacao} for d in ESCADA]
