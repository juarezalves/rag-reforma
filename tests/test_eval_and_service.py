import pytest

from rag_reforma.config import PROJECT_ROOT, Settings
from rag_reforma.evaluation.dataset import load_dataset
from rag_reforma.evaluation.run import evaluate_full, evaluate_retrieval
from rag_reforma.graph.guards import PLANNING_REASON
from rag_reforma.service import ask_extractive, make_index

ITEMS = load_dataset(PROJECT_ROOT / "eval" / "perguntas.yaml")


def test_dataset_shape():
    inside = [i for i in ITEMS if i.in_scope]
    assert len(inside) >= 30 and all(i.artigos for i in inside)
    assert len({i.id for i in ITEMS}) == len(ITEMS)


def test_evaluate_retrieval_without_llm(retriever):
    report = evaluate_retrieval(ITEMS, retriever)
    s = report["resumo"]
    assert s["perguntas"] == len(ITEMS)
    assert s["trava_planejamento_acerto"] == 1.0
    assert s["trava_planejamento_falsos_positivos"] == 0
    assert 0 <= s["hit_at_k"] <= 1 and s["mrr"] is not None
    assert s["varredura_de_limiares"][0]["limiar"] == 0.01


def test_evaluate_full_with_fake_ask():
    def fake_ask(q):
        if "Imposto de Renda" in q:
            return {
                "status": "answered",
                "resposta": "x",
                "fontes": [{"source_id": "lc214", "artigo": "1"}],
            }
        return {
            "status": "answered",
            "resposta": "y",
            "fontes": [{"source_id": "lc214", "artigo": "346"}],
            "tempos": {"generate": 1.0},
        }

    report = evaluate_full(ITEMS[:2] + [i for i in ITEMS if i.id == "f01"], fake_ask)
    s = report["resumo"]
    assert s["taxa_resposta_dentro"] == 1.0
    assert s["respondidas_fora"] == ["f01"]
    assert s["citou_artigo_esperado"] == 1.0


def test_extractive_mode(retriever):
    result = ask_extractive("Quem é considerado nanoempreendedor?", retriever)
    assert result["modo"] == "trechos" and result["status"] == "answered"
    assert result["fontes"][0]["artigo"] == "26"
    assert "nanoempreendedor" in result["fontes"][0]["trecho"]
    refused = ask_extractive("Como faço para pagar menos imposto?", retriever)
    assert refused["motivo_da_recusa"] == PLANNING_REASON and refused["fontes"] == []


def test_empty_corpus_has_clear_error(tmp_path):
    with pytest.raises(RuntimeError, match="rag-reforma baixar"):
        make_index(Settings(corpus_dir=tmp_path))


def test_evaluate_full_survives_quota_errors():
    calls = []

    def flaky(q):
        calls.append(q)
        if len(calls) == 2:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return {"status": "answered", "resposta": "ok", "fontes": []}

    waits = []
    report = evaluate_full(ITEMS[:3], flaky, pause_s=8.0, sleep=waits.append)
    assert report["resumo"]["erros"] == [ITEMS[1].id]
    assert waits == [8.0, 8.0]


def test_three_identical_errors_stop_the_run():
    def broken(q):
        raise ImportError("Unable to import langchain_google_genai")

    report = evaluate_full(ITEMS, broken)
    s = report["resumo"]
    assert s["avaliadas"] == 3 and len(s["erros"]) == 3
    assert "langchain_google_genai" in s["primeiro_erro"]


def test_check_setup_points_to_the_missing_piece(monkeypatch):
    from rag_reforma.service import check_setup

    for key in ("GOOGLE_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    checks = dict((n, (ok, d)) for n, ok, d in check_setup(Settings(llm_model=None)))
    assert checks["LLM_MODEL"][0] is False

    checks = {
        n: (ok, d) for n, ok, d in check_setup(Settings(llm_model="gemini-3.5"), call_model=False)
    }
    assert checks["provedor"][0] is False

    checks = {
        n: (ok, d)
        for n, ok, d in check_setup(
            Settings(llm_model="google_genai:gemini-3.5-flash-lite"), call_model=False
        )
    }
    assert checks["chave"] == (False, "nenhuma destas no .env: GOOGLE_API_KEY, GEMINI_API_KEY")

    monkeypatch.setenv("GOOGLE_API_KEY", "abc123")
    checks = {
        n: (ok, d)
        for n, ok, d in check_setup(
            Settings(llm_model="google_genai:gemini-3.5-flash-lite"), call_model=False
        )
    }
    assert checks["chave"] == (True, "GOOGLE_API_KEY com 6 caracteres")
    assert "abc123" not in str(checks)


def test_env_file_with_bom_is_read(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("LLM_MODEL=groq:openai/gpt-oss-120b\n", encoding="utf-8-sig")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    assert Settings(_env_file=env).llm_model == "groq:openai/gpt-oss-120b"
