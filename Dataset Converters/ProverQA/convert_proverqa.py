from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


# ============================================================
# Small FOL AST for converting ProverQA formulae
# ============================================================

@dataclass(frozen=True)
class Term:
    name: str
    args: tuple["Term", ...] = ()


@dataclass(frozen=True)
class Atom:
    name: str
    args: tuple[Term, ...] = ()


@dataclass(frozen=True)
class Not:
    arg: "Formula"


@dataclass(frozen=True)
class And:
    left: "Formula"
    right: "Formula"


@dataclass(frozen=True)
class Or:
    left: "Formula"
    right: "Formula"


@dataclass(frozen=True)
class Xor:
    left: "Formula"
    right: "Formula"


@dataclass(frozen=True)
class Implies:
    left: "Formula"
    right: "Formula"


@dataclass(frozen=True)
class Quantifier:
    kind: str  # "forall" or "exists"
    var: str
    body: "Formula"


Formula = Atom | Not | And | Or | Xor | Implies | Quantifier


# ============================================================
# Tokeniser
# ============================================================

TOKEN_RE = re.compile(
    r"""
    \s*(
        -> |
        [∀∃¬~∧&∨|→⊕(),.!?] |
        [A-Za-z_][A-Za-z0-9_]* |
        \S
    )
    """,
    re.VERBOSE,
)


def tokenize(text: str) -> list[str]:
    tokens = TOKEN_RE.findall(text)
    bad = [t for t in tokens if len(t) == 1 and not re.match(r"[A-Za-z0-9_∀∃¬~∧&∨|→⊕(),.!?]", t)]
    if bad:
        raise SyntaxError(f"Unsupported character(s): {bad}")
    return [t for t in tokens if t.strip()]


# ============================================================
# Parser for ProverQA's FOL-ish syntax
# ============================================================

class Parser:
    def __init__(self, tokens: list[str]):
        self.tokens = tokens
        self.pos = 0

    def cur(self) -> str:
        if self.pos >= len(self.tokens):
            return ""
        return self.tokens[self.pos]

    def adv(self, expected: str | None = None) -> str:
        tok = self.cur()
        if tok == "":
            raise SyntaxError("Unexpected end of input")
        if expected is not None and tok != expected:
            raise SyntaxError(f"Expected {expected!r}, got {tok!r}")
        self.pos += 1
        return tok

    def parse(self) -> Formula:
        result = self.parse_imp()
        if self.cur() != "":
            raise SyntaxError(f"Unexpected token at end: {self.cur()!r}")
        return result

    # Lowest precedence: implication
    def parse_imp(self) -> Formula:
        left = self.parse_xor()
        if self.cur() in {"->", "→"}:
            self.adv()
            right = self.parse_imp()
            return Implies(left, right)
        return left

    # XOR lower than ordinary OR/AND
    def parse_xor(self) -> Formula:
        left = self.parse_or()
        while self.cur() == "⊕":
            self.adv("⊕")
            right = self.parse_or()
            left = Xor(left, right)
        return left

    def parse_or(self) -> Formula:
        left = self.parse_and()
        while self.cur() in {"∨", "|"}:
            self.adv()
            right = self.parse_and()
            left = Or(left, right)
        return left

    def parse_and(self) -> Formula:
        left = self.parse_unary()
        while self.cur() in {"∧", "&"}:
            self.adv()
            right = self.parse_unary()
            left = And(left, right)
        return left

    def parse_unary(self) -> Formula:
        tok = self.cur()

        if tok in {"¬", "~"}:
            self.adv()
            return Not(self.parse_unary())

        if tok in {"∀", "!"}:
            self.adv()
            var = self.adv()
            if self.cur() == ".":
                self.adv(".")
            body = self.parse_unary_or_parenthesised_body()
            return Quantifier("forall", var, body)

        if tok in {"∃", "?"}:
            self.adv()
            var = self.adv()
            if self.cur() == ".":
                self.adv(".")
            body = self.parse_unary_or_parenthesised_body()
            return Quantifier("exists", var, body)

        if tok == "(":
            self.adv("(")
            inside = self.parse_imp()
            self.adv(")")
            return inside

        return self.parse_atom()

    def parse_unary_or_parenthesised_body(self) -> Formula:
        # ProverQA usually writes quantifier bodies in parentheses:
        # ∀x (P(x) → Q(x)).
        # This preserves that structure cleanly.
        if self.cur() == "(":
            return self.parse_unary()
        return self.parse_unary()

    def parse_atom(self) -> Formula:
        name = self.adv()

        if name in {"T", "True", "⊤"}:
            return Atom("T", ())
        if name in {"F", "False", "⊥"}:
            return Atom("F", ())

        args: list[Term] = []
        if self.cur() == "(":
            self.adv("(")
            if self.cur() != ")":
                while True:
                    args.append(self.parse_term())
                    if self.cur() == ")":
                        break
                    self.adv(",")
            self.adv(")")

        return Atom(clean_identifier(name), tuple(args))

    def parse_term(self) -> Term:
        name = self.adv()
        args: list[Term] = []

        if self.cur() == "(":
            self.adv("(")
            if self.cur() != ")":
                while True:
                    args.append(self.parse_term())
                    if self.cur() == ")":
                        break
                    self.adv(",")
            self.adv(")")

        return Term(clean_identifier(name), tuple(args))


# ============================================================
# Pretty printer into your solver syntax
# ============================================================

