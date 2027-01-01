"""
Utilitários de higienização de HTML e texto para artigos da CG.Fandom News.
"""

import html as html_lib
import re

# Caracteres invisíveis de largura zero frequentemente inseridos por editores (CKEditor5 / copy-paste)
_ZERO_WIDTH_RE = re.compile(
    r'(?:[\u200b\u200c\u200d\ufeff]|&#8203;|&#x200b;|&ZeroWidthSpace;)',
    re.IGNORECASE,
)

# Tags inline de fraseado onde espaços podem se perder ao redor das bordas
_INLINE_PHRASING_TAGS = frozenset({
    'em', 'i', 'strong', 'b', 'span', 'a', 'cite', 'u', 'mark',
    'small', 'abbr', 'font', 'q', 'dfn', 'ins', 'del', 's', 'sub', 'sup',
})

# Tags cujo conteúdo nunca deve ser alterado
_RAW_CONTENT_TAGS = frozenset({'script', 'style', 'pre', 'code', 'textarea'})

_HTML_TOKEN_RE = re.compile(r'(<!--.*?-->|<[^>]+>)', re.DOTALL)
_TAG_NAME_RE = re.compile(r'^<\s*(/?)\s*([a-zA-Z][a-zA-Z0-9:-]*)\b')

_END_ENTITY_RE = re.compile(r'&(?:#\d+|#x[0-9a-fA-F]+|[a-zA-Z]+);$')
_START_ENTITY_RE = re.compile(r'^&(?:#\d+|#x[0-9a-fA-F]+|[a-zA-Z]+);')

_OPEN_QUOTE_ENTITIES = frozenset({'&ldquo;', '&lsquo;', '&laquo;', '&quot;', '&apos;', '&#39;', '&#34;'})
_CLOSE_QUOTE_ENTITIES = frozenset({'&rdquo;', '&rsquo;', '&raquo;', '&quot;', '&apos;', '&#39;', '&#34;'})
_NBSP_ENTITIES = frozenset({'&nbsp;', '&#160;', '&#xa0;'})

# Citações numéricas cruas de importação/IA/Wikipedia (ex.: [1], [2], [1, 2], [1-3], [1][2])
# Não remove links Markdown [1](https://...) pois exige que não seja seguido por '('
_RAW_CITATION_RE = re.compile(
    r'(?:\s*\[\s*\d+(?:\s*[-–,]\s*\d+)*\s*\])+(?!\s*\()',
)
_SPACE_BEFORE_PUNCT_RE = re.compile(r' +([,.;:!?])')
_MULTI_SPACE_RE = re.compile(r'[ \t]{2,}')


def _parse_tag(token: str):
    """Retorna (is_closing, tag_name_lower) ou (None, None) para comentário/não-tag."""
    if token.startswith('<!--'):
        return None, 'comment'
    match = _TAG_NAME_RE.match(token)
    if not match:
        return None, None
    return bool(match.group(1)), match.group(2).lower()


def _ends_with_space(text: str) -> bool:
    if not text:
        return False
    if text[-1].isspace():
        return True
    ent = _END_ENTITY_RE.search(text)
    return bool(ent and ent.group(0).lower() in _NBSP_ENTITIES)


def _starts_with_space(text: str) -> bool:
    if not text:
        return False
    if text[0].isspace():
        return True
    ent = _START_ENTITY_RE.match(text)
    return bool(ent and ent.group(0).lower() in _NBSP_ENTITIES)


def _needs_space_between(left_text: str, right_text: str) -> bool:
    """Decide se dois nós de texto adjacentes separados por tags inline precisam de espaço."""
    if not left_text or not right_text:
        return False
    if _ends_with_space(left_text) or _starts_with_space(right_text):
        return False

    end_ent_match = _END_ENTITY_RE.search(left_text)
    start_ent_match = _START_ENTITY_RE.match(right_text)
    end_ent = end_ent_match.group(0).lower() if end_ent_match else None
    start_ent = start_ent_match.group(0).lower() if start_ent_match else None

    if end_ent in _OPEN_QUOTE_ENTITIES or start_ent in _CLOSE_QUOTE_ENTITIES:
        return False

    left_ch = left_text[-1]
    right_ch = right_text[0]

    # Nunca inserir espaço antes de pontuação de fechamento ou hífen/barra
    if right_ch in ',.;:!?)]}”’»"\'-/':
        return False
    # Nunca inserir espaço depois de pontuação de abertura ou hífen/barra
    if left_ch in '([{“‘«"\'-/':
        return False

    # Se terminar em entidade HTML (ex.: &mdash;), não confundir ';' com ponto-e-vírgula
    left_is_word = (not end_ent) and left_ch.isalnum()
    right_is_word = (not start_ent) and right_ch.isalnum()
    left_is_sep_punct = (
        (not end_ent and left_ch in ',.;:!?)]}”’»')
        or (end_ent in _CLOSE_QUOTE_ENTITIES)
    )
    right_is_open_punct = (
        (not start_ent and right_ch in '([“‘«')
        or (start_ent in _OPEN_QUOTE_ENTITIES)
    )

    return (
        (left_is_word and right_is_word)
        or (left_is_sep_punct and right_is_word)
        or (left_is_word and right_is_open_punct)
    )


