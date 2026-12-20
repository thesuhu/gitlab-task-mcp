"""Parser checklist murni: teks masuk, task terstruktur keluar; tanpa I/O."""

from hashlib import sha256
import json
import re
import unicodedata

from markdown_it import MarkdownIt
from markdown_it.token import Token
from pydantic import BaseModel, Field
from typing import Literal

MAX_BYTES = 1_048_576
MAX_TASKS = 500
CHECKBOX = re.compile(r'^\[([ xX])\](?:\s+|$)')
TASK_ID = re.compile(r'<!--\s*task-id:\s*([A-Za-z0-9_.:-]{1,128})\s*-->')
RESERVED = re.compile(r'<!--\s*gitlab-task-mcp:', re.IGNORECASE)


class ParsedTask(BaseModel):
    item_id: str
    explicit_id: str | None = None
    title: str
    body: str
    categories: list[str] = Field(default_factory=list)
    parent_titles: list[str] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)
    state: Literal['opened', 'closed']
    source_line: int
    conflicts: list[str] = Field(default_factory=list)


def digest(value: str) -> str:
    return sha256(value.encode('utf-8')).hexdigest()


def _plain(token: Token, *, first_line: bool = False) -> str:
    children = token.children or []
    if first_line:
        children = children[:next((i for i, t in enumerate(children) if t.type in ('softbreak', 'hardbreak')), len(children))]
    return ''.join(
        child.content if child.type in ('text', 'code_inline', 'image')
        else ' ' if child.type in ('softbreak', 'hardbreak') else ''
        for child in children
    ).strip()


def _normalized(value: str) -> str:
    return ' '.join(unicodedata.normalize('NFC', value).split())


def parse_checklist(markdown_content: str) -> list[ParsedTask]:
    if len(markdown_content.encode('utf-8')) > MAX_BYTES:
        raise ValueError('Markdown melebihi batas 1 MiB.')
    if '\x00' in markdown_content:
        raise ValueError('Markdown tidak boleh memuat karakter NUL.')
    if RESERVED.search(markdown_content):
        raise ValueError('Marker gitlab-task-mcp tidak boleh berasal dari Markdown input.')
    # Token.map memakai baris CommonMark (LF/CRLF/CR), bukan pemisah Unicode
    # yang juga dikenali str.splitlines(). Pertahankan karakter rincian tersebut.
    markdown_content = markdown_content.replace('\r\n', '\n').replace('\r', '\n')
    parser = MarkdownIt('commonmark')
    env: dict = {}
    tokens = parser.parse(markdown_content, env)
    lines = markdown_content.split('\n')
    stack: list[int] = []
    ends: dict[int, int] = {}
    for index, token in enumerate(tokens):
        if token.type == 'list_item_open':
            stack.append(index)
        elif token.type == 'list_item_close':
            ends[stack.pop()] = index
    heading_path: list[tuple[int, str]] = []
    candidates: list[tuple[int, int, Token, list[str]]] = []
    for index, token in enumerate(tokens):
        if token.type == 'heading_open' and token.level == 0:
            level = int(token.tag[1:])
            while heading_path and heading_path[-1][0] >= level:
                heading_path.pop()
            heading_path.append((level, _plain(tokens[index + 1])))
        if token.type != 'list_item_open':
            continue
        end = ends[index]
        inline = next((child for child in tokens[index + 1:end]
                       if child.type == 'inline' and child.level == token.level + 2), None)
        if inline is not None and CHECKBOX.match(inline.content):
            candidates.append((index, end, inline, [title for _, title in heading_path]))
    if len(candidates) > MAX_TASKS:
        raise ValueError('Checklist melebihi batas 500 task.')
    result: list[ParsedTask] = []
    for index, end, inline, categories in candidates:
        start_line, end_line = tokens[index].map
        descendants = [(child, child_end) for child, child_end, _, _ in candidates if index < child < child_end < end]
        excluded = set()
        for child, _ in descendants:
            begin, finish = tokens[child].map
            excluded.update(range(begin, finish))
        kept = [line for line in range(start_line, end_line) if line not in excluded]
        first = lines[start_line]
        prefix = re.match(r'^.*?(?:[-+*]|[0-9]+[.)])\s+\[[ xX]\][ \t]*', first)
        if prefix:
            # Hapus indent list, bukan indent tambahan yang menyatakan code block.
            bullet_prefix = re.match(r'^.*?(?:[-+*]|[0-9]+[.)])\s+', first).group()
            indent = len(re.sub(r'^\s*(?:>\s?)+', '', bullet_prefix).expandtabs(4))
            body_lines = [first[prefix.end():]]
            for line_no in kept[1:]:
                line = re.sub(r'^\s*(?:>\s?)+', '', lines[line_no])
                body_lines.append(re.sub(r'^ {0,' + str(indent) + r'}', '', line))
        else:
            body_lines = [CHECKBOX.sub('', inline.content, count=1)] + [lines[line] for line in kept[1:]]
        body = '\n'.join(body_lines).rstrip()
        item_tokens = [token for token in tokens[index + 1:end] if token.map and token.map[0] not in excluded]
        links: list[str] = []
        for token in item_tokens:
            for child in token.children or []:
                if child.type in ('link_open', 'image'):
                    url = child.attrGet('href' if child.type == 'link_open' else 'src')
                    if url and url not in links:
                        links.append(url)
        references = []
        for reference in env.get('references', {}).values():
            if reference.get('href') in links and reference.get('map'):
                begin, finish = reference['map']
                definition = '\n'.join(lines[begin:finish])
                if definition not in body and definition not in references:
                    references.append(definition)
        if references:
            body += '\n\n' + '\n'.join(references)
        explicit_ids = TASK_ID.findall(body)
        conflicts = []
        if len(explicit_ids) > 1 or ('task-id:' in body and not explicit_ids):
            conflicts.append('AMBIGUOUS_EXPLICIT_ID')
        explicit_id = explicit_ids[0] if len(explicit_ids) == 1 else None
        title = _normalized(CHECKBOX.sub('', _plain(inline, first_line=True), count=1))
        if not title:
            raise ValueError('Task checklist tidak memiliki teks.')
        title = title if len(title) <= 200 else title[:197] + '...'
        identity = 'explicit:' + explicit_id if explicit_id else 'fallback:' + json.dumps(
            [categories, _normalized(TASK_ID.sub('', body))], ensure_ascii=False,
        )
        parents = [task.title for task, (other, other_end, _, _) in zip(result, candidates)
                   if other < index < end < other_end]
        result.append(ParsedTask(
            item_id=digest(identity), explicit_id=explicit_id, title=title, body=body,
            categories=categories, parent_titles=parents, links=links,
            state='closed' if CHECKBOX.match(inline.content).group(1).lower() == 'x' else 'opened',
            source_line=start_line + 1, conflicts=conflicts,
        ))
    return result
