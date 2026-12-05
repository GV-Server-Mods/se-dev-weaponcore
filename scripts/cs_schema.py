#!/usr/bin/env python3
"""Parsers for WeaponCore/CoreParts C#: the definition structs (schema) and part definition files (values)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT_TYPES = (
    "WeaponDefinition",
    "ArmorDefinition",
    "UpgradeDefinition",
    "SupportDefinition",
    "ProjectileTagDefinition",
    "ProjectileTagAssignment",
    "ConsumeableDef",
    "ContainerDefinition",
)
WRAPPER_SCOPES = ("Structure", "WcApiDef")

DECL_RE = re.compile(r"\b(class|struct|enum)\s+(\w+)")
FIELD_RE = re.compile(r"\[ProtoMember\((\d+)\)\]\s*(?:internal|public)\s+(.+?)\s+(\w+)\s*;")
COMMENTED_FIELD_RE = re.compile(r"^\s*//\s*\[ProtoMember\((\d+)\)\]\s*(?:internal|public)\s+(.+?)\s+(\w+)\s*;")
ENUM_MEMBER_RE = re.compile(r"^\s*(\w+)\s*(?:=\s*([^,]+?))?\s*$")


@dataclass
class Field:
    proto: int
    type: str
    name: str
    line: int
    deprecated: bool = False
    commented_out: bool = False


@dataclass
class TypeInfo:
    qname: str
    kind: str
    line: int
    fields: list[Field] = field(default_factory=list)
    enum_members: list[tuple[str, int]] = field(default_factory=list)


@dataclass
class Schema:
    path: Path
    types: dict[str, TypeInfo]

    def resolve(self, scope: str, type_name: str) -> str | None:
        """Resolve a C# type name used inside `scope` to a qualified schema type, or None for leaf types."""
        base = base_type(type_name)
        if base is None:
            return None
        parts = scope.split(".") if scope else []
        for depth in range(len(parts), -1, -1):
            candidate = ".".join(parts[:depth] + [base])
            if candidate in self.types:
                return candidate
        return self.find_by_short_name(base)

    def find_by_short_name(self, name: str) -> str | None:
        matches = [q for q in self.types if q == name or q.endswith("." + name)]
        if not matches:
            return None
        return min(matches, key=lambda q: (q.count("."), q))

    def field_of(self, qname: str, name: str) -> Field | None:
        info = self.types.get(qname)
        if info is None:
            return None
        for f in info.fields:
            if f.name == name and not f.commented_out:
                return f
        return None


def base_type(type_name: str) -> str | None:
    """Element type of an array, or None for generics."""
    if "<" in type_name:
        return None
    return type_name.replace("[]", "").strip()


def is_array(type_name: str) -> bool:
    return type_name.strip().endswith("[]")


def strip_line_comment(line: str) -> tuple[str, str]:
    idx = line.find("//")
    if idx < 0:
        return line, ""
    return line[:idx], line[idx + 2:]


def parse_schema(path: Path) -> Schema:
    """Parse a CoreParts Structure.cs or WeaponCore CoreDefinitions.cs into types and proto fields."""
    types: dict[str, TypeInfo] = {}
    stack: list[str | None] = []
    pending: tuple[str, str, int] | None = None
    text = path.read_text(encoding="utf-8-sig")
    for lineno, raw in enumerate(text.splitlines(), start=1):
        code, comment = strip_line_comment(raw)
        scope = current_scope(stack)
        commented = COMMENTED_FIELD_RE.match(raw)
        if commented and scope in types:
            proto, ftype, name = commented.groups()
            types[scope].fields.append(Field(int(proto), ftype.strip(), name, lineno, commented_out=True))
            continue
        decl = DECL_RE.search(code)
        if decl and "namespace" not in code:
            pending = (decl.group(1), decl.group(2), lineno)
        fmatch = FIELD_RE.search(code)
        if fmatch and scope in types:
            proto, ftype, name = fmatch.groups()
            deprecated = "deprecated" in comment.lower()
            types[scope].fields.append(Field(int(proto), ftype.strip(), name, lineno, deprecated=deprecated))
        elif scope in types and types[scope].kind == "enum" and not decl:
            add_enum_members(types[scope], code)
        for ch in code:
            if ch == "{":
                if pending is not None:
                    kind, name, decl_line = pending
                    pending = None
                    qname = name if name in WRAPPER_SCOPES else join_scope(current_scope(stack), name)
                    if name in WRAPPER_SCOPES:
                        stack.append(None)
                        continue
                    types[qname] = TypeInfo(qname, kind, decl_line)
                    stack.append(qname)
                else:
                    stack.append(None)
            elif ch == "}":
                if stack:
                    stack.pop()
    return Schema(path, types)


