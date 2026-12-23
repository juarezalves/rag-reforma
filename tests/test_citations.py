from rag_reforma.graph.citations import is_abstention, unsupported_numbers, validate_answer
from rag_reforma.ingest.corpus import Chunk
from rag_reforma.retrieval.search import Hit


def hit(artigo: str, texto: str) -> Hit:
    chunk = Chunk(
        id=f"lc214:{artigo}:1",
        source_id="lc214",
        sigla="LC 214/2025",
        artigo=artigo,
        rotulo=f"LC 214/2025, art. {artigo}",
        caminho="",
        url=f"https://x#art{artigo}",
        texto=texto,
    )
    return Hit(chunk, 1.0)


HITS = [
    hit(
        "346",
        "Art. 346. Em relação aos fatos geradores ocorridos de 1º de janeiro a 31 de dezembro de 2026, a CBS será cobrada mediante aplicação da alíquota de 0,9% (nove décimos por cento).",
    ),
    hit(
        "260",
        "Art. 260. Poderá ser deduzido redutor social no valor de R$ 600,00 (seiscentos reais), por mês.",
    ),
    hit("347", "Art. 347. A alíquota da CBS será reduzida em 0,1 (um décimo) ponto percentual."),
]


def test_valid_answer_keeps_citations():
    answer, cites, removed = validate_answer(
        "Em 2026 a CBS é de 0,9% [1]. Há redutor de R$ 600 por mês [2].", HITS
    )
    assert [c.artigo for c in cites] == ["346", "260"]
    assert "0,9%" in answer and not removed


def test_invented_rate_is_cut():
    answer, cites, removed = validate_answer(
        "A CBS em 2026 é de 0,9% [1]. A alíquota total será de 26,5% [1].", HITS
    )
    assert "26,5%" not in answer and "0,9%" in answer
    assert removed and removed[0].startswith("número fora dos trechos (26,5%)")
    assert [c.artigo for c in cites] == ["346"]


def test_number_must_be_in_the_cited_excerpt():
    answer, cites, _ = validate_answer("O redutor é de R$ 600 [1].", HITS)
    assert answer == "" and cites == []


def test_years_and_percentage_points():
    assert unsupported_numbers("Vale para 2026.", [HITS[0].chunk.texto]) == []
    assert unsupported_numbers("Vale para 2027.", [HITS[0].chunk.texto]) == ["2027"]
    assert unsupported_numbers("Cai 0,1 ponto percentual.", [HITS[2].chunk.texto]) == []
    assert unsupported_numbers("A redução é de 60 por cento.", [HITS[2].chunk.texto]) == [
        "60 por cento"
    ]


def test_invalid_citation_drops_the_sentence():
    answer, cites, removed = validate_answer("Certo [1]. Inventado [7].", HITS)
    assert answer == "Certo [1]." and len(cites) == 1
    assert removed[0].startswith("citação inexistente")


def test_grouped_citations():
    answer, cites, _ = validate_answer("Ver [1, 3] e [2-3].", HITS)
    assert answer == "Ver [1][3] e [2][3]."
    assert [c.number for c in cites] == [1, 2, 3]


def test_abstention_token():
    assert is_abstention("NAO_SEI")
    assert is_abstention("NÃO_SEI")
    assert not is_abstention("Não sei se entendi, mas a CBS é de 0,9% [1].")
