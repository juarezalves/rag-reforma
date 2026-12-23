"""Leitura das páginas de legislação do Planalto: HTML -> blocos de texto -> artigos.

O texto compilado do Planalto tem algumas armadilhas, e cada uma tem uma regra aqui:

- A redação antiga fica na página riscada (<strike>, <s> ou <del>). Ela é descartada.
- Uma lei que altera outra traz o texto novo entre aspas e em recuo (“Art. 26. ...”). Esse
  texto não é um artigo desta lei: fica dentro do artigo que faz a alteração, ou sai, conforme
  `incluir_citacoes` da fonte.
- Cada dispositivo alterado leva uma nota como "(Redação dada pela Lei Complementar nº 227,
  de 2026)". As notas saem do texto, para não poluir a busca, e o que ficou só com o rótulo
  ("§ 8º (Revogado).") sai inteiro.
- A página costuma vir em windows-1252, não em UTF-8.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

BLOCK_TAGS = {
    "p",
    "div",
    "br",
    "tr",
    "li",
    "blockquote",
    "table",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
}
STRUCK_TAGS = {"strike", "s", "del"}
IGNORED_TAGS = {"script", "style", "head", "title"}

ART_RE = re.compile(
    r"^Art\s*\.?\s*(\d+)\s*(?:[º°ªo]\s*)?(?:-\s*([A-Z]{1,2})\b)?\s*[.:]?\s*", re.UNICODE
)
ANNEX_RE = re.compile(r"^ANEXO\s+([IVXLCDM]+|ÚNICO)\b")
HEADING_RE = re.compile(
    r"^(LIVRO|T[ÍI]TULO|CAP[ÍI]TULO|SE[ÇC][ÃA]O|Se[çc][ãa]o|SUBSE[ÇC][ÃA]O|Subse[çc][ãa]o)"
    r"\s+([IVXLCDM]+(?:-[A-Z])?|[ÚU]NIC[OA]|[ÚU]nic[oa])\s*$"
)
HEADING_LEVEL = {"LIVRO": 0, "TITULO": 1, "CAPITULO": 2, "SECAO": 3, "SUBSECAO": 4}
NOTE_RE = re.compile(
    r"\((?:Reda[çc][ãa]o dada|Inclu[íi]d[oa]|Acrescid[oa]|Revogad[oa]|Vide|Vig[êe]ncia|"
    r"Produ[çc][ãa]o de efeitos|Promulga[çc][ãa]o|Regulamento|Renumerad[oa]|Vetad[oa]|"
    r"VETAD[OA]|Revigorad[oa]|Suprimid[oa])[^()]*(?:\([^()]*\)[^()]*)*\)",
)
TRAILING_LINK_RE = re.compile(
    r"(?:\s*(?:Produ[çc][ãa]o de efeitos|Vig[êe]ncia(?: encerrada)?|Regulamento|"
    r"Mensagem de veto))+\s*$"
)
LABEL_ONLY_RE = re.compile(
    r"^(?:Art\s*\.?\s*\d+\s*[º°o]?(?:-[A-Z]{1,2})?|§\s*\d+\s*[º°o]?(?:-[A-Z])?|"
    r"Par[áa]grafo [úu]nico|[IVXLCDM]+|[a-z]\)|\d+\.)?[\s\-–—.:;,]*$"
)
OPEN_QUOTES = ("“", '"', "”", "‘")
UNNUMBERED_TITLE_RE = re.compile(r"^D[oa]s? [A-ZÁÉÍÓÚÂÊÔÃÕÇ][^.;:]*$")


@dataclass
class Block:
    text: str
    quoted: bool = False


class _BlockParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self._buffer: list[str] = []
        self._struck = 0
        self._ignored = 0
        self._quote = 0
        self.struck_chars = 0

    def _flush(self) -> None:
        text = normalize_space("".join(self._buffer))
        self._buffer = []
        if text:
            self.blocks.append(Block(text, quoted=self._quote > 0))

    def handle_starttag(self, tag, attrs):
        if tag in STRUCK_TAGS:
            self._struck += 1
        elif tag in IGNORED_TAGS:
            self._ignored += 1
        elif tag in BLOCK_TAGS:
            self._flush()
            if tag == "blockquote":
                self._quote += 1
        elif tag == "td":
            self._buffer.append(" ")

    def handle_startendtag(self, tag, attrs):
        if tag in BLOCK_TAGS:
            self._flush()

    def handle_endtag(self, tag):
        if tag in STRUCK_TAGS:
            self._struck = max(0, self._struck - 1)
        elif tag in IGNORED_TAGS:
            self._ignored = max(0, self._ignored - 1)
        elif tag in BLOCK_TAGS:
            self._flush()
            if tag == "blockquote":
                self._quote = max(0, self._quote - 1)
        elif tag == "td":
            self._buffer.append(" ")

    def handle_data(self, data):
        if self._ignored:
            return
        if self._struck:
            self.struck_chars += len(data)
            return
        self._buffer.append(data)

    def close(self):
        super().close()
        self._flush()


def normalize_space(text: str) -> str:
    text = text.replace("\xa0", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", text).strip()


def decode_html(raw: bytes) -> str:
    """Decodifica a página. O Planalto costuma servir windows-1252, mas o navegador pode
    gravar o arquivo em UTF-8 mantendo a declaração antiga. Texto em windows-1252 com acento
    quase nunca é UTF-8 válido, então UTF-8 válido com acentos vence a declaração."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace")
    try:
        text = raw.decode("utf-8")
        if any(ord(c) > 127 for c in text):
            return text
    except UnicodeDecodeError:
        pass
    head = raw[:4096].decode("ascii", errors="ignore").lower()
    match = re.search(r"charset\s*=\s*[\"']?([\w-]+)", head)
    candidates = [match.group(1)] if match else []
    candidates += ["cp1252"]
    for encoding in candidates:
        if encoding in ("iso-8859-1", "latin-1", "latin1", "us-ascii", "ascii"):
            encoding = "cp1252"
        try:
            return raw.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("cp1252", errors="replace")