def add_enum_members(info: TypeInfo, code: str) -> None:
    for piece in code.replace("{", " ").replace("}", " ").split(","):
        piece = piece.strip()
        if not piece:
            continue
        m = ENUM_MEMBER_RE.match(piece)
        if not m:
            continue
        name, value = m.groups()
        if value is not None:
            number = parse_enum_value(value)
        else:
            number = info.enum_members[-1][1] + 1 if info.enum_members else 0
        info.enum_members.append((name, number))


def parse_enum_value(value: str) -> int:
    value = value.strip()
    if value.startswith("0x"):
        return int(value, 16)
    return int(value)


def current_scope(stack: list[str | None]) -> str:
    for item in reversed(stack):
        if item is not None:
            return item
    return ""


def join_scope(scope: str, name: str) -> str:
    return f"{scope}.{name}" if scope else name


# ---------------------------------------------------------------------------
# Part definition files (values)
# ---------------------------------------------------------------------------

TOKEN_RE = re.compile(
    r"""
    (?P<ws>\s+)
  | (?P<lcomment>//[^\n]*)
  | (?P<bcomment>/\*.*?\*/)
  | (?P<string>[@$]*"(?:[^"\\]|\\.)*")
  | (?P<char>'(?:[^'\\]|\\.)')
  | (?P<number>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?[fFdDmMuUlL]*)
  | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>=>|==|!=|<=|>=|&&|\|\||[{}\[\]();,=.<>+\-*/%!?:&|^~])
    """,
    re.S | re.X,
)


@dataclass
class Token:
    kind: str
    text: str
    line: int


@dataclass
class Raw:
    text: str
    line: int


@dataclass
class ListNode:
    items: list["Value"]
    line: int


@dataclass
class ObjNode:
    type: str | None
    fields: dict[str, "Value"]
    line: int
    field_lines: dict[str, int] = field(default_factory=dict)


Value = Raw | ListNode | ObjNode


@dataclass
class Member:
    """A top-level `Type Name => new Type { ... }` property or field in a part file."""
    name: str
    declared_type: str
    value: Value
    file: Path
    line: int


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    line = 1
    pos = 0
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if m is None:
            pos += 1
            continue
        kind = m.lastgroup or ""
        chunk = m.group()
        if kind not in ("ws", "lcomment", "bcomment"):
            tokens.append(Token(kind, chunk, line))
        line += chunk.count("\n")
        pos = m.end()
    return tokens


