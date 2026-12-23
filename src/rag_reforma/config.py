"""Configuração lida de variáveis de ambiente (ou de um arquivo .env)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict


def _project_root() -> Path:
    """Pasta do projeto (onde fica data/).

    Com instalação editável, é duas pastas acima deste arquivo. Instalado como pacote
    comum (site-packages, como no Streamlit Cloud), essa pasta não tem data/; aí vale a
    variável RAG_REFORMA_ROOT ou a pasta de onde o programa foi chamado.
    """
    import os

    env = os.environ.get("RAG_REFORMA_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(__file__).resolve().parents[2]
    if (here / "data").is_dir():
        return here
    return Path.cwd().resolve()


PROJECT_ROOT = _project_root()
NENHUM = ("", "nenhum", "none")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8-sig", extra="ignore"
    )

    # Dados
    sources_file: Path = PROJECT_ROOT / "data" / "fontes.yaml"
    glossary_file: Path = PROJECT_ROOT / "data" / "glossario.yaml"
    raw_dir: Path = PROJECT_ROOT / "data" / "raw"
    corpus_dir: Path = PROJECT_ROOT / "data" / "corpus"
    index_dir: Path = PROJECT_ROOT / "data" / "indice"
    examples_file: Path = PROJECT_ROOT / "data" / "exemplos.yaml"
    ready_answers_file: Path = PROJECT_ROOT / "data" / "respostas_prontas.json"

    # Trechos: um por artigo; artigo longo vira partes de até chunk_max_chars caracteres.
    chunk_max_chars: int = 2500

    # Busca. O BM25 roda em Python puro, sem modelo nem chave: num corpus de lei, o termo
    # exato ("nanoempreendedor", "split payment", "Anexo III") pesa muito. O vetor denso é
    # opcional e entra por fusão RRF.
    retrieve_k: int = 30
    dense_model: str = "nenhum"
    onnx_threads: int | None = None
    top_n: int = 5
    # Quantas partes do mesmo artigo podem entrar na busca (0 = sem limite).
    max_per_article: int = 0
    # Normas usadas na busca, separadas por vírgula (vazio = todas as do corpus).
    search_sources: str = ""

    # Relevância. Como no rag-acai, o reranker é só o porteiro: a ordem é a da busca, e ele
    # pontua os GATE_K primeiros trechos para decidir se há base na lei para responder.
    # RERANKER_MODEL=nenhum deixa passar tudo e confia nas outras travas.
    reranker_model: str = "BAAI/bge-reranker-v2-m3-int8"
    gate_k: int = 3
    gate_min_relevance: float = 0.05
    reranker_threads: int | None = 4
    rerank_max_chars: int = 600
    # >0: além de porteiro, o reranker reordena os N primeiros trechos. Medido no corpus
    # inteiro (notebook Windows, 23/12/2026): reordenar 15 levou o artigo esperado para os 5
    # primeiros em 89% das perguntas, contra 78% só com a ordem do BM25.
    rerank_candidates: int = 15

    # Reescrita da pergunta pelo LLM quando o porteiro barra, com trava para fora do tema.
    max_rewrites: int = 1

    # LLM no formato provedor:modelo do init_chat_model, por exemplo
    # "google_genai:gemini-3.5-flash-lite" ou "groq:openai/gpt-oss-120b".
    llm_model: str | None = None
    llm_temperature: float = 0.0
    llm_timeout_s: float = 30.0
    # Esperas (s) antes de tentar de novo quando o provedor responde 503/429. A demo usa só a
    # primeira, para ninguém ficar esperando; a avaliação usa todas.
    llm_retry_waits: str = "5,15,30"

    @property
    def retry_waits(self) -> tuple[float, ...]:
        return tuple(float(x) for x in self.llm_retry_waits.split(",") if x.strip())

    # Demo pública
    demo_daily_limit: int = 100
    demo_session_limit: int = 10
    # Perguntas ao modelo por minuto, somando todos os visitantes (0 = sem limite).
    demo_per_minute_limit: int = 6
    demo_timezone: str = "America/Belem"
    demo_state_dir: Path = Path("/tmp/rag-reforma-demo")
    demo_mode: Literal["completo", "trechos"] = "completo"

    @property
    def uses_reranker(self) -> bool:
        return self.reranker_model.strip().lower() not in NENHUM

    @property
    def source_ids(self) -> tuple[str, ...]:
        return tuple(x.strip() for x in self.search_sources.split(",") if x.strip())

    @property
    def uses_dense(self) -> bool:
        return self.dense_model.strip().lower() not in NENHUM


@lru_cache
def get_settings() -> Settings:
    # Exporta o .env para o ambiente: as chaves dos provedores (GOOGLE_API_KEY, GROQ_API_KEY)
    # são lidas pelos SDKs direto de os.environ, não pelo Settings.
    # utf-8-sig: o Bloco de Notas do Windows pode gravar o .env com BOM, e sem isso a primeira
    # variável do arquivo ganha um caractere invisível no nome e não é lida.
    load_dotenv(PROJECT_ROOT / ".env", override=False, encoding="utf-8-sig")
    return Settings()
