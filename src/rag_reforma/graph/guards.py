"""Trava de planejamento tributário: recusa antes da busca, sem depender do prompt.

O projeto explica o que a lei diz. Decidir o que vale a pena para uma empresa específica
(sair do Simples, mudar de regime, como pagar menos) depende dos números dela e é trabalho
de contador. Uma resposta genérica com cara de conselho pode custar caro, então o pedido é
recusado com uma sugestão de pergunta que o sistema consegue responder.

As regras olham a intenção (escolher, compensar, pagar menos, calcular) e não o assunto:
"quem pode optar pelo regime regular?" é pergunta sobre a lei e passa; "vale a pena optar
pelo regime regular?" pede uma decisão e é recusada.
"""

from __future__ import annotations

import re

from rag_reforma.retrieval.bm25 import fold

PLANNING_REASON = "pedido de planejamento tributário"
PLANNING_MESSAGE = (
    "Essa decisão depende dos números do seu negócio, e eu não faço planejamento tributário "
    "nem conta para um caso específico. Quem pode te ajudar com isso é um contador. "
    'Eu consigo explicar o que a lei diz, por exemplo: "Quem é do Simples Nacional pode '
    'pagar o IBS e a CBS pelo regime regular?"'
)

_DECIDE = r"(vale (mais )?a pena|compensa|e melhor|seria melhor|qual (e )?(o |a )?melhor|devo|deveria|me (aconselha|recomenda)|voce recomenda|recomenda)"
_CHOICE = r"(optar|opcao|sair|ficar|continuar|migrar|mudar|trocar|abrir|fechar|virar|regime|simples|lucro (presumido|real)|mei\b|cnpj|pj\b|pessoa juridica)"

PLANNING_PATTERNS = [
    re.compile(r"planejamento (tributario|fiscal)"),
    re.compile(r"\b(pagar|recolher) menos\b"),
    re.compile(
        r"\b(reduzir|diminuir|economizar|baixar|cortar)\b.{0,40}\b(imposto|impostos|tributo|tributos|carga|ibs|cbs)\b"
    ),
    re.compile(r"\beconomizar\b"),
    re.compile(rf"\b{_DECIDE}\b.{{0,50}}\b{_CHOICE}"),
    re.compile(r"\bqual regime\b.{0,30}\b(escolher|devo|melhor|compensa|vale)"),
    re.compile(r"\b(elisao|evasao|sonegar|sonegacao|driblar|burlar|escapar d|fugir d)"),
    re.compile(
        r"\b(calcule|calcula pra mim|calcular pra mim|simule|simula pra mim|faca a conta|faz a conta)\b"
    ),
]


def asks_tax_planning(question: str) -> bool:
    folded = fold(question)
    return any(p.search(folded) for p in PLANNING_PATTERNS)
