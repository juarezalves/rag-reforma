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
from rag_reforma.demo import DailyQuota, decide_mode, load_examples, load_ready_answers  # noqa: E402
from rag_reforma.graph.prompts import DISCLAIMER  # noqa: E402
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


@st.cache_data
def manifest() -> dict:
    path = settings.corpus_dir / "manifesto.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def show(result: dict) -> None:
    st.markdown(result["resposta"])
    for fonte in result.get("fontes", []):
        with st.expander(f"[{fonte['number']}] {fonte['rotulo']}"):
            if fonte.get("caminho"):
                st.caption(fonte["caminho"])
            st.write(fonte["trecho"])
            st.markdown(f"[Ler no site do Planalto]({fonte['url']})")
    if result.get("status") == "answered":
        st.caption(DISCLAIMER)


def answer(question: str) -> dict:
    used = st.session_state.get("perguntas", 0)
    mode, notice = decide_mode(
        has_llm=bool(settings.llm_model),
        demo_mode=settings.demo_mode,
        session_used=used,
        session_limit=settings.demo_session_limit,
        quota=quota(),
    )
    if notice:
        st.info(notice)
    if mode == "trechos":
        return ask_extractive(question, retriever())
    st.session_state["perguntas"] = used + 1
    try:
        return ask(question, graph())
    except Exception:  # cota do provedor, rede, chave inválida: a demo não pode cair
        log.exception("falha ao chamar o modelo")
        st.info("O modelo não respondeu agora. Mostro os artigos da lei, sem resumo.")
        return ask_extractive(question, retriever())


st.title("Reforma tributária: tira-dúvidas com a lei")
st.write(
    "Pergunte sobre o IBS, a CBS, o Imposto Seletivo e a transição. A resposta vem só do "
    "texto oficial da lei e cita o artigo. Quando a lei não cobre a pergunta, ou quando ela "
    "pede planejamento para o seu caso, a resposta diz isso."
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

question = st.text_input("Sua pergunta", value=chosen or "", max_chars=400)
if st.button("Perguntar", type="primary") or chosen:
    question = question.strip()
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
