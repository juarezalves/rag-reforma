"""BM25 em Python puro, com stemmer de português (Snowball) e sem acentos.

O corpus inteiro cabe em memória (algumas centenas de artigos), então não precisa de banco
vetorial nem de modelo: o índice é montado em menos de um segundo ao subir a demo.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Sequence

import snowballstemmer

# Palavras muito comuns que não ajudam a achar o artigo certo. "Lei", "artigo" e "inciso"
# também entram: aparecem em quase todo trecho e em quase toda pergunta.
_STOPWORDS_TEXT = """
a ao aos as ate com como da das de dela dele deles do dos e ela ele eles em entre era essa
esse esta este eu foi ha isso isto ja la mais mas me mesmo meu minha muito na nas nao nem
no nos o os ou para pela pelas pelo pelos por qual quando que quem se sem ser seu sua so
sobre tambem te tem tenho ter um uma umas uns voce voces vou vai sao estao estou
fica ficam pode podem posso deve devem devo preciso precisa seria sera serao vamos agora
hoje ainda aqui ali assim entao porque pois tipo coisa coisas
lei complementar artigo art arts inciso paragrafo alinea caput deste desta neste nesta
termos previsto prevista previstos previstas disposto
"""
STOPWORDS = set(_STOPWORDS_TEXT.split())
TOKEN_RE = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*%?")


def fold(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


class Tokenizer:
    def __init__(self) -> None:
        self._stemmer = snowballstemmer.stemmer("portuguese")
        self._cache: dict[str, str] = {}

    def __call__(self, text: str) -> list[str]:
        tokens = []
        for raw in TOKEN_RE.findall(fold(text)):
            if raw in STOPWORDS or len(raw) < 2 and not raw.isdigit():
                continue
            stem = self._cache.get(raw)
            if stem is None:
                stem = raw if raw[0].isdigit() else self._stemmer.stemWord(raw)
                self._cache[raw] = stem
            tokens.append(stem)
        return tokens


class BM25:
    def __init__(self, texts: Sequence[str], k1: float = 1.2, b: float = 0.75):
        self.tokenize = Tokenizer()
        self.k1, self.b = k1, b
        self.doc_tf: list[Counter[str]] = []
        self.doc_len: list[int] = []
        df: Counter[str] = Counter()
        for text in texts:
            tokens = self.tokenize(text)
            tf = Counter(tokens)
            self.doc_tf.append(tf)
            self.doc_len.append(len(tokens))
            df.update(tf.keys())
        n = len(self.doc_tf)
        self.avgdl = (sum(self.doc_len) / n) if n else 0.0
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> list[float]:
        # Cada termo conta uma vez: repetir um termo na pergunta (ou o glossário acrescentar o
        # mesmo radical duas vezes) não pode dobrar o peso dele.
        terms = set(self.tokenize(query))
        out = [0.0] * len(self.doc_tf)
        if not terms or not self.avgdl:
            return out
        for i, (tf, dl) in enumerate(zip(self.doc_tf, self.doc_len, strict=True)):
            norm = self.k1 * (1 - self.b + self.b * dl / self.avgdl)
            score = 0.0
            for term in terms:
                f = tf.get(term)
                if f:
                    score += self.idf[term] * f * (self.k1 + 1) / (f + norm)
            out[i] = score
        return out

    def top(self, query: str, k: int) -> list[tuple[int, float]]:
        scores = self.scores(query)
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [(i, scores[i]) for i in ranked[:k] if scores[i] > 0]
