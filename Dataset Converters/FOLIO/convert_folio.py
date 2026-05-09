from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


# ============================================================
# AST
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
        [A-Za-z_][A-Za-z0-9_-]* |
        \S
    )
    """,
    re.VERBOSE,
)


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text) if t.strip()]


# ============================================================
# Parser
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
        out = self.parse_imp()
        if self.cur() != "":
            raise SyntaxError(f"Unexpected token at end: {self.cur()!r}")
        return out

    def parse_imp(self) -> Formula:
        left = self.parse_xor()
        if self.cur() in {"->", "→"}:
            self.adv()
            right = self.parse_imp()
            return Implies(left, right)
        return left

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
            body = self.parse_unary()
            return Quantifier("forall", var, body)

        if tok in {"∃", "?"}:
            self.adv()
            var = self.adv()
            if self.cur() == ".":
                self.adv(".")
            body = self.parse_unary()
            return Quantifier("exists", var, body)

        if tok == "(":
            self.adv("(")
            inside = self.parse_imp()
            self.adv(")")
            return inside

        return self.parse_atom()

    def parse_atom(self) -> Formula:
        name = self.adv()

        if self.cur() == "(":
            self.adv("(")
            args: list[Term] = []

            if self.cur() != ")":
                while True:
                    args.append(self.parse_term())
                    if self.cur() == ")":
                        break
                    self.adv(",")

            self.adv(")")
            return Atom(clean_identifier(name), tuple(args))

        return Atom(clean_identifier(name), ())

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
# Conversion to your solver syntax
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
        a = formula_to_user(f.left)
        b = formula_to_user(f.right)
        return f"(({a} | {b}) & ~({a} & {b}))"

    if isinstance(f, Implies):
        return f"({formula_to_user(f.left)} -> {formula_to_user(f.right)})"

    if isinstance(f, Quantifier):
        q = "!" if f.kind == "forall" else "?"
        return f"{q} {clean_identifier(f.var)}. ({formula_to_user(f.body)})"

    raise TypeError(f"Unknown formula type: {type(f)}")


def parse_formula(text: str) -> Formula:
    if "=" in text:
        raise SyntaxError("equality unsupported")
    return Parser(tokenize(text)).parse()


def and_all(formulas: list[Formula]) -> Formula:
    if not formulas:
        return Atom("T", ())
    out = formulas[0]
    for f in formulas[1:]:
        out = And(out, f)
    return out


# ============================================================
# FOLIO conversion
# ============================================================

def load_records(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8").strip()

    try:
        data = json.loads(text)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for key in ("data", "records", "examples"):
                if key in data and isinstance(data[key], list):
                    return data[key]
            return [data]
    except json.JSONDecodeError:
        pass

    records = []
    for line in text.splitlines():
        line = line.strip()
        if line:
            records.append(json.loads(line))
    return records


def split_premises(premises_fol: str) -> list[str]:
    return [line.strip() for line in premises_fol.splitlines() if line.strip()]


def convert_record(record: dict[str, Any]) -> tuple[str | None, str | None]:
    label = str(record.get("label", "")).strip()

    if label == "Uncertain":
        return None, "uncertain"

    if label not in {"True", "False"}:
        return None, f"unknown label: {label!r}"

    premises_fol = record.get("premises-FOL")
    conclusion_fol = record.get("conclusion-FOL")

    if not isinstance(premises_fol, str):
        return None, "missing premises-FOL"

    if not isinstance(conclusion_fol, str):
        return None, "missing conclusion-FOL"

    try:
        premise_formulas = [parse_formula(p) for p in split_premises(premises_fol)]
        conclusion = parse_formula(conclusion_fol)
    except Exception as e:
        return None, f"parse error: {e}"

    premises = and_all(premise_formulas)

    if label == "True":
        target = conclusion
    else:
        target = Not(conclusion)

    theorem = Implies(premises, target)
    return formula_to_user(theorem), None


def convert_file(input_path: Path, output_path: Path, metadata_path: Path, skipped_path: Path) -> None:
    records = load_records(input_path)

    converted: list[tuple[int, str, str, str]] = []
    skipped: list[tuple[int, str, str]] = []

    for idx, record in enumerate(records):
        example_id = str(record.get("example_id", idx))
        label = str(record.get("label", ""))

        formula, reason = convert_record(record)

        if reason is not None:
            skipped.append((idx, example_id, reason))
            continue

        assert formula is not None
        converted.append((idx, example_id, label, formula))

    output_path.write_text(
        "\n".join(formula for _, _, _, formula in converted) + ("\n" if converted else ""),
        encoding="utf-8",
    )

    with metadata_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["line_number", "record_index", "example_id", "label", "expected_solver_result"])
        for line_no, (idx, example_id, label, _formula) in enumerate(converted, start=1):
            writer.writerow([line_no, idx, example_id, label, "PROVED"])

    with skipped_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["record_index", "example_id", "reason"])
        writer.writerows(skipped)

    print(f"Input:     {input_path}")
    print(f"Converted: {len(converted)}")
    print(f"Skipped:   {len(skipped)}")
    print(f"Output:    {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path, help="FOLIO JSON or JSONL file")
    parser.add_argument("--output-dir", type=Path, default=Path("converted_folio"))
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)

    stem = args.input.stem

    convert_file(
        input_path=args.input,
        output_path=args.output_dir / f"{stem}_converted.txt",
        metadata_path=args.output_dir / f"{stem}_metadata.csv",
        skipped_path=args.output_dir / f"{stem}_skipped.csv",
    )


if __name__ == "__main__":
    main()