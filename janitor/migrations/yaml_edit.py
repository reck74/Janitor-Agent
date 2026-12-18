"""Minimal edits to a user's ``config.yaml`` that keep every other byte (directive #10).

A layout step describes what it wants as actions (:class:`SetKey`, :class:`ExtendList`,
:class:`ReplaceList`) planned on the plain dict, and this module writes them into the
text in one of two ways:

* :func:`edit_text` — ruamel round-trip, used only when a no-op round-trip of the file
  reproduces it byte for byte (indentation guessed from the file; BOM, CRLF and a
  missing final newline are taken off and put back). Comments that trail the block
  being extended stay where they were: below the new lines, above whatever they
  described. Raises :class:`Unsupported` otherwise.
* :func:`append_text` — the fallback: only whole top-level sections the file lacks are
  appended at its end, as plain text. Anything else is handed back for the user.

Either way the caller checks the result with :func:`hermes_yaml.safe_load` against
:func:`apply_plain` before writing.
"""

from __future__ import annotations

import copy
import itertools
import re
from contextlib import contextmanager
from dataclasses import dataclass
from io import StringIO
from typing import Any, Iterator, Optional, Sequence

import hermes_yaml as yaml


class Unsupported(Exception):
    """The file cannot be edited without rewriting text outside the change."""


@dataclass(frozen=True)
class SetKey:
    path: tuple[str, ...]
    value: Any


@dataclass(frozen=True)
class ExtendList:
    path: tuple[str, ...]
    items: tuple


@dataclass(frozen=True)
class ReplaceList:
    path: tuple[str, ...]
    items: tuple


Action = SetKey | ExtendList | ReplaceList


# ── plain dicts ──────────────────────────────────────────────────────────────


def _nested(path: Sequence[str], value: Any) -> Any:
    for key in reversed(path):
        value = {key: value}
    return value


def apply_plain(config: dict, actions: Sequence[Action]) -> dict:
    """What ``config`` must read as once ``actions`` are written."""
    new = copy.deepcopy(config)
    for action in actions:
        node = new
        for key in action.path[:-1]:
            if not isinstance(node.get(key), dict):
                node[key] = {}
            node = node[key]
        leaf = action.path[-1]
        if isinstance(action, SetKey):
            node[leaf] = copy.deepcopy(action.value)
        elif isinstance(action, ExtendList):
            node[leaf] = list(node.get(leaf) or []) + list(action.items)
        else:
            node[leaf] = list(action.items)
    return new


# ── text format: BOM, line endings, final newline ────────────────────────────


@dataclass(frozen=True)
class _Format:
    bom: bool
    crlf: bool
    final_newline: bool


def _split_format(text: str) -> tuple[str, _Format]:
    bom = text.startswith("﻿")
    body = text[1:] if bom else text
    crlf = "\r\n" in body
    if crlf:
        if body.count("\r") != body.count("\r\n") or body.count("\n") != body.count("\r\n"):
            raise Unsupported("mezcla finales de línea")
        body = body.replace("\r\n", "\n")
    elif "\r" in body:
        raise Unsupported("usa finales de línea \\r sueltos")
    final_newline = body.endswith("\n") or not body
    if not final_newline:
        body += "\n"
    return body, _Format(bom, crlf, final_newline)


def _join_format(body: str, fmt: _Format) -> str:
    if not fmt.final_newline and body.endswith("\n"):
        body = body[:-1]
    if fmt.crlf:
        body = body.replace("\n", "\r\n")
    return ("﻿" if fmt.bom else "") + body


# ── round-trip editing ───────────────────────────────────────────────────────