def fix_inline_tag_spacing(html: str) -> str:
    """
    Garante espaço adequado ao redor de tags inline (<em>, <i>, <strong>, <b>, <span>, <a>, etc.),
    incluindo tags aninhadas, pontuação colada (ex.: 'HBO,<em>Game of Thrones</em>não') e
    remoção de zero-width spaces invisíveis (\\u200b) inseridos por editores/copy-paste.
    """
    if not html:
        return html

    text = _ZERO_WIDTH_RE.sub('', str(html))
    tokens = [tok for tok in _HTML_TOKEN_RE.split(text) if tok]
    if len(tokens) < 2:
        return text

    # Classificar cada token
    kinds = []
    raw_depth = 0
    for tok in tokens:
        if tok.startswith('<'):
            is_close, tag_name = _parse_tag(tok)
            if tag_name in _RAW_CONTENT_TAGS:
                if not is_close and not tok.rstrip().endswith('/>'):
                    raw_depth += 1
                elif is_close and raw_depth > 0:
                    raw_depth -= 1
                kinds.append(('block', None))
            elif raw_depth > 0:
                kinds.append(('raw', None))
            elif tag_name == 'comment' or tag_name in _INLINE_PHRASING_TAGS:
                kinds.append(('inline_tag', is_close))
            else:
                kinds.append(('block', None))
        else:
            kinds.append(('raw' if raw_depth > 0 else 'text', None))

    # Percorrer pares de nós de texto separados apenas por tags inline
    n = len(tokens)
    i = 0
    while i < n:
        if kinds[i][0] != 'text':
            i += 1
            continue

        j = i + 1
        inline_indices = []
        while j < n and kinds[j][0] == 'inline_tag':
            inline_indices.append(j)
            j += 1

        if inline_indices and j < n and kinds[j][0] == 'text':
            left_text = tokens[i]
            right_text = tokens[j]
            tag_flags = [kinds[idx][1] for idx in inline_indices if kinds[idx][1] is not None]

            # Normalizar espaço preso na borda interna quando a palavra externa está colada
            if tag_flags and all(flag is False for flag in tag_flags):
                if left_text and not _ends_with_space(left_text) and right_text and right_text[0] in ' \t\xa0':
                    stripped_right = right_text.lstrip(' \t\xa0')
                    if stripped_right:
                        tokens[i] = left_text + ' '
                        tokens[j] = stripped_right
                        left_text = tokens[i]
                        right_text = tokens[j]
            elif tag_flags and all(flag is True for flag in tag_flags):
                if right_text and not _starts_with_space(right_text) and left_text and left_text[-1] in ' \t\xa0':
                    stripped_left = left_text.rstrip(' \t\xa0')
                    if stripped_left:
                        tokens[i] = stripped_left
                        tokens[j] = ' ' + right_text
                        left_text = tokens[i]
                        right_text = tokens[j]

            # Inserir espaço ausente entre palavras/pontuação coladas através de tags inline
            if _needs_space_between(left_text, right_text):
                # Se há transição fechamento -> abertura (ex.: </em><strong>), inserir entre elas
                boundary_idx = None
                for k in range(len(inline_indices) - 1):
                    cur_flag = kinds[inline_indices[k]][1]
                    nxt_flag = kinds[inline_indices[k + 1]][1]
                    if cur_flag is True and nxt_flag is False:
                        boundary_idx = inline_indices[k]
                        break

                if boundary_idx is not None:
                    tokens[boundary_idx] = tokens[boundary_idx] + ' '
                elif tag_flags and tag_flags[0] is False:
                    tokens[i] = tokens[i] + ' '
                else:
                    tokens[j] = ' ' + tokens[j]

        i = j

    return ''.join(tokens)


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


