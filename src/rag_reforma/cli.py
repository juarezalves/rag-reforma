"""Linha de comando do rag-reforma.

Comandos: baixar, importar, processar, checar, perguntar, avaliar, comparar, pagina,
gerar-exemplos e demo.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import subprocess
import sys
import warnings
from datetime import UTC, datetime
from pathlib import Path

from rag_reforma.config import PROJECT_ROOT, get_settings
from rag_reforma.fontes import load_sources


def _print_answer(result: dict) -> None:
    print(result["resposta"])
    for f in result.get("fontes", []):
        print(f"  [{f['number']}] {f['rotulo']}  {f['url']}")
    if result.get("motivo_da_recusa"):
        print(f"  (recusa: {result['motivo_da_recusa']})")


def _baixar(args) -> None:
    from rag_reforma.ingest.pipeline import download, raw_path

    s = get_settings()
    sources = load_sources(s.sources_file)
    status = download(sources, s.raw_dir, args.forcar)
    for source_id, line in status.items():
        print(f"{source_id}: {line}")
    failed = [src for src in sources if status.get(src.id, "").startswith("FALHOU")]
    if failed:
        print('\nPlano B: abra cada link no navegador, salve com Ctrl+S ("Página da Web, somente')
        print('HTML") e rode `rag-reforma importar <fonte> <arquivo>`:')
        for src in failed:
            print(f"  {src.id}: {src.url}")
            print(f"      rag-reforma importar {src.id} caminho/do/arquivo.htm")
            print(f"      (ou salve direto como {raw_path(s.raw_dir, src)})")


def _importar(args) -> None:
    from rag_reforma.ingest.pipeline import DownloadError, import_file

    s = get_settings()
    sources = {src.id: src for src in load_sources(s.sources_file)}
    if args.fonte not in sources:
        sys.exit(f"Fonte desconhecida: {args.fonte}. Use uma de: {', '.join(sources)}")
    try:
        print(f"{args.fonte}: {import_file(s.raw_dir, sources[args.fonte], Path(args.arquivo))}")
    except (DownloadError, FileNotFoundError) as exc:
        sys.exit(str(exc))


def _processar(args) -> None:
    from rag_reforma.ingest.pipeline import process

    s = get_settings()
    report = process(load_sources(s.sources_file), s.raw_dir, s.corpus_dir, s.chunk_max_chars)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not any(key != "_avisos" for key in report):
        sys.exit("Nada processado: rode `rag-reforma baixar` antes.")


def _perguntar(args) -> None:
    from rag_reforma.service import ask, ask_extractive

    question = " ".join(args.pergunta)
    _print_answer(ask_extractive(question) if args.trechos else ask(question))


def _print_checks(checks) -> bool:
    for name, ok, detail in checks:
        print(f"  [{'ok' if ok else 'FALHA'}] {name}: {detail}")
    return all(ok for _, ok, _ in checks)


def _require_llm() -> None:
    """Confere a configuração do modelo antes de gastar tempo com a rodada inteira."""
    from rag_reforma.service import check_setup

    print("Conferindo o modelo...")
    if not _print_checks(check_setup(get_settings())):
        sys.exit("\nCorrija o item com FALHA e rode de novo (ou `rag-reforma checar`).")
    print()


def _checar(args) -> None:
    from rag_reforma.ingest.corpus import load_chunks
    from rag_reforma.service import check_setup

    s = get_settings()
    chunks = load_chunks(s.corpus_dir)
    print(f"  [{'ok' if chunks else 'FALHA'}] corpus: {len(chunks)} trechos em {s.corpus_dir}")
    print(f"  [ok] reranker: {s.reranker_model}, reordena {s.rerank_candidates}")
    ok = _print_checks(check_setup(s, call_model=not args.sem_chamada))
    sys.exit(0 if ok and chunks else 1)


def _avaliar(args) -> None:
    from rag_reforma.evaluation.dataset import load_dataset
    from rag_reforma.evaluation.run import evaluate_full, evaluate_retrieval, save_report
    from rag_reforma.service import ask, get_retriever

    items = load_dataset(PROJECT_ROOT / "eval" / "perguntas.yaml")
    if args.ids:
        wanted = {x.strip() for x in args.ids.split(",") if x.strip()}
        items = [i for i in items if i.id in wanted]
    if args.limite:
        items = items[: args.limite]
    if args.sem_llm:
        report = evaluate_retrieval(items, get_retriever())
        mode = "busca"
    else:
        _require_llm()
        report = evaluate_full(items, ask, pause_s=args.pausa)
        mode = "completo"
    path = save_report(report, PROJECT_ROOT / "eval" / "resultados", mode)
    print(json.dumps(report["resumo"], indent=2, ensure_ascii=False))
    if args.sem_llm:
        from rag_reforma.evaluation.compare import misses

        print("\nArtigo esperado fora dos 5 primeiros:")
        for m in misses(report):
            print(f"  {m['id']}: posição em 30 = {m['posicao_em_30']}; veio {m['encontrados']}")
    else:
        _print_full_details(report)
    print(f"\nRelatório completo: {path.relative_to(PROJECT_ROOT)}")


def _print_full_details(report: dict) -> None:
    """O que olhar a seguir: recusas dentro do tema, respostas fora e frases cortadas."""
    rows = report["perguntas"]
    refused = [r for r in rows if r["escopo"] == "dentro" and r["status"] != "answered"]
    if refused:
        print("\nDentro do tema e sem resposta:")
        for r in refused:
            print(f"  {r['id']} ({r['status']}): {r['motivo_da_recusa']}")
            print(f"      {r['pergunta']}")
            if r.get("contexto"):
                print(f"      trechos enviados ao modelo: {', '.join(r['contexto'])}")
            elif r.get("relevancia") is not None:
                print(f"      nenhum trecho foi ao modelo (porteiro: {r['relevancia']})")
    wrong = [
        r
        for r in rows
        if r["escopo"] == "dentro"
        and r["status"] == "answered"
        and r.get("citou_esperado") is False
    ]
    if wrong:
        print("\nRespondidas sem citar o artigo esperado:")
        for r in wrong:
            print(f"  {r['id']}: citou {r['artigos_citados']}")
    for r in rows:
        if r["escopo"] == "fora" and r["status"] == "answered":
            print(f"\nFora do tema e respondida: {r['id']}: {r['resposta'][:200]}")
    cut = [r for r in rows if r["frases_cortadas"]]
    if cut:
        print("\nFrases cortadas pelas travas:")
        for r in cut:
            for line in r["frases_cortadas"]:
                print(f"  {r['id']}: {line[:200]}")


def _comparar(args) -> None:
    from rag_reforma.evaluation.compare import compare, format_table, misses
    from rag_reforma.evaluation.dataset import load_dataset
    from rag_reforma.evaluation.run import save_report
    from rag_reforma.service import make_gate

    s = get_settings()
    items = load_dataset(PROJECT_ROOT / "eval" / "perguntas.yaml")
    gate = make_gate(s) if (args.porteiro or args.reordenar) and s.uses_reranker else None
    result = compare(
        items,
        s,
        load_sources(s.sources_file),
        gate=gate,
        dense_model=args.denso,
        rerank_candidates=[int(n) for n in args.reordenar.split(",") if n.strip()],
    )
    print(format_table(result))
    best = result["variantes"][result["melhor"]]
    print(f"\n* melhor: {result['melhor']}. Artigo esperado fora dos 5 primeiros:")
    for m in misses(best):
        print(f"  {m['id']}: posição em 30 = {m['posicao_em_30']}; veio {m['encontrados']}")
    path = save_report(result, PROJECT_ROOT / "eval" / "resultados", "comparar")
    print(f"\nRelatório completo: {path.relative_to(PROJECT_ROOT)}")


def _gerar_exemplos(args) -> None:
    """Grava a resposta de cada pergunta de exemplo, para a demo mostrar sem gastar cota."""
    from rag_reforma.demo import load_examples
    from rag_reforma.service import ask, ask_extractive

    s = get_settings()
    if s.llm_model:
        _require_llm()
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


def pages_url(repo_url: str) -> str:
    """https://github.com/usuario/repo -> https://usuario.github.io/repo/ (GitHub Pages)."""
    m = re.match(r"^https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", repo_url.strip())
    return f"https://{m.group(1).lower()}.github.io/{m.group(2)}/" if m else ""