def _mapping_indent(body: str) -> Optional[int]:
    """Indent of the first nested mapping key, relative to its parent key."""
    lines = [ln for ln in body.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    for parent, child in itertools.pairwise(lines):
        if parent.lstrip().startswith("- ") or not parent.split("#", 1)[0].rstrip().endswith(":"):
            continue
        if child.lstrip().startswith("-"):
            continue
        step = (len(child) - len(child.lstrip())) - (len(parent) - len(parent.lstrip()))
        if step > 0:
            return step
    return None


def _yaml_for(body: str):
    from ruamel.yaml.util import load_yaml_guess_indent

    try:
        # ruamel guesses the block sequence's content indent and its dash offset.
        _, seq_indent, dash_offset = load_yaml_guess_indent(body)
    except Exception as exc:  # health: allow BLE001 -- any parser error means "cannot round-trip"
        raise Unsupported(f"no se deja leer en modo edición ({exc})") from exc
    mapping = _mapping_indent(body) or seq_indent or 2
    if dash_offset is None:  # no block list yet: new ones in hermes_yaml's style
        dash_offset, seq_indent = 2, mapping + 2
    rt = yaml.roundtrip_yaml()
    rt.indent(mapping=mapping, sequence=seq_indent or mapping + dash_offset, offset=dash_offset)
    # ruamel writes a null as nothing; a file that spells it ``null`` (hermes_yaml.safe_dump
    # does) keeps that spelling. A file mixing both spellings fails the no-op check.
    if re.search(r":[ \t]+null[ \t]*(#.*)?$", body, re.MULTILINE):
        rt.Representer = _NullRepresenter
    return rt


def _null_spelled_out(representer, _data):
    return representer.represent_scalar("tag:yaml.org,2002:null", "null")


def _null_representer_class():
    from ruamel.yaml.representer import RoundTripRepresenter

    # A subclass: add_representer on ruamel's class would change every round-trip writer
    # in the process.
    cls = type("_NullRepresenter", (RoundTripRepresenter,), {})
    cls.add_representer(type(None), _null_spelled_out)
    return cls


_NullRepresenter = _null_representer_class()


def _dump(rt, doc) -> str:
    out = StringIO()
    rt.dump(doc, out)
    return out.getvalue()


def _tail_slot(node) -> Optional[tuple[dict, Any, int]]:
    """Comment slot of the deepest last element of ``node``: where ruamel keeps the comment
    lines that follow the block (``(ca.items, key or index, position)``)."""
    from ruamel.yaml.comments import CommentedMap, CommentedSeq

    if isinstance(node, CommentedMap) and node:
        key = list(node)[-1]
        inner = _tail_slot(node[key])
        return inner or (node.ca.items, key, 2)
    if isinstance(node, CommentedSeq) and node:
        inner = _tail_slot(node[-1])
        return inner or (node.ca.items, len(node) - 1, 0)
    return None


def _detach(slot: Optional[tuple[dict, Any, int]]) -> str:
    """Take the comment lines after the element's own line out of ``slot``; return them."""
    if slot is None:
        return ""
    items, idx, pos = slot
    entry = items.get(idx)
    token = entry[pos] if entry else None
    if token is None:
        return ""
    own, _, rest = token.value.partition("\n")
    if not rest:
        return ""
    if own.strip():
        token.value = own + "\n"
    else:
        entry[pos] = None
    return rest


def _attach(slot: Optional[tuple[dict, Any, int]], rest: str) -> None:
    from ruamel.yaml.error import CommentMark
    from ruamel.yaml.tokens import CommentToken

    if not rest:
        return
    if slot is None:
        raise Unsupported("no sé dónde dejar sus comentarios")
    items, idx, pos = slot
    entry = items.setdefault(idx, [None, None, None, None])
    while len(entry) <= pos:
        entry.append(None)
    token = entry[pos]
    if token is None:
        entry[pos] = CommentToken("\n" + rest, CommentMark(0), None)
    else:
        token.value = (token.value if token.value.endswith("\n") else token.value + "\n") + rest


@contextmanager
def _keep_tail(node, owner: Optional[tuple[Any, Any]]) -> Iterator[None]:
    """Comments after ``node``'s block stay after it while its end changes."""
    rest = _detach(_tail_slot(node))
    yield
    slot = _tail_slot(node)
    if slot is None and owner is not None:
        parent, key = owner
        slot = (parent.ca.items, key, 2)
    _attach(slot, rest)


def _rt_value(value: Any):
    from ruamel.yaml.comments import CommentedMap, CommentedSeq

    if isinstance(value, dict):
        out = CommentedMap()
        for k, v in value.items():
            out[k] = _rt_value(v)
        return out
    if isinstance(value, (list, tuple)):
        return CommentedSeq(_rt_value(v) for v in value)
    return value


def _set_in(node, key: str, value: Any, owner) -> None:
    """``node[key] = value`` with the comments around ``key`` left in their lines."""
    with _keep_tail(node, owner):
        if key in node:  # a null section replaced by a mapping: its following lines move below it
            rest = _detach((node.ca.items, key, 2))
            node[key] = value
            _attach(_tail_slot(value) or (node.ca.items, key, 2), rest)
        else:
            node[key] = value


def _walk(doc, path: Sequence[str], leaf_value: Any):
    """Return ``(node, owner)`` for ``path``; a missing/null section gets ``leaf_value`` nested
    under it and ``(None, None)`` comes back."""
    node, owner = doc, None
    for i, key in enumerate(path):
        current = node.get(key) if key in node else None
        if current is None:
            _set_in(node, key, _rt_value(_nested(path[i + 1:], leaf_value)), owner)
            return None, None
        if not isinstance(current, dict):
            raise Unsupported(f"{'.'.join(path[: i + 1])} no es una sección")
        node, owner = current, (node, key)
    return node, owner


def _sync_seq(seq, target: list) -> None:
    for i in range(len(seq) - 1, -1, -1):
        if seq[i] not in target:
            del seq[i]
    if [v for v in target if v in seq] != list(seq):
        del seq[:]
    for i, value in enumerate(target):
        if i >= len(seq) or seq[i] != value:
            seq.insert(i, value)


def _apply_rt(doc, action: Action) -> None:
    from ruamel.yaml.comments import CommentedSeq

    *parents, leaf = action.path
    if isinstance(action, SetKey):
        node, owner = _walk(doc, parents, {leaf: action.value})
        if node is not None:
            _set_in(node, leaf, _rt_value(action.value), owner)
        return
    items = list(action.items)
    node, owner = _walk(doc, parents, {leaf: items})
    if node is None:
        return
    current = node.get(leaf)
    if current is None:
        _set_in(node, leaf, _rt_value(items), owner)
        return
    if not isinstance(current, CommentedSeq):
        raise Unsupported(f"{'.'.join(action.path)} no es una lista")
    target = list(current) + items if isinstance(action, ExtendList) else items
    with _keep_tail(current, (node, leaf)):
        _sync_seq(current, target)


def edit_text(text: str, actions: Sequence[Action]) -> str:
    """``text`` with ``actions`` written in place; :class:`Unsupported` when it cannot be done
    without touching other bytes."""
    from ruamel.yaml.comments import CommentedMap

    body, fmt = _split_format(text)
    rt = _yaml_for(body)
    if _dump(rt, rt.load(body)) != body:
        raise Unsupported("tiene un formato que no sé reescribir sin tocar otras líneas")
    doc = rt.load(body)
    if not isinstance(doc, CommentedMap):
        raise Unsupported("no es un mapa YAML")
    for action in actions:
        _apply_rt(doc, action)
    return _join_format(_dump(rt, doc), fmt)


def append_text(text: str, actions: Sequence[Action], config: dict) -> tuple[str, list[Action]]:
    """Fallback: append the top-level sections ``config`` lacks entirely; return the new text
    and the actions it could not write."""
    body, fmt = _split_format(text)
    sections: dict[str, list[Action]] = {}
    left: list[Action] = []
    for action in actions:
        top = action.path[0]
        (sections.setdefault(top, []) if top not in config else left).append(action)
    for top, group in sections.items():
        block = apply_plain({}, group)
        body += yaml.safe_dump(block, sort_keys=False, allow_unicode=True, default_flow_style=False,
                               width=yaml.ROUNDTRIP_YAML_WIDTH)
    return _join_format(body, fmt), left