def clean_identifier(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", name)
    cleaned = re.sub(r"_+", "_", cleaned)
    cleaned = cleaned.strip("_")

    if not cleaned:
        cleaned = "anon"

    if not cleaned[0].isalpha():
        cleaned = "id_" + cleaned

    return cleaned

def term_to_user(t: Term) -> str:
    name = clean_identifier(t.name)
    if not t.args:
        return name
    return f"{name}({', '.join(term_to_user(a) for a in t.args)})"


def formula_to_user(f: Formula) -> str:
    if isinstance(f, Atom):
        if f.name == "T":
            return "T"
        if f.name == "F":
            return "F"
        if not f.args:
            return clean_identifier(f.name)
        return f"{clean_identifier(f.name)}({', '.join(term_to_user(a) for a in f.args)})"

    if isinstance(f, Not):
        return f"~({formula_to_user(f.arg)})"

    if isinstance(f, And):
        return f"({formula_to_user(f.left)} & {formula_to_user(f.right)})"

    if isinstance(f, Or):
        return f"({formula_to_user(f.left)} | {formula_to_user(f.right)})"

    if isinstance(f, Xor):
        # A XOR B === (A OR B) AND NOT(A AND B)
        a = formula_to_user(f.left)
        b = formula_to_user(f.right)
        return f"(({a} | {b}) & ~({a} & {b}))"

    if isinstance(f, Implies):
        return f"({formula_to_user(f.left)} -> {formula_to_user(f.right)})"

    if isinstance(f, Quantifier):
        q = "!" if f.kind == "forall" else "?"
        var = clean_identifier(f.var)
        return f"{q} {var}. ({formula_to_user(f.body)})"

    raise TypeError(f"Unknown formula type: {type(f)}")


def parse_formula(text: str) -> Formula:
    return Parser(tokenize(text)).parse()


def and_all(formulae: list[Formula]) -> Formula:
    if not formulae:
        return Atom("T", ())
    result = formulae[0]
    for f in formulae[1:]:
        result = And(result, f)
    return result


# ============================================================
# ProverQA conversion
# ============================================================

def load_records(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # Fallback for JSONL.
        records = []
        for line in text.splitlines():
            line = line.strip()
            if line:
                records.append(json.loads(line))
        return records

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        # Robust fallback if the file is wrapped for some reason.
        for key in ("data", "records", "examples"):
            if key in data and isinstance(data[key], list):
                return data[key]
        if all(isinstance(v, dict) for v in data.values()):
            return list(data.values())

    raise ValueError(f"Could not understand JSON structure in {path}")


def convert_record(record: dict[str, Any]) -> tuple[str | None, str | None]:
    """
    Returns (converted_formula, skip_reason).

    For answer A/True:
        prove premises -> conclusion

    For answer B/False:
        prove premises -> ~conclusion

    For answer C/Uncertain:
        skip by default, because your solver cannot cleanly classify uncertainty.
    """
    answer = str(record.get("answer", "")).strip().upper()

    if answer == "C":
        return None, "uncertain"

    if answer not in {"A", "B"}:
        return None, f"unknown answer label: {answer!r}"

    nl2fol = record.get("nl2fol")
    conclusion_fol = record.get("conclusion_fol")

    if not isinstance(nl2fol, dict):
        return None, "missing or invalid nl2fol"

    if not isinstance(conclusion_fol, str):
        return None, "missing or invalid conclusion_fol"

    premise_strings = list(nl2fol.values())

    try:
        premises = [parse_formula(s) for s in premise_strings]
        conclusion = parse_formula(conclusion_fol)
    except Exception as e:
        return None, f"parse error: {e}"

    left = and_all(premises)

    if answer == "A":
        target = conclusion
    else:
        target = Not(conclusion)

    theorem = Implies(left, target)
    return formula_to_user(theorem), None


def convert_file(input_path: Path, output_path: Path, metadata_path: Path, skipped_path: Path) -> None:
    records = load_records(input_path)

    converted: list[tuple[int, str, str, str]] = []
    skipped: list[tuple[int, str, str]] = []

    for idx, record in enumerate(records):
        formula, reason = convert_record(record)
        rec_id = str(record.get("id", idx))
        answer = str(record.get("answer", ""))

        if reason is not None:
            skipped.append((idx, rec_id, reason))
            continue

        assert formula is not None
        converted.append((idx, rec_id, answer, formula))

    output_path.write_text(
        "\n".join(formula for _, _, _, formula in converted) + ("\n" if converted else ""),
        encoding="utf-8",
    )

    with metadata_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["line_number", "record_index", "record_id", "answer", "expected_solver_result"])
        for line_no, (idx, rec_id, answer, _formula) in enumerate(converted, start=1):
            writer.writerow([line_no, idx, rec_id, answer, "PROVED"])

    with skipped_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["record_index", "record_id", "reason"])
        writer.writerows(skipped)

    print(f"{input_path.name}:")
    print(f"  converted: {len(converted)}")
    print(f"  skipped:   {len(skipped)}")
    print(f"  output:    {output_path}")
    print(f"  metadata:  {metadata_path}")
    print(f"  skipped:   {skipped_path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("."),
        help="Folder containing easy.json, medium.json, hard.json",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("converted_proverqa"),
        help="Folder to write converted formula files",
    )
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)

    for name in ["easy", "medium", "hard"]:
        input_path = args.input_dir / f"{name}.json"
        if not input_path.exists():
            print(f"Missing {input_path}; skipping.")
            continue

        convert_file(
            input_path=input_path,
            output_path=args.output_dir / f"proverqa_{name}.txt",
            metadata_path=args.output_dir / f"proverqa_{name}_metadata.csv",
            skipped_path=args.output_dir / f"proverqa_{name}_skipped.csv",
        )


if __name__ == "__main__":
    main()