"""Demo pública: pergunta sobre a reforma tributária, resposta com o artigo da lei.

Roda no Streamlit Community Cloud (gratuito). A chave do modelo vai nos Secrets do app,
por exemplo GOOGLE_API_KEY = "..." e LLM_MODEL = "google_genai:gemini-3.5-flash-lite".
"""

from __future__ import annotations

import json
import logging
import os
import warnings

import streamlit as st

# Aviso do langchain-core no Python 3.14 sobre o Pydantic V1; o projeto usa só o Pydantic 2.
warnings.filterwarnings("ignore", message=".*Pydantic V1 functionality.*")
warnings.filterwarnings("ignore", message=".*fixed sampling defaults.*")

st.set_page_config(page_title="Reforma tributária: tira-dúvidas com a lei", page_icon="⚖️")

# Os Secrets do Streamlit viram variáveis de ambiente antes de ler a configuração.
try:
    for key, value in st.secrets.items():
        if isinstance(value, str):
            os.environ.setdefault(key, value)
except Exception:  # sem secrets.toml local: segue com o .env
    pass
# Na demo, uma nova tentativa curta quando o modelo está sobrecarregado; depois, modo trechos.
os.environ.setdefault("LLM_RETRY_WAITS", "3")

from rag_reforma.config import get_settings  # noqa: E402
from rag_reforma.demo import (  # noqa: E402
    DailyQuota,
    MinuteLimiter,
    decide_mode,
    load_examples,
    load_ready_answers,
)
from rag_reforma.graph.guards import (  # noqa: E402
    MAX_QUESTION_CHARS,
    asks_tax_planning,
    clean_question,
)
from rag_reforma.graph.prompts import ABSTAIN_MESSAGE, DISCLAIMER  # noqa: E402
from rag_reforma.llm import redact  # noqa: E402
from rag_reforma.service import ask, ask_extractive, get_graph, get_retriever  # noqa: E402

log = logging.getLogger("demo")
settings = get_settings()


@st.cache_resource(show_spinner="Carregando a lei e o índice...")
def retriever():
    return get_retriever()


@st.cache_resource(show_spinner=False)
def graph():
    retriever()  # garante um índice só por processo
    return get_graph()


@st.cache_resource
def quota() -> DailyQuota:
    return DailyQuota(
        settings.demo_state_dir / "cota.json", settings.demo_daily_limit, settings.demo_timezone
    )


@st.cache_resource
def per_minute() -> MinuteLimiter:
    return MinuteLimiter(settings.demo_per_minute_limit)


@st.cache_data
def manifest() -> dict:
    path = settings.corpus_dir / "manifesto.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def md(text: str) -> str:
    """Texto pronto para st.markdown: "R$ 600,00 ... R$ 40.500,00" não pode virar fórmula."""
    return text.replace("\\", "\\\\").replace("$", "\\$")


def show(result: dict) -> None:
    st.markdown(md(result["resposta"]))
    for fonte in result.get("fontes", []):
        with st.expander(f"[{fonte['number']}] {fonte['rotulo']}"):
            if fonte.get("caminho"):
                st.caption(md(fonte["caminho"]))
            st.markdown(md(fonte["trecho"]))
            st.markdown(f"[Ler no site do Planalto]({fonte['url']})")
    if result.get("status") == "answered":
        st.caption(DISCLAIMER)


def extractive(question: str) -> dict:
    try:
        return ask_extractive(question, retriever())
    except Exception as exc:  # corpus ausente ou modelo local que não carregou
        log.error("falha na busca: %s", redact(f"{type(exc).__name__}: {exc}"))
        return {"resposta": ABSTAIN_MESSAGE, "status": "abstained", "fontes": []}


def answer(question: str) -> dict:
    # Pedido de planejamento é recusado sem modelo; não gasta a cota do dia nem a da visita.
    if asks_tax_planning(question):
        return extractive(question)
    used = st.session_state.get("perguntas", 0)
    mode, notice = decide_mode(
        has_llm=bool(settings.llm_model),
        demo_mode=settings.demo_mode,
        session_used=used,
        session_limit=settings.demo_session_limit,
        quota=quota(),
        per_minute=per_minute(),
    )
    if notice:
        st.info(notice)
    if mode == "trechos":
        return extractive(question)
    st.session_state["perguntas"] = used + 1
    try:
        return ask(question, graph())
    except Exception as exc:  # cota do provedor, rede, chave inválida: a demo não pode cair
        # Só o tipo e a mensagem, sem a chave; a pergunta do visitante não vai para o log.
        log.error("falha ao chamar o modelo: %s", redact(f"{type(exc).__name__}: {exc}"))
        st.info("O modelo não respondeu agora. Mostro os artigos da lei, sem resumo.")
        return extractive(question)


st.title("Reforma tributária: tira-dúvidas com a lei")
st.write(
    "Pergunte sobre o IBS, a CBS, o Imposto Seletivo e a transição. A resposta vem só do "
    "texto oficial da lei e cita o artigo. Quando a lei não cobre a pergunta, ou quando ela "
    "pede planejamento para o seu caso, a resposta diz isso."
)
st.caption(
    "Sua pergunta é enviada ao provedor do modelo de linguagem. No plano gratuito, ele pode "
    "usar o texto para melhorar os próprios produtos. Não escreva nome, CPF, CNPJ ou outros "
    "dados seus ou da sua empresa."
)
fontes = manifest()
if fontes:
    datas = sorted({(m.get("baixado_em") or "")[:10] for m in fontes.values()} - {""})
    siglas = ", ".join(m["sigla"] for m in fontes.values())
    st.caption(f"Normas: {siglas}. Texto do Planalto obtido em {', '.join(datas) or 's.d.'}.")

ready = load_ready_answers(settings.ready_answers_file)
examples = load_examples(settings.examples_file)

st.subheader("Perguntas de exemplo")
chosen = None
for i, example in enumerate(examples):
    if st.button(example, key=f"ex{i}", use_container_width=True):
        chosen = example
        # O campo tem key: o exemplo entra pelo estado, e o que a pessoa editar depois fica.
        st.session_state["pergunta"] = example

question = st.text_input("Sua pergunta", key="pergunta", max_chars=MAX_QUESTION_CHARS)
if st.button("Perguntar", type="primary") or chosen:
    question = clean_question(question)
    if not question:
        st.warning("Escreva uma pergunta.")
    elif question in ready:
        show(ready[question])
        st.caption("Resposta pronta, gerada antes com o mesmo sistema.")
    else:
        with st.spinner("Procurando na lei..."):
            show(answer(question))

if settings.llm_model:
    st.caption(f"Respostas com modelo restantes hoje: {quota().remaining()}.")
st.caption(
    "Projeto de código aberto. Não é consultoria e não substitui um contador. "
    + (f"[Código]({os.environ['REPO_URL']})" if os.environ.get("REPO_URL") else "")
)
