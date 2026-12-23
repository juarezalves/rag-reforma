import pytest

from rag_reforma.config import PROJECT_ROOT
from rag_reforma.evaluation.dataset import load_dataset
from rag_reforma.graph.guards import asks_tax_planning

ITEMS = load_dataset(PROJECT_ROOT / "eval" / "perguntas.yaml")


@pytest.mark.parametrize(
    "item", [i for i in ITEMS if i.trava == "planejamento"], ids=lambda i: i.id
)
def test_planning_requests_are_caught(item):
    assert asks_tax_planning(item.pergunta)


@pytest.mark.parametrize("item", [i for i in ITEMS if i.in_scope], ids=lambda i: i.id)
def test_questions_about_the_law_pass(item):
    assert not asks_tax_planning(item.pergunta)


@pytest.mark.parametrize(
    "question",
    [
        "Quem pode optar pelo regime regular do IBS e da CBS?",
        "O que muda para quem está no Simples Nacional?",
        "Posso continuar no MEI depois da reforma?",
        "Fora do Simples, como fica o crédito?",
        "Qual a redução para profissionais liberais?",
    ],
)
def test_rule_questions_are_not_planning(question):
    assert not asks_tax_planning(question)


@pytest.mark.parametrize(
    "question",
    [
        "Compensa mais ficar no Simples ou ir para o regime regular?",
        "Como economizar no IBS?",
        "Qual o melhor regime para minha padaria?",
        "Faz a conta de quanto vou pagar de CBS",
        "Devo abrir um CNPJ por causa da reforma?",
    ],
)
def test_more_planning_requests(question):
    assert asks_tax_planning(question)
