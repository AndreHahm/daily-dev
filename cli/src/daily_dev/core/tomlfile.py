"""Comment-preserving edits to a TOML file, for the Codex settings.

tomlkit attaches a comment written after a table's last key to that table, though it reads as the comment of
the next header. These helpers keep such comments in front of the header that follows: a removed table hands
them to the table before it (or to the next header), and an added table takes them over from the table it
follows. Keys are always indexed one level at a time, since ``doc["a.b"]`` names one literal key.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import tomlkit
from tomlkit.container import Container, OutOfOrderTableProxy
from tomlkit.items import AoT, Comment, Table, Whitespace
from tomlkit.toml_document import TOMLDocument

from daily_dev.core.values import same

Node = TOMLDocument | Table | OutOfOrderTableProxy | Container


def load(path: Path) -> TOMLDocument:
    """The document in ``path``, or an empty one when the file is missing."""
    try:
        return tomlkit.parse(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return tomlkit.document()


def dumps(doc: TOMLDocument) -> str:
    return tomlkit.dumps(doc)


def plain(doc: TOMLDocument) -> dict[str, Any]:
    """The document as plain Python values, for validation."""
    return doc.unwrap()


def get(doc: Node, keys: Sequence[str]) -> Any:
    """The value at ``keys``, or None when any part is missing."""
    node: Any = doc
    for key in keys:
        if not isinstance(node, (Mapping, TOMLDocument, Table, OutOfOrderTableProxy, Container)) or key not in node:
            return None
        node = node[key]
    return node


def _parent(doc: TOMLDocument, keys: Sequence[str], *, create: bool) -> Any:
    node: Any = doc
    for key in keys:
        if key not in node:
            if not create:
                return None
            # A plain dict becomes a clean super table: no empty [parent] header.
            node[key] = tomlkit.table(is_super_table=True)
        node = node[key]
        if isinstance(node, AoT) or not hasattr(node, "keys"):
            msg = f"{'.'.join(keys)} is not a table"
            raise TypeError(msg)
    return node


def set_key(doc: TOMLDocument, keys: Sequence[str], value: Any) -> bool:
    """Set one key, creating missing tables; return whether the document changed."""
    *parents, leaf = keys
    node = _parent(doc, parents, create=True)
    if leaf in node:
        if same(plain_value(node[leaf]), value):
            return False
        node[leaf] = value
        return True
    tail = _trailing(node) if isinstance(node, Table) else []
    if tail:
        # The comment read as the next header's; keep it after the new key.
        _drop_trailing(node, len(tail))
    node[leaf] = value
    for item in tail:
        node.value.append(None, item)
    return True


def plain_value(item: Any) -> Any:
    return item.unwrap() if hasattr(item, "unwrap") else item


def _container(node: Any) -> Container | None:
    if isinstance(node, Table):
        return node.value
    if isinstance(node, Container):
        return node
    return None


def _trailing(table: Table) -> list[Comment | Whitespace]:
    """The comments and blank lines after a table's last key."""
    tail: list[Comment | Whitespace] = []
    for key, item in reversed(table.value.body):
        if key is not None or not isinstance(item, (Comment, Whitespace)):
            break
        tail.insert(0, item)
    return tail if any(isinstance(item, Comment) for item in tail) else []


def _drop_trailing(table: Table, count: int) -> None:
    body = table.value.body
    del body[len(body) - count :]


def _child_tables(parent: Any) -> list[str]:
    return [k for k in parent if isinstance(parent[k], Table)]


def _headers(container: Container) -> list[Table]:
    """The tables that print a header, in document order, including nested and out-of-order ones."""
    out: list[Table] = []
    for _, item in container.body:
        if isinstance(item, Table):
            if not item.is_super_table():
                out.append(item)
            out.extend(_headers(item.value))
    return out


def _span(table: Any) -> list[Table]:
    """The headed tables a table prints: itself unless it is a super table, then its descendants."""
    if not isinstance(table, Table):
        return []
    own = [] if table.is_super_table() else [table]
    return own + _headers(table.value)


def _new_table(value: Mapping[str, Any]) -> Table:
    table = tomlkit.table()
    for key, item in value.items():
        table[key] = item
    return table


def _followed(doc: TOMLDocument, key: str) -> bool:
    """Whether another top-level item comes after ``key`` in the document."""
    keys = list(doc.keys())
    return key in keys and keys.index(key) < len(keys) - 1


def set_table(doc: TOMLDocument, parents: Sequence[str], name: str, value: Mapping[str, Any]) -> bool:
    """Add or replace the table ``[<parents>."<name>"]``; return whether the document changed."""
    parent = _parent(doc, parents, create=True)
    if name in parent:
        if same(plain_value(parent[name]), dict(value)):
            return False
        old = parent[name]
        table = _new_table(value)
        for item in _trailing(old) if isinstance(old, Table) else []:
            table.value.append(None, item)
        parent[name] = table
        return True
    siblings = _child_tables(parent)
    table = _new_table(value)
    span = [t for name in siblings for t in _span(parent[name])]
    if span:
        last = span[-1]
        tail = _trailing(last)
        if tail:
            # The comment read as the next header's; keep it there, after the new table.
            _drop_trailing(last, len(tail))
            for item in tail:
                table.value.append(None, item)
        elif parents and _followed(doc, parents[0]):
            # Without this, the next header would follow the new table's last key with no blank line.
            table.value.append(None, tomlkit.nl())
    parent[name] = table
    return True


def remove_table(doc: TOMLDocument, parents: Sequence[str], name: str) -> bool:
    """Remove ``[<parents>."<name>"]``, keeping a trailing comment in front of the next header."""
    parent = _parent(doc, parents, create=False)
    if parent is None or name not in parent:
        return False
    order = _headers(doc)
    block = {id(t) for t in _span(parent[name])}
    places = [i for i, t in enumerate(order) if id(t) in block]
    tail: list[Comment | Whitespace] = []
    before = after = None
    if places:
        first, last = places[0], places[-1]
        tail = _trailing(order[last])
        before = order[first - 1] if first > 0 else None
        after = order[last + 1] if last + 1 < len(order) else None
    del parent[name]
    if tail:
        if before is not None:
            # Its own trailing comment introduced the removed table; the removed table's introduces the next.
            _drop_trailing(before, len(_trailing(before)))
            for item in tail:
                before.value.append(None, item)
        elif after is not None:
            after.trivia.indent = "".join(item.as_string() for item in tail) + after.trivia.indent
    if parents and not list(parent):
        grand = _parent(doc, parents[:-1], create=False)
        if grand is not None:
            del grand[parents[-1]]
    return True


def remove_key(doc: TOMLDocument, keys: Sequence[str]) -> bool:
    """Remove one key, then each table it leaves empty; return whether the document changed."""
    *parents, leaf = keys
    try:
        node = _parent(doc, parents, create=False)
    except TypeError:
        return False
    if node is None or leaf not in node:
        return False
    del node[leaf]
    for depth in range(len(parents), 0, -1):
        table = _parent(doc, parents[:depth], create=False)
        if table is None or list(table) or _comments(table):
            break  # a table that still holds a key or the user's comment stays
        remove_table(doc, parents[: depth - 1], parents[depth - 1])
    return True


def _comments(table: Any) -> bool:
    body = _container(table)
    return body is not None and any(isinstance(item, Comment) for _, item in body.body)