_FIGURE_NO_CAPTION_FOLLOWED_BY_P_RE = re.compile(
    r'(<figure\b[^>]*>(?:(?!</figure>).)*?<img\b[^>]*>(?:(?!</figure>).)*?)(</figure>)'
    r'((?:\s|<p>\s*(?:&nbsp;|\xa0|<br\s*/?>)*\s*</p>)*)'
    r'<p\b[^>]*>(.*?)</p>',
    re.IGNORECASE | re.DOTALL,
)

_FIGURE_BLOCK_RE = re.compile(
    r'<figure\b[^>]*>.*?</figure>',
    re.IGNORECASE | re.DOTALL,
)

_IMG_TAG_RE = re.compile(r'<img\b([^>]*)>', re.IGNORECASE | re.DOTALL)
_ALT_ATTR_RE = re.compile(r'\balt\s*=\s*(["\'])(.*?)\1', re.IGNORECASE | re.DOTALL)
_FIGCAPTION_RE = re.compile(r'<figcaption\b[^>]*>(.*?)</figcaption>', re.IGNORECASE | re.DOTALL)
_HTML_TAG_STRIP_RE = re.compile(r'<[^>]+>')

_CAPTION_PREFIXES = (
    'arte gerada por ia',
    'arte:',
    'imagem:',
    'imagem ',
    'ilustração',
    'ilustracao',
    'foto:',
    'fotografia:',
    'crédito',
    'credito',
    'fonte:',
    'legenda:',
    'divulgação',
    'divulgacao',
    'reprodução',
    'reproducao',
    'cena de ',
    'capa:',
)

_EMPHASIS_ONLY_P_RE = re.compile(
    r'^\s*<(?:em|i|small)\b[^>]*>(.*?)</(?:em|i|small)>\s*$',
    re.IGNORECASE | re.DOTALL,
)


def _strip_html_plain(fragment: str) -> str:
    plain = _HTML_TAG_STRIP_RE.sub('', fragment or '')
    plain = html_lib.unescape(plain)
    return re.sub(r'\s+', ' ', plain).strip()


def _looks_like_image_caption(p_inner_html: str) -> bool:
    plain = _strip_html_plain(p_inner_html)
    if not plain or len(plain) < 3 or len(plain) > 240:
        return False
    lower = plain.lower()
    if any(lower.startswith(prefix) for prefix in _CAPTION_PREFIXES):
        return True
    if _EMPHASIS_ONLY_P_RE.match(p_inner_html or ''):
        return True
    return False


def _ensure_figure_img_alt(figure_match: re.Match) -> str:
    fig_html = figure_match.group(0)
    if not _IMG_TAG_RE.search(fig_html):
        return fig_html

    cap_match = _FIGCAPTION_RE.search(fig_html)
    cap_plain = _strip_html_plain(cap_match.group(1)) if cap_match else ''
    fallback_alt = (cap_plain[:160] if cap_plain else 'Imagem ilustrativa do artigo')
    escaped_alt = html_lib.escape(fallback_alt, quote=True)

    def _patch_img(img_match: re.Match) -> str:
        attrs = img_match.group(1)
        alt_m = _ALT_ATTR_RE.search(attrs)
        if alt_m:
            if alt_m.group(2).strip():
                return img_match.group(0)
            new_attrs = _ALT_ATTR_RE.sub(f'alt="{escaped_alt}"', attrs, count=1)
            return f'<img{new_attrs}>'
        return f'<img{attrs} alt="{escaped_alt}">'

    return _IMG_TAG_RE.sub(_patch_img, fig_html, count=1)


def normalize_article_figures(html: str) -> str:
    """
    Normaliza <figure><img> no corpo do artigo sem afetar capas de destaque:
    1. Preserva todas as <figure><img> com ou sem <figcaption>.
    2. Promove parágrafo de legenda digitado logo abaixo de </figure> para <figcaption>.
    3. Garante atributo alt não-vazio nas imagens internas (acessibilidade/SEO).
    """
    if not html or '<figure' not in str(html).lower():
        return html

    text = str(html)

    def _promote_caption(match: re.Match) -> str:
        fig_inner, fig_close, _between, p_inner = match.groups()
        # Se a figure já possui figcaption, manter intacta
        if '<figcaption' in fig_inner.lower():
            return match.group(0)
        if _looks_like_image_caption(p_inner):
            return f'{fig_inner}<figcaption>{p_inner.strip()}</figcaption>{fig_close}'
        return match.group(0)

    text = _FIGURE_NO_CAPTION_FOLLOWED_BY_P_RE.sub(_promote_caption, text)
    text = _FIGURE_BLOCK_RE.sub(_ensure_figure_img_alt, text)
    return text
