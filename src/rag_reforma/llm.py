"""Chamada ao LLM com novas tentativas quando o provedor está sobrecarregado.

No plano gratuito, o Gemini às vezes responde 503 ("high demand") ou 429 (limite por
minuto). Na primeira avaliação completa, 3 de 48 perguntas caíram assim. Esses erros passam
sozinhos em segundos, então vale esperar e tentar de novo; erro de chave ou de pedido não.
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Callable, Sequence

log = logging.getLogger(__name__)

TRANSIENT = re.compile(
    r"\b(429|500|502|503|504)\b|UNAVAILABLE|RESOURCE_EXHAUSTED|high demand|overloaded|"
    r"rate limit|timed? ?out|temporarily",
    re.IGNORECASE,
)


_SECRET_NAMES = re.compile(r"(API_KEY|TOKEN|SECRET)$")
_KEY_SHAPES = re.compile(r"\b(AIza[0-9A-Za-z_\-]{20,}|gsk_[0-9A-Za-z]{20,}|sk-[0-9A-Za-z_\-]{20,})")


def redact(text: str) -> str:
    """Tira de uma mensagem de erro o valor das chaves do ambiente e o que parece uma chave.

    Erro do provedor pode trazer a URL ou o cabeçalho do pedido; isso vai para o log da
    demo (que o dono do app lê no Streamlit Cloud) e para a saída do `checar`.
    """
    for name, value in os.environ.items():
        value = value.strip()
        if _SECRET_NAMES.search(name) and len(value) >= 8:
            text = text.replace(value, "[chave]")
    return _KEY_SHAPES.sub("[chave]", text)


def is_transient(exc: Exception) -> bool:
    return bool(TRANSIENT.search(f"{type(exc).__name__} {exc}"))


class RetryingLLM:
    """Embrulha um chat model: `invoke` tenta de novo em erro passageiro, com espera."""

    def __init__(
        self,
        llm,
        waits: Sequence[float] = (5.0, 15.0, 30.0),
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.llm = llm
        self.waits = tuple(waits)
        self.sleep = sleep

    def invoke(self, messages, **kwargs):
        for attempt in range(len(self.waits) + 1):
            try:
                return self.llm.invoke(messages, **kwargs)
            except Exception as exc:
                if attempt == len(self.waits) or not is_transient(exc):
                    raise
                log.warning(
                    "modelo indisponível (%s); nova tentativa em %ss",
                    redact(f"{type(exc).__name__}: {exc}"),
                    self.waits[attempt],
                )
                self.sleep(self.waits[attempt])
        raise AssertionError("inalcançável")
