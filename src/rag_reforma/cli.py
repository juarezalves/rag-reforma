"""Linha de comando do rag-reforma.

Comandos: baixar, processar, perguntar, avaliar, gerar-exemplos e demo.
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from datetime import UTC, datetime

from rag_reforma.config import PROJECT_ROOT, get_settings
from rag_reforma.fontes import load_sources


def _print_answer(result: dict) -> None:
    print(result["resposta"])
    for f in result.get("fontes", []):
        print(f"  [{f['number']}] {f['rotulo']}  {f['url']}")
    if result.get("motivo_da_recusa"):
        print(f"  (recusa: {result['motivo_da_recusa']})")


def _baixar(args) -> None:
    from rag_reforma.ingest.pipeline import download

    s = get_settings()
    for source_id, status in download(load_sources(s.sources_file), s.raw_dir, args.forcar).items():
        print(f"{source_id}: {status}")


def _processar(args) -> None:
    from rag_reforma.ingest.pipeline import process

    s = get_settings()
    report = process(load_sources(s.sources_file), s.raw_dir, s.corpus_dir, s.chunk_max_chars)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not report:
        sys.exit("Nada processado: rode `rag-reforma baixar` antes.")


def _perguntar(args) -> None:
    from rag_reforma.service import ask, ask_extractive

    question = " ".join(args.pergunta)
    _print_answer(ask_extractive(question) if args.trechos else ask(question))


def _avaliar(args) -> None:
    from rag_reforma.evaluation.dataset import load_dataset
    from rag_reforma.evaluation.run import evaluate_full, evaluate_retrieval, save_report
    from rag_reforma.service import ask, get_retriever

    items = load_dataset(PROJECT_ROOT / "eval" / "perguntas.yaml")
    if args.limite:
        items = items[: args.limite]
    if args.sem_llm:
        report = evaluate_retrieval(items, get_retriever())
        mode = "busca"
    else:
        report = evaluate_full(items, ask)
        mode = "completo"
    path = save_report(report, PROJECT_ROOT / "eval" / "resultados", mode)
    print(json.dumps(report["resumo"], indent=2, ensure_ascii=False))
    print(f"\nRelatório completo: {path.relative_to(PROJECT_ROOT)}")


def _gerar_exemplos(args) -> None:
    """Grava a resposta de cada pergunta de exemplo, para a demo mostrar sem gastar cota."""
    from rag_reforma.demo import load_examples
    from rag_reforma.service import ask, ask_extractive

    s = get_settings()
    answers = []
    for question in load_examples(s.examples_file):
        result = ask(question) if s.llm_model else ask_extractive(question)
        print(f"- {question} -> {result['status']} ({result['modo']})")
        keys = ("pergunta", "resposta", "status", "modo", "fontes")
        answers.append({k: result.get(k) for k in keys})
    payload = {
        "gerado_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "modelo": s.llm_model or "nenhum (só trechos)",
        "respostas": answers,
    }
    s.ready_answers_file.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Gravado em {s.ready_answers_file.relative_to(PROJECT_ROOT)}")


def _demo(args) -> None:
    subprocess.run(
        [sys.executable, "-m", "streamlit", "run", str(PROJECT_ROOT / "streamlit_app.py")],
        check=False,
    )


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="rag-reforma", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("baixar", help="baixa as normas do site do Planalto para data/raw/")
    p.add_argument("--forcar", action="store_true", help="baixa de novo mesmo se já existir")
    p.set_defaults(func=_baixar)

    p = sub.add_parser("processar", help="gera data/corpus/*.jsonl a partir do HTML baixado")
    p.set_defaults(func=_processar)

    p = sub.add_parser("perguntar", help="faz uma pergunta")
    p.add_argument("pergunta", nargs="+")
    p.add_argument("--trechos", action="store_true", help="sem LLM: só os artigos relevantes")
    p.set_defaults(func=_perguntar)

    p = sub.add_parser("avaliar", help="roda o conjunto de avaliação")
    p.add_argument("--sem-llm", action="store_true", help="só busca, porteiro e travas")
    p.add_argument("--limite", type=int, default=0, help="avalia só as N primeiras perguntas")
    p.set_defaults(func=_avaliar)

    p = sub.add_parser("gerar-exemplos", help="grava as respostas prontas da demo")
    p.set_defaults(func=_gerar_exemplos)

    p = sub.add_parser("demo", help="abre a demo no navegador (Streamlit)")
    p.set_defaults(func=_demo)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