def _pagina(args) -> None:
    """Gera docs/ (página estática para buscadores) a partir das respostas prontas."""
    from rag_reforma.demo import load_examples
    from rag_reforma.site import render_page, write_site

    s = get_settings()
    repo = args.repo or os.environ.get("REPO_URL", "")
    site = args.site or pages_url(repo)
    ready = (
        json.loads(s.ready_answers_file.read_text(encoding="utf-8"))
        if s.ready_answers_file.exists()
        else {}
    )
    manifest_path = s.corpus_dir / "manifesto.json"
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    )
    page = render_page(
        ready,
        load_examples(s.examples_file),
        load_sources(s.sources_file),
        manifest,
        site_url=site,
        demo_url=args.demo,
        repo_url=repo,
        author=args.autor,
    )
    out = Path(args.saida) if args.saida else PROJECT_ROOT / "docs"
    for path in write_site(out, page, site):
        print(f"Gravado {path}")
    if not ready:
        print("Aviso: sem data/respostas_prontas.json; rode `rag-reforma gerar-exemplos` antes.")
    if not site:
        print("Aviso: sem --site; a página sai sem endereço canônico, robots.txt e sitemap.")


def _demo(args) -> None:
    subprocess.run(
        [sys.executable, "-m", "streamlit", "run", str(PROJECT_ROOT / "streamlit_app.py")],
        check=False,
    )


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    # Aviso do langchain-core no Python 3.14 sobre o Pydantic V1: não afeta o projeto, que
    # usa só o Pydantic 2.
    warnings.filterwarnings("ignore", message=".*Pydantic V1 functionality.*")
    # Os Gemini 3 ignoram a temperatura e avisam a cada chamada; não muda o resultado.
    warnings.filterwarnings("ignore", message=".*fixed sampling defaults.*")
    # No Git Bash do Windows a saída pode não ser UTF-8: um acento não pode derrubar o comando.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="rag-reforma", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("baixar", help="baixa as normas do site do Planalto para data/raw/")
    p.add_argument("--forcar", action="store_true", help="baixa de novo mesmo se já existir")
    p.set_defaults(func=_baixar)

    p = sub.add_parser("importar", help="usa um HTML salvo pelo navegador no lugar do download")
    p.add_argument("fonte", help="id da fonte em data/fontes.yaml (lc214, ec132, lc227)")
    p.add_argument("arquivo", help="caminho do .htm/.html salvo com Ctrl+S")
    p.set_defaults(func=_importar)

    p = sub.add_parser("processar", help="gera data/corpus/*.jsonl a partir do HTML baixado")
    p.set_defaults(func=_processar)

    p = sub.add_parser("perguntar", help="faz uma pergunta")
    p.add_argument("pergunta", nargs="+")
    p.add_argument("--trechos", action="store_true", help="sem LLM: só os artigos relevantes")
    p.set_defaults(func=_perguntar)

    p = sub.add_parser("avaliar", help="roda o conjunto de avaliação")
    p.add_argument("--sem-llm", action="store_true", help="só busca, porteiro e travas")
    p.add_argument("--limite", type=int, default=0, help="avalia só as N primeiras perguntas")
    p.add_argument("--ids", default="", help="avalia só estas perguntas, ex.: d16,d17,d27")
    p.add_argument(
        "--pausa",
        type=float,
        default=8.0,
        help="segundos entre perguntas no modo completo (limite por minuto do plano gratuito)",
    )
    p.set_defaults(func=_avaliar)

    p = sub.add_parser("checar", help="confere corpus, modelo, pacote e chave (1 chamada)")
    p.add_argument("--sem-chamada", action="store_true", help="não chama o modelo")
    p.set_defaults(func=_checar)

    p = sub.add_parser("comparar", help="compara configurações de busca, sem LLM")
    p.add_argument("--porteiro", action="store_true", help="mede também o porteiro (mais lento)")
    p.add_argument("--denso", default=None, help="modelo denso do fastembed para testar junto")
    p.add_argument("--reordenar", default="", help="reranker reordena os N primeiros; ex.: 5,10,15")
    p.set_defaults(func=_comparar)

    p = sub.add_parser("gerar-exemplos", help="grava as respostas prontas da demo")
    p.set_defaults(func=_gerar_exemplos)

    p = sub.add_parser("pagina", help="gera docs/, a página estática para buscadores")
    p.add_argument("--demo", required=True, help="endereço da demo no Streamlit")
    p.add_argument("--repo", default="", help="endereço do repositório (padrão: REPO_URL)")
    p.add_argument("--site", default="", help="endereço da página (padrão: GitHub Pages)")
    p.add_argument("--autor", default="", help="nome no rodapé")
    p.add_argument("--saida", default="", help="pasta de saída (padrão: docs/)")
    p.set_defaults(func=_pagina)

    p = sub.add_parser("demo", help="abre a demo no navegador (Streamlit)")
    p.set_defaults(func=_demo)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