def html_to_blocks(html: str) -> tuple[list[Block], int]:
    """Blocos de texto visíveis, sem o texto riscado. Devolve também quantos caracteres riscados
    foram descartados (um número alto demais indica uma tag <strike> sem fechamento)."""
    parser = _BlockParser()
    parser.feed(html)
    parser.close()
    return parser.blocks, parser.struck_chars


def strip_notes(text: str) -> str:
    """Tira as notas de alteração ("(Redação dada pela ...)") e os links soltos do fim."""
    previous = None
    while previous != text:
        previous = text
        text = NOTE_RE.sub("", text)
    return normalize_space(TRAILING_LINK_RE.sub("", text))


def clean_line(text: str) -> str:
    """Como strip_notes, mas devolve '' se só sobrou o rótulo ("§ 8º (Revogado).")."""
    text = strip_notes(text)
    return "" if LABEL_ONLY_RE.match(text) else text


def article_id(match: re.Match) -> str:
    number, letter = match.group(1), match.group(2)
    return f"{int(number)}-{letter}" if letter else str(int(number))


def _fold_heading(word: str) -> str:
    table = str.maketrans("ÍÇÃÁ", "ICAA")
    return word.upper().translate(table)


@dataclass
class Article:
    id: str
    kind: str  # "artigo" ou "anexo"
    path: list[str]
    lines: list[str] = field(default_factory=list)
    # índices das linhas que começam um artigo citado de outra lei (para rotular partes)
    quoted_starts: dict[int, str] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    def has_content(self) -> bool:
        if not self.lines:
            return False
        if self.kind == "anexo":
            return len(self.lines) > 1
        first = ART_RE.sub("", self.lines[0], count=1).strip(" .-–")
        return bool(first) or len(self.lines) > 1


def parse_articles(blocks: list[Block], include_quotes: bool = True) -> list[Article]:
    articles: list[Article] = []
    current: Article | None = None
    path: list[str] = ["", "", "", "", ""]
    pending_heading: int | None = None
    in_quote = False
    started = False

    def finish() -> None:
        nonlocal current
        if current and current.has_content():
            articles.append(current)
        current = None

    for block in blocks:
        raw = block.text
        starts_quote = raw.startswith(OPEN_QUOTES)
        quoted = block.quoted or in_quote or starts_quote
        if starts_quote and not block.quoted:
            in_quote = True
        if in_quote and (raw.rstrip().endswith(("”", "” (NR)", "(NR)")) or "” (NR)" in raw):
            in_quote = False

        stripped = strip_notes(raw)
        text = "" if LABEL_ONLY_RE.match(stripped) else stripped
        if not text:
            # "Art. 30. (VETADO)." ainda abre um artigo, para os parágrafos dele não caírem no
            # artigo anterior; has_content() descarta o artigo se nada sobrar.
            art = None if quoted else ART_RE.match(stripped)
            if art:
                finish()
                current = Article(article_id(art), "artigo", [p for p in path if p])
            continue

        if not quoted:
            if text.startswith("Brasília,") or text.startswith("Este texto não substitui"):
                finish()
                pending_heading = None
                continue

            heading = HEADING_RE.match(text)
            if heading:
                level = HEADING_LEVEL[_fold_heading(heading.group(1))]
                path[level] = text
                for deeper in range(level + 1, len(path)):
                    path[deeper] = ""
                pending_heading = level
                continue

            art = ART_RE.match(text)
            if art:
                finish()
                started = True
                pending_heading = None
                current = Article(article_id(art), "artigo", [p for p in path if p])
                current.lines.append(text)
                continue

            annex = ANNEX_RE.match(text)
            if annex and started:
                finish()
                pending_heading = None
                current = Article(f"Anexo {annex.group(1)}", "anexo", [])
                current.lines.append(text)
                continue

            if pending_heading is not None and _looks_like_title(text):
                # "CAPÍTULO II" vem numa linha e o nome do capítulo na seguinte.
                path[pending_heading] = f"{path[pending_heading]} – {text}"
                pending_heading = None
                continue

            if UNNUMBERED_TITLE_RE.match(text) and _looks_like_title(text) and len(text) < 100:
                # Título solto, sem "Seção X" antes ("Dos Serviços de Saúde"): é divisão,
                # não texto do artigo anterior.
                path[4] = text
                continue

        pending_heading = None
        if current is None:
            continue
        if quoted:
            if not include_quotes:
                continue
            inner = ART_RE.match(text.lstrip('“"‘ '))
            if inner:
                current.quoted_starts[len(current.lines)] = article_id(inner)
        current.lines.append(text)

    finish()
    return articles


def _looks_like_title(text: str) -> bool:
    """Título de capítulo/seção: curto, sem pontuação final de dispositivo."""
    if len(text) > 200 or text.endswith((";", ":", ",")):
        return False
    return not re.match(r"^([IVXLCDM]+ ?[-–]|§|[a-z]\)|Par[áa]grafo)", text)
