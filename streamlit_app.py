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

# Os Secrets do Streamlit viram variáveis de ambiente antes de ler a configuração. Ler os
# Secrets não desenha nada na tela, então pode vir antes do set_page_config.
try:
    for key, value in st.secrets.items():
        if isinstance(value, str):
            os.environ.setdefault(key, value)
except Exception:  # sem secrets.toml local: segue com o .env
    pass
# Na demo, uma nova tentativa curta quando o modelo está sobrecarregado; depois, modo trechos.
os.environ.setdefault("LLM_RETRY_WAITS", "3")
REPO_URL = os.environ.get("REPO_URL", "").strip()
if not REPO_URL.startswith("https://"):
    REPO_URL = ""

st.set_page_config(
    page_title="Tira-dúvidas da reforma tributária: IBS, CBS e Imposto Seletivo com a lei",
    page_icon="⚖️",
    layout="centered",
    menu_items={
        "About": (
            "Tira-dúvidas da reforma tributária do consumo (IBS, CBS e Imposto Seletivo) com "
            "base só no texto oficial da LC 214/2025 e da EC 132/2023. Projeto de código "
            "aberto; não é consultoria."
        ),
        "Report a bug": f"{REPO_URL}/issues" if REPO_URL else None,
        "Get help": None,
    },
)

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


def status_badge(result: dict, ready: bool) -> None:
    if result.get("status") != "answered":
        st.badge("Sem base na lei para responder", icon=":material/block:", color="orange")
    elif result.get("modo") == "trechos":
        st.badge("Artigos da lei, sem resumo", icon=":material/menu_book:", color="blue")
    else:
        st.badge("Com base na lei", icon=":material/gavel:", color="green")
    if ready:
        st.badge("Resposta pronta", icon=":material/bolt:", color="gray")


def show(result: dict, ready: bool = False) -> None:
    with st.container(border=True):
        status_badge(result, ready)
        st.markdown(md(result["resposta"]))
        fontes = result.get("fontes", [])
        if fontes:
            st.markdown("**Artigos citados**")
        for fonte in fontes:
            with st.expander(f"[{fonte['number']}] {fonte['rotulo']}", icon=":material/gavel:"):
                if fonte.get("caminho"):
                    st.caption(md(fonte["caminho"]))
                st.markdown(md(fonte["trecho"]))
                if str(fonte.get("url", "")).startswith("https://"):
                    st.markdown(f"[Ler o artigo no site do Planalto]({fonte['url']})")
        if result.get("status") == "answered":
            st.caption(DISCLAIMER)
        if ready:
            st.caption("Resposta pronta, gerada antes com o mesmo sistema.")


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


def submit() -> None:
    st.session_state["enviar"] = True


def use_example(example: str) -> None:
    # O campo tem key: o exemplo entra pelo estado, e o que a pessoa editar depois fica.
    st.session_state["pergunta"] = example
    st.session_state["enviar"] = True


# Só aparência: alinha à esquerda o texto dos exemplos. Não leva texto do visitante.
st.html(
    """<style>
    .st-key-exemplos button p { text-align: left; }
    .st-key-exemplos button { justify-content: flex-start; min-height: 3.2rem; }
    </style>"""
)

ready_answers = load_ready_answers(settings.ready_answers_file)
examples = load_examples(settings.examples_file)

st.markdown(
    ":green-badge[IBS] :green-badge[CBS] :green-badge[Imposto Seletivo] "
    ":gray-badge[LC 214/2025] :gray-badge[EC 132/2023]"
)
st.title("Tira-dúvidas da reforma tributária")
st.markdown(
    "Pergunte do seu jeito sobre a reforma tributária do consumo. A resposta vem **só do "
    "texto oficial da lei** e mostra o artigo de onde saiu."
)

with st.container(border=True):
    st.text_input(
        "Sua pergunta",
        key="pergunta",
        max_chars=MAX_QUESTION_CHARS,
        placeholder="Ex.: Quem é nanoempreendedor paga IBS e CBS?",
        on_change=submit,
    )
    st.button(
        "Perguntar",
        key="perguntar",
        type="primary",
        icon=":material/search:",
        on_click=submit,
    )
    st.caption(
        ":material/lock: Sua pergunta vai para o provedor do modelo de linguagem, que no "
        "plano gratuito pode usar o texto para melhorar os próprios produtos. Não escreva "
        "nome, CPF, CNPJ ou outros dados seus ou da sua empresa."
    )

if st.session_state.pop("enviar", False):
    question = clean_question(st.session_state.get("pergunta", ""))
    if not question:
        st.warning("Escreva uma pergunta.")
    elif question in ready_answers:
        show(ready_answers[question], ready=True)
    else:
        with st.spinner("Procurando na lei..."):
            result = answer(question)
        show(result)

st.markdown("#### Ou comece por um exemplo")
with st.container(key="exemplos"):
    cols = st.columns(2)
    for i, example in enumerate(examples):
        cols[i % 2].button(
            example,
            key=f"ex{i}",
            icon=":material/chat_bubble:",
            width="stretch",
            on_click=use_example,
            args=(example,),
        )

with st.container(border=True):
    faz, nao_faz = st.columns(2)
    with faz:
        st.markdown("**:material/check_circle: O que faz**")
        st.markdown(
            "- Responde com base no texto oficial da lei\n"
            "- Mostra o artigo e o link para o Planalto\n"
            "- Diz quando a lei não cobre a pergunta"
        )
    with nao_faz:
        st.markdown("**:material/cancel: O que não faz**")
        st.markdown(
            "- Não faz planejamento tributário para o seu caso\n"
            "- Não inventa alíquota que a lei ainda não fixou\n"
            "- Não substitui um contador"
        )

st.divider()
fontes = manifest()
if fontes:
    datas = sorted({(m.get("baixado_em") or "")[:10] for m in fontes.values()} - {""})
    siglas = ", ".join(m["sigla"] for m in fontes.values())
    st.caption(
        f":material/menu_book: Normas: {siglas}. Texto do Planalto obtido em "
        f"{', '.join(datas) or 's.d.'}."
    )
if settings.llm_model:
    st.caption(f":material/timer: Respostas com modelo restantes hoje: {quota().remaining()}.")
st.caption(
    "Projeto de código aberto. Resposta informativa, não é consultoria e não substitui um "
    "contador." + (f" [:material/code: Código no GitHub]({REPO_URL})" if REPO_URL else "")
)
