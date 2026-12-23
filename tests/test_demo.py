import json
from datetime import date

from rag_reforma.config import PROJECT_ROOT
from rag_reforma.demo import DailyQuota, decide_mode, load_examples, load_ready_answers


def test_quota_counts_and_stops(tmp_path):
    q = DailyQuota(tmp_path / "cota.json", limit=2)
    assert q.try_consume() and q.try_consume()
    assert not q.try_consume()
    assert q.remaining() == 0


def test_quota_resets_on_a_new_day(tmp_path):
    path = tmp_path / "cota.json"
    path.write_text(json.dumps({"data": "2000-01-01", "usadas": 99}))
    q = DailyQuota(path, limit=5)
    assert q.used() == 0 and q.try_consume()
    assert json.loads(path.read_text())["data"] == q._today() != date(2000, 1, 1).isoformat()


def test_decide_mode(tmp_path):
    q = DailyQuota(tmp_path / "c.json", limit=1)
    assert decide_mode(False, "completo", 0, 10, q) == ("trechos", None)
    assert decide_mode(True, "trechos", 0, 10, q) == ("trechos", None)
    mode, notice = decide_mode(True, "completo", 10, 10, q)
    assert mode == "trechos" and "10 perguntas" in notice
    assert decide_mode(True, "completo", 0, 10, q) == ("completo", None)
    mode, notice = decide_mode(True, "completo", 0, 10, q)
    assert mode == "trechos" and "cota" in notice


def test_examples_and_ready_answers(tmp_path):
    examples = load_examples(PROJECT_ROOT / "data" / "exemplos.yaml")
    assert len(examples) >= 5
    assert load_ready_answers(tmp_path / "nada.json") == {}
    path = tmp_path / "prontas.json"
    path.write_text(json.dumps({"respostas": [{"pergunta": examples[0], "resposta": "x"}]}))
    assert load_ready_answers(path)[examples[0]]["resposta"] == "x"
