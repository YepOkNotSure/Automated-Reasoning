#!/usr/bin/env python3
"""
TPTP -> sequent-prover extractor (simple version).

Only accepts problems that already use the operators the prover natively
supports:

    ~  &  |  =>  !  ?  $true  $false  ( )

Problems containing <=>, <~>, ~|, ~&, <=, =, or != are skipped — no
semantic expansion is performed (so output size stays linear in input).

Translations applied are purely syntactic, no duplication:

    =>            ->
    ! [X,Y] :     ! X. ! Y.
    ? [X] :       ? X.
    $true         T
    $false        F

Other filters:
- Status must be Theorem or CounterSatisfiable (configurable).
- Exactly one role=conjecture (negated_conjecture is skipped).
- No include() directives, no cnf / tff / thf declarations, no equality.
- TPTP file must fit under --max-input-bytes (default 2 MB).
- Output formula must fit under --max-formula-chars (default 50000).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(
    r"""
       <=>
     | <~>
     | ~\|
     | ~&
     | =>
     | <=
     | !=
     | [~&|!?:,.()\[\]=]
     | \$[A-Za-z_][A-Za-z0-9_]*
     | [A-Za-z][A-Za-z0-9_]*
     | '[^']*'
     | "[^"]*"
     | [0-9]+
    """,
    re.VERBOSE,
)


def _strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"%[^\n]*", "", text)
    return text


def tokenize_tptp(text: str) -> list[str]:
    return _TOKEN_RE.findall(_strip_comments(text))


_FORBIDDEN_OPS = {"<=>", "<~>", "~|", "~&", "<=", "=", "!="}
_ALLOWED_INTERPRETED = {"$true", "$false"}


def first_unsupported(tokens: list[str]) -> str | None:
    """Return the first unsupported token, or None."""
    for t in tokens:
        if t in _FORBIDDEN_OPS:
            return t
        if t.startswith("$") and t not in _ALLOWED_INTERPRETED:
            return t
    return None


# ---------------------------------------------------------------------------
# Parser for the supported subset
# ---------------------------------------------------------------------------


class _ParseError(Exception):
    pass


class _Parser:
    """Recursive descent for: ~, &, |, =>, ! [..] :, ? [..] :, atoms, parens."""

    def __init__(self, toks: list[str]):
        self.t = toks
        self.i = 0
        self.bound: list[set[str]] = []

    def _peek(self) -> str:
        return self.t[self.i] if self.i < len(self.t) else ""

    def _adv(self, expected: str | None = None) -> str:
        if self.i >= len(self.t):
            raise _ParseError("unexpected end of input")
        x = self.t[self.i]
        if expected is not None and x != expected:
            raise _ParseError(f"expected {expected!r}, got {x!r}")
        self.i += 1
        return x

    def parse(self):
        f = self._imp()
        if self.i != len(self.t):
            raise _ParseError(f"trailing tokens: {self.t[self.i:]!r}")
        return f

    def _imp(self):
        a = self._or()
        if self._peek() == "=>":
            self._adv()
            return ("imp", a, self._or())
        return a

    def _or(self):
        a = self._and()
        while self._peek() == "|":
            self._adv()
            a = ("or", a, self._and())
        return a

    def _and(self):
        a = self._unary()
        while self._peek() == "&":
            self._adv()
            a = ("and", a, self._unary())
        return a

    def _unary(self):
        if self._peek() == "~":
            self._adv()
            return ("not", self._unary())
        return self._primary()

    def _primary(self):
        x = self._peek()
        if x in ("!", "?"):
            return self._quantifier()
        if x == "(":
            self._adv("(")
            f = self._imp()
            self._adv(")")
            return f
        return self._atom()

    def _quantifier(self):
        q = self._adv()
        kind = "forall" if q == "!" else "exists"
        self._adv("[")
        names = [self._adv()]
        while self._peek() == ",":
            self._adv(",")
            names.append(self._adv())
        self._adv("]")
        self._adv(":")
        self.bound.append(set(names))
        try:
            body = self._unary()
        finally:
            self.bound.pop()
        for n in reversed(names):
            body = (kind, n, body)
        return body

    def _atom(self):
        x = self._peek()
        if x == "$true":
            self._adv()
            return ("top",)
        if x == "$false":
            self._adv()
            return ("bot",)
        head = self._term()
        if head[0] == "const":
            return ("atom", head[1], [])
        if head[0] == "func":
            return ("atom", head[1], head[2])
        raise _ParseError(f"variable used as a top-level atom: {head}")

    def _term(self):
        n = self._adv()
        if n.startswith("'") and n.endswith("'"):
            n = n[1:-1]
        elif n.startswith('"') and n.endswith('"'):
            n = n[1:-1]
        if self._peek() == "(":
            self._adv("(")
            args = [self._term()]
            while self._peek() == ",":
                self._adv(",")
                args.append(self._term())
            self._adv(")")
            return ("func", n, args)
        if n and n[0].isupper() and any(n in s for s in self.bound):
            return ("var", n)
        return ("const", n)


# ---------------------------------------------------------------------------
# Stringifier (AST -> prover surface syntax)
# ---------------------------------------------------------------------------


_NAME_OK = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def _safe(name: str) -> str:
    if _NAME_OK.match(name):
        return name
    s = re.sub(r"[^A-Za-z0-9_]", "_", name)
    if not s or not s[0].isalpha():
        s = "n_" + s
    return s


def _term_str(t) -> str:
    k = t[0]
    if k in ("const", "var"):
        return _safe(t[1])
    if k == "func":
        return f"{_safe(t[1])}({', '.join(_term_str(a) for a in t[2])})"
    raise ValueError(t)


def to_user_syntax(f) -> str:
    k = f[0]
    if k == "top":
        return "T"
    if k == "bot":
        return "F"
    if k == "atom":
        if not f[2]:
            return _safe(f[1])
        return f"{_safe(f[1])}({', '.join(_term_str(a) for a in f[2])})"
    if k == "not":
        return f"~{to_user_syntax(f[1])}"
    if k == "and":
        return f"({to_user_syntax(f[1])} & {to_user_syntax(f[2])})"
    if k == "or":
        return f"({to_user_syntax(f[1])} | {to_user_syntax(f[2])})"
    if k == "imp":
        return f"({to_user_syntax(f[1])} -> {to_user_syntax(f[2])})"
    if k in ("forall", "exists"):
        sym = "!" if k == "forall" else "?"
        # Always parenthesise the body; the prover's parser puts quantifier
        # scope at the same level as `~`, so an unparenthesised binary op
        # would otherwise escape the quantifier's scope.
        return f"({sym} {_safe(f[1])}. ({to_user_syntax(f[2])}))"
    raise ValueError(f)


# ---------------------------------------------------------------------------
# TPTP file scanning
# ---------------------------------------------------------------------------


_STATUS_RE = re.compile(r"%\s*Status\s*:\s*(\S+)", re.IGNORECASE)


def _split_decls(text: str) -> list[str]:
    """Top-level declarations terminated by `.` at depth 0."""
    text = _strip_comments(text)
    out: list[str] = []
    depth = 0
    quote: str | None = None
    start = 0
    n = len(text)
    i = 0
    while i < n:
        c = text[i]
        if quote is not None:
            if c == "\\" and i + 1 < n:
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c in ("'", '"'):
            quote = c
        elif c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif c == "." and depth == 0:
            chunk = text[start : i + 1].strip()
            if chunk:
                out.append(chunk)
            start = i + 1
        i += 1
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


_DECL_HEAD_RE = re.compile(r"^(?P<kw>fof|cnf|tff|thf|include)\s*\(", re.IGNORECASE)


def _read_until(s: str, stops: list[str]) -> tuple[str, int | None]:
    depth = 0
    quote: str | None = None
    for i, c in enumerate(s):
        if quote is not None:
            if c == "\\" and i + 1 < len(s):
                continue
            if c == quote:
                quote = None
            continue
        if c in ("'", '"'):
            quote = c
        elif c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif depth == 0 and c in stops:
            return s[:i], i
    return s, None


def _split_decl(decl: str):
    m = _DECL_HEAD_RE.match(decl)
    if not m:
        return None
    kw = m.group("kw").lower()
    if kw == "include":
        return ("include", "", "", "")
    rest = decl[m.end() :]
    name, c1 = _read_until(rest, [","])
    if c1 is None:
        return None
    after = rest[c1 + 1 :]
    role, c2 = _read_until(after, [","])
    if c2 is None:
        return None
    body = after[c2 + 1 :].rstrip()
    if body.endswith("."):
        body = body[:-1].rstrip()
    if body.endswith(")"):
        body = body[:-1].rstrip()
    return kw, name.strip(), role.strip(), body.strip()


# ---------------------------------------------------------------------------
# Problem extraction
# ---------------------------------------------------------------------------


_DEFAULT_STATUSES = ("Theorem", "CounterSatisfiable")
_AXIOM_LIKE_ROLES = {
    "axiom",
    "hypothesis",
    "definition",
    "assumption",
    "lemma",
    "theorem",
    "corollary",
}


def _expected_for(status: str, accepted: tuple[str, ...]) -> str | None:
    s = status.lower()
    accepted_lc = tuple(a.lower() for a in accepted)
    if s not in accepted_lc:
        return None
    if s == "theorem":
        return "True"
    if s == "countersatisfiable":
        return "False"
    return "?"


def extract_problem(
    path: Path,
    accepted_statuses: tuple[str, ...],
    max_input_bytes: int,
):
    """Return ('keep', src, status, expected, formula) or
    ('skip', src, status, reason)."""
    try:
        size = path.stat().st_size
    except OSError:
        size = -1
    if max_input_bytes and size > max_input_bytes:
        return ("skip", path.name, None, f"input too large ({size} bytes)")

    text = path.read_text(encoding="utf-8", errors="replace")

    sm = _STATUS_RE.search(text)
    status = sm.group(1) if sm else None
    if status is None:
        return ("skip", path.name, None, "no Status header")
    expected = _expected_for(status, accepted_statuses)
    if expected is None:
        return ("skip", path.name, status, f"unsupported Status: {status}")

    # Fast path: any unsupported operator anywhere in the file -> skip.
    bad = first_unsupported(tokenize_tptp(text))
    if bad is not None:
        return ("skip", path.name, status, f"uses unsupported operator: {bad}")

    decls = _split_decls(text)
    axioms: list = []
    conjecture = None

    for decl in decls:
        parts = _split_decl(decl)
        if parts is None:
            continue
        kw, name, role, body = parts

        if kw == "include":
            return ("skip", path.name, status, "uses include() directive")
        if kw != "fof":
            return ("skip", path.name, status, f"non-fof declaration: {kw}")

        try:
            ast = _Parser(tokenize_tptp(body)).parse()
        except _ParseError as e:
            return ("skip", path.name, status, f"parse error in {name!r}: {e}")

        rl = role.lower()
        if rl == "conjecture":
            if conjecture is not None:
                return ("skip", path.name, status, "multiple conjectures")
            conjecture = ast
        elif rl in _AXIOM_LIKE_ROLES:
            axioms.append(ast)
        else:
            return ("skip", path.name, status, f"unsupported role: {role}")

    if conjecture is None:
        return ("skip", path.name, status, "no conjecture")

    if axioms:
        combined = axioms[0]
        for a in axioms[1:]:
            combined = ("and", combined, a)
        ast = ("imp", combined, conjecture)
    else:
        ast = conjecture

    formula = to_user_syntax(ast)
    return ("keep", path.name, status, expected, formula)


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------


def _list_files(root: Path) -> list[Path]:
    if root.is_file():
        return [root]
    return sorted(root.rglob("*.p"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("input", type=Path)
    ap.add_argument("-o", "--output", type=Path, default=Path("formulas_syn.txt"))
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--statuses", default=",".join(_DEFAULT_STATUSES))
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument(
        "--max-formula-chars",
        type=int,
        default=50_000_000,
        help="Skip output formulas exceeding this length. Default 50000000. 0 disables.",
    )
    ap.add_argument(
        "--max-input-bytes",
        type=int,
        default=2_000_000,
        help="Skip TPTP files larger than this. Default 2000000 (2 MB). 0 disables.",
    )
    ap.add_argument("--progress-every", type=int, default=200)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    accepted = tuple(s.strip() for s in args.statuses.split(",") if s.strip())

    if not args.input.exists():
        print(f"input not found: {args.input}", file=sys.stderr)
        return 2

    files = _list_files(args.input)
    total = len(files)
    if not args.quiet:
        print(f"Scanning {total} TPTP file(s) under {args.input} ...", flush=True)

    kept = 0
    skipped = 0
    by_reason: dict[str, int] = {}
    sizes: list[tuple[int, str]] = []

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fout = args.output.open("w", encoding="utf-8")
    freport = args.report.open("w", encoding="utf-8") if args.report else None
    progress_every = 0 if args.quiet else args.progress_every

    try:
        for processed, path in enumerate(files, start=1):
            try:
                res = extract_problem(path, accepted, args.max_input_bytes)
            except Exception as e:  # noqa: BLE001
                res = ("skip", path.name, None, f"crash: {e!r}")

            if res[0] == "keep":
                _, src, status, expected, formula = res
                if args.max_formula_chars and len(formula) > args.max_formula_chars:
                    skipped += 1
                    reason = f"formula too large ({len(formula)} chars)"
                    by_reason[reason] = by_reason.get(reason, 0) + 1
                    if freport:
                        freport.write(f"{src}\t{status}\t{reason}\n")
                        freport.flush()
                else:
                    fout.write(f"# {src} | Status: {status} | Expected: {expected}\n")
                    fout.write(formula + "\n")
                    fout.flush()
                    sizes.append((len(formula), src))
                    kept += 1
                    if args.limit is not None and kept >= args.limit:
                        break
            else:
                _, src, status, reason = res
                skipped += 1
                by_reason[reason] = by_reason.get(reason, 0) + 1
                if freport:
                    freport.write(f"{src}\t{status or '-'}\t{reason}\n")
                    freport.flush()

            if progress_every and processed % progress_every == 0:
                print(
                    f"  {processed}/{total}  kept={kept}  skipped={skipped}",
                    flush=True,
                )
    finally:
        fout.close()
        if freport:
            freport.close()

    print(f"Kept:    {kept}")
    print(f"Skipped: {skipped}")
    if by_reason:
        print("Skip breakdown:")
        for r, c in sorted(by_reason.items(), key=lambda kv: -kv[1]):
            print(f"  {c:5d}  {r}")
    if sizes:
        chars = sorted(s for s, _ in sizes)
        n = len(chars)
        total_b = sum(chars)
        median = chars[n // 2]
        p95 = chars[min(n - 1, int(n * 0.95))]
        biggest = sorted(sizes, reverse=True)[:5]
        print(
            f"Formula sizes: min={chars[0]} median={median} p95={p95} "
            f"max={chars[-1]} chars; total ~{total_b / 1_048_576:.2f} MB"
        )
        print("Largest 5 kept formulas:")
        for size, src in biggest:
            print(f"  {size:>10,} chars  {src}")
    print(f"Wrote {kept} formulas to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