class DefinitionParser:
    """Recursive-descent reader for C# object initializers in CoreParts part files."""

    def __init__(self, tokens: list[Token], schema: Schema, path: Path):
        self.t = tokens
        self.schema = schema
        self.path = path

    def members(self) -> list[Member]:
        found: list[Member] = []
        i = 0
        while i < len(self.t) - 2:
            if self.is_member_start(i):
                name = self.t[i - 1].text
                declared = self.declared_type(i - 2)
                expected = self.schema.find_by_short_name(base_type(declared) or "") if declared else None
                try:
                    value, end = self.value(i + 1, expected, declared)
                except IndexError:
                    break
                found.append(Member(name, declared, value, self.path, self.t[i - 1].line))
                i = end
                continue
            i += 1
        return found

    def is_member_start(self, i: int) -> bool:
        tok = self.t[i]
        if tok.text not in ("=>", "=") or i < 2:
            return False
        if self.t[i + 1].text != "new":
            return False
        prev2 = self.t[i - 2]
        return self.t[i - 1].kind == "ident" and (prev2.kind == "ident" or prev2.text == "]")

    def declared_type(self, i: int) -> str:
        if self.t[i].text == "]":
            return self.t[i - 2].text + "[]"
        return self.t[i].text

    def value(self, i: int, expected: str | None, expected_decl: str | None) -> tuple[Value, int]:
        tok = self.t[i]
        if tok.text == "new":
            return self.new_expr(i, expected, expected_decl)
        if tok.text == "{":
            return self.list_items(i, expected, tok.line)
        return self.raw(i)

    def new_expr(self, i: int, expected: str | None, expected_decl: str | None) -> tuple[Value, int]:
        line = self.t[i].line
        j = i + 1
        type_name = None
        if self.t[j].kind == "ident":
            parts = [self.t[j].text]
            j += 1
            while self.t[j].text == "." and self.t[j + 1].kind == "ident":
                parts.append(self.t[j + 1].text)
                j += 2
            type_name = ".".join(parts)
        array = False
        if self.t[j].text == "[":
            array = True
            j = self.skip_balanced(j, "[", "]")
        if self.t[j].text == "(":
            j = self.skip_balanced(j, "(", ")")
            if self.t[j].text != "{":
                return Raw(self.join(i, j), line), j
        if self.t[j].text != "{":
            return Raw(self.join(i, j), line), j
        is_list = array or (expected_decl is not None and is_array(expected_decl) and type_name is None)
        if is_list:
            element = expected if expected else (self.schema.find_by_short_name(type_name) if type_name else None)
            return self.list_items(j, element, line)
        target = expected
        if type_name and (target is None or not target.endswith(type_name.split(".")[-1])):
            target = self.schema.find_by_short_name(type_name.split(".")[-1]) or target
        if target is None or target not in self.schema.types:
            return self.list_or_object_unknown(j, line)
        return self.object_init(j, target, line)

    def object_init(self, i: int, qname: str, line: int) -> tuple[ObjNode, int]:
        node = ObjNode(qname, {}, line)
        j = i + 1
        while self.t[j].text != "}":
            if self.t[j].text == ",":
                j += 1
                continue
            if self.t[j].text == "[":
                key_end = self.skip_balanced(j, "[", "]")
                key = self.join(j, key_end)
                j = key_end
            else:
                key = self.t[j].text
                j += 1
            if self.t[j].text != "=":
                j = self.skip_to_separator(j)
                continue
            fdef = self.schema.field_of(qname, key)
            child_expected = self.schema.resolve(qname, fdef.type) if fdef else None
            child_decl = fdef.type if fdef else None
            node.field_lines[key] = self.t[j].line
            val, j = self.value(j + 1, child_expected, child_decl)
            node.fields[key] = val
        return node, j + 1

    def list_items(self, i: int, element: str | None, line: int) -> tuple[ListNode, int]:
        items: list[Value] = []
        j = i + 1
        while self.t[j].text != "}":
            if self.t[j].text == ",":
                j += 1
                continue
            val, j = self.value(j, element, None)
            items.append(val)
        return ListNode(items, line), j + 1

    def list_or_object_unknown(self, i: int, line: int) -> tuple[Value, int]:
        end = self.skip_balanced(i, "{", "}")
        return Raw(self.join(i, end), line), end

    def raw(self, i: int) -> tuple[Raw, int]:
        line = self.t[i].line
        j = self.skip_to_separator(i)
        return Raw(self.join(i, j), line), j

    def skip_to_separator(self, i: int) -> int:
        depth = 0
        j = i
        while j < len(self.t):
            text = self.t[j].text
            if text in "([{":
                depth += 1
            elif text in ")]}":
                if depth == 0:
                    return j
                depth -= 1
            elif text in (",", ";") and depth == 0:
                return j
            j += 1
        return j

    def skip_balanced(self, i: int, open_ch: str, close_ch: str) -> int:
        depth = 0
        j = i
        while j < len(self.t):
            if self.t[j].text == open_ch:
                depth += 1
            elif self.t[j].text == close_ch:
                depth -= 1
                if depth == 0:
                    return j + 1
            j += 1
        return j

    def join(self, i: int, j: int) -> str:
        out = ""
        for tok in self.t[i:j]:
            if out and (tok.kind in ("ident", "number", "string") and out[-1].isalnum()):
                out += " "
            out += tok.text
        return out


def parse_definition_files(paths: list[Path], schema: Schema) -> list[Member]:
    members: list[Member] = []
    for path in paths:
        tokens = tokenize(path.read_text(encoding="utf-8-sig"))
        members.extend(DefinitionParser(tokens, schema, path).members())
    return members
