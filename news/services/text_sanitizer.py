"""
Utilitários de higienização de HTML e texto para artigos da CG.Fandom News.
"""

import re

# Tags inline de ênfase onde texto colado pode ocorrer na importação/editor/renderização
_INLINE_TAG_NAMES = r'(?:em|i|strong|b)'
_OPEN_INLINE_GLUED_RE = re.compile(
    rf'(?<=[^\W_])(<{_INLINE_TAG_NAMES}\b[^>]*>)(?=[^\s<]|<{_INLINE_TAG_NAMES}\b)',
    re.IGNORECASE,
)
_CLOSE_INLINE_GLUED_RE = re.compile(
    rf'(</{_INLINE_TAG_NAMES}>)(?=[^\W_])',
    re.IGNORECASE,
)
_LEADING_INNER_SPACE_RE = re.compile(
    rf'(?<=[^\W_])(<{_INLINE_TAG_NAMES}\b[^>]*>)([ \t\xa0]+)',
    re.IGNORECASE,
)
_TRAILING_INNER_SPACE_RE = re.compile(
    rf'([ \t\xa0]+)(</{_INLINE_TAG_NAMES}>)(?=[^\W_])',
    re.IGNORECASE,
)

# Citações numéricas cruas de importação/IA/Wikipedia (ex.: [1], [2], [1, 2], [1-3], [1][2])
# Não remove links Markdown [1](https://...) pois exige que não seja seguido por '('
_RAW_CITATION_RE = re.compile(
    r'(?:\s*\[\s*\d+(?:\s*[-–,]\s*\d+)*\s*\])+(?!\s*\()',
)
_SPACE_BEFORE_PUNCT_RE = re.compile(r' +([,.;:!?])')
_MULTI_SPACE_RE = re.compile(r'[ \t]{2,}')


def fix_inline_tag_spacing(html: str) -> str:
    """
    Garante espaço entre palavras coladas a tags inline (<em>, <i>, <strong>, <b>),
    incluindo tags aninhadas (ex.: 'de<strong><em>Duna</em></strong>é'),
    sem inserir espaços antes de pontuação ou dentro de parênteses/aspas.
    """
    if not html:
        return html
    text = str(html)
    # Normaliza espaços presos dentro da borda da tag quando colados à palavra externa
    text = _LEADING_INNER_SPACE_RE.sub(r' \1', text)
    text = _TRAILING_INNER_SPACE_RE.sub(r'\2 ', text)
    # Insere espaço quando a palavra externa está colada diretamente à tag inline
    text = _OPEN_INLINE_GLUED_RE.sub(r' \1', text)
    text = _CLOSE_INLINE_GLUED_RE.sub(r'\1 ', text)
    return text


def strip_raw_citations(text: str) -> str:
    """
    Remove citações numéricas cruas ([1], [2], [1, 2], [1-3]) vindas de importação/IA
    sem afetar links Markdown nem pontuação do texto.
    """
    if not text:
        return text
    cleaned = _RAW_CITATION_RE.sub('', str(text))
    cleaned = _SPACE_BEFORE_PUNCT_RE.sub(r'\1', cleaned)
    cleaned = _MULTI_SPACE_RE.sub(' ', cleaned)
    return cleaned.strip()


def sanitize_imported_news_html(html: str) -> str:
    """Higienização completa aplicada na importação/geração de novos artigos."""
    if not html:
        return html
    return fix_inline_tag_spacing(strip_raw_citations(html))
