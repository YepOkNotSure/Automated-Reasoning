import datetime
import time
from dataclasses import dataclass
import random
import sys

# ~A = not A
# A | B = A or B
# A & B = A and B
# A -> B = A implies B
# ! x. A = for all x, A
# ? x. A = there exists an x such that A
# T = True
# F = False


# --------------------------------------------------
# Terms
# --------------------------------------------------
# All use frozen for immutability and hashability


# Constant terms: a, b, c, ..., any specific item in the domain (1, "hello", etc.)
@dataclass(frozen=True)
class Const:
    name: str


# Variable terms: x, y, z, ..., placeholder for any item in domain
@dataclass(frozen=True)
class Var:
    name: str


# Function terms: f(t1, t2, ...), where f is a function symbol and t1, t2, ... are terms
@dataclass(frozen=True)
class Func:
    name: str
    args: tuple["Term", ...]


# Term type definition
Term = Const | Var | Func


# --------------------------------------------------
# Formulas
# --------------------------------------------------


# Atomic formulae: Top, True
@dataclass(frozen=True)
class Top:
    pass


# Atomic formulae: Bottom, False
@dataclass(frozen=True)
class Bottom:
    pass


# Atomic formulae: R(t1, t2, ...),
# where R is a relation symbol and t1, t2, ... are terms
# Or P, Q, etc. for atomic formulae with no arguments
@dataclass(frozen=True)
class Atomic:
    name: str
    args: tuple["Term", ...]


# Negation: ~A, where A is a formula
@dataclass(frozen=True)
class Not:
    arg: "Formula"


# Conjunction: A & B, where A and B are formulas
@dataclass(frozen=True)
class And:
    left: "Formula"
    right: "Formula"


# Disjunction: A | B, where A and B are formulas
@dataclass(frozen=True)
class Or:
    left: "Formula"
    right: "Formula"


# Implication: A -> B, where A and B are formulas
@dataclass(frozen=True)
class Implies:
    left: "Formula"
    right: "Formula"


# Universal quantification: ! x. A, where x is a variable and A is a formula
@dataclass(frozen=True)
class ForAll:
    var: Var
    body: "Formula"


# Existential quantification: ? x. A, where x is a variable and A is a formula
@dataclass(frozen=True)
class Exists:
    var: Var
    body: "Formula"


# Formula type definition
Formula = Top | Bottom | Atomic | Not | And | Or | Implies | ForAll | Exists


# --------------------------------------------------
# Classes
# --------------------------------------------------


class Parser:
    def __init__(self, tokens: list[str]):
        """Initializes the parser with a list of tokens."""
        self.tokens = tokens
        self.pos = 0
        self.bound_vars = []  # Variable names currently bound by quantifiers

    def cur(self) -> str:
        """Returns the current token,
        or an empty string if at the end of the token list."""

        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return ""

    def adv(self, expected: str | None = None) -> str:
        """Advances to the next token and returns the current token.
        If expected is provided, checks that the current token matches it."""
        token = self.cur()

        if token == "":
            raise SyntaxError("Unexpected end of input")

        if expected is not None and token != expected:
            raise SyntaxError(f"Expected '{expected}', got '{token}'")

        self.pos += 1

        return token

    def parse(self) -> Formula:
        """Parses the token list into a Formula. Entry point for the parser."""
        formula = self.p_imp()

        if self.cur() != "":
            raise SyntaxError(f"Unexpected token: {self.cur()}")

        return formula

    # Operator precedence (from lowest to highest):
    # 1. Implication (->)
    # 2. Or (|)
    # 3. And (&)
    # 4. Not (~)
    # 5. Quantifiers (! x. A, ? x. A)

    def p_imp(self) -> Formula:
        """Parses implications"""

        # Parse the left-hand side of the implication,
        # looking for next precedence level (or)
        left = self.p_or()

        # finished left, parse the right-hand side
        if self.cur() == "->":
            self.adv("->")
            right = self.p_imp()
            return Implies(left, right)

        return left

    def p_or(self) -> Formula:
        """Parses disjunctions"""

        # Parse the left-hand side of the or,
        # looking for next precedence level (and)
        left = self.p_and()

        # finished left, parse the right-hand side
        if self.cur() == "|":
            self.adv("|")
            right = self.p_or()
            left = Or(left, right)

        return left

    def p_and(self) -> Formula:
        """Parses conjunctions"""

        # Parse the left-hand side of the and,
        # looking for next precedence level (not)
        left = self.p_not()

        # finished left, parse the right-hand side
        if self.cur() == "&":
            self.adv("&")
            right = self.p_and()
            left = And(left, right)

        return left

    def p_not(self) -> Formula:
        """Parses nots and quantifiers"""

        # Look for nots
        if self.cur() == "~":
            self.adv("~")
            # Allow chaining of nots, e.g. ~~A
            return Not(self.p_not())

        # parse the next precedence level (quantifiers)
        return self.p_basic()

    def p_basic(self) -> Formula:
        """Parses quantifiers and parentheses"""

        # Check for quantifiers
        if self.cur() == "!":
            self.adv("!")
            var_name = self.adv()
            self.bound_vars.append(var_name)
            self.adv(".")
            body = self.p_not()
            self.bound_vars.pop()
            return ForAll(Var(var_name), body)

        if self.cur() == "?":
            self.adv("?")
            var_name = self.adv()
            self.bound_vars.append(var_name)
            self.adv(".")
            body = self.p_not()
            self.bound_vars.pop()
            return Exists(Var(var_name), body)

        # Check for parentheses
        if self.cur() == "(":
            self.adv("(")
            formula = self.p_imp()
            self.adv(")")
            return formula

        # otherwise, it must be an atomic formula
        return self.p_atomic()

    def p_atomic(self) -> Formula:
        """Parses atomic formulas"""

        name = self.adv()

        # Check for Top and Bottom
        if name == "T":
            return Top()
        if name == "F":
            return Bottom()

        # Check if it's a relation with arguments, e.g. R(x, y)
        if self.cur() == "(":
            self.adv("(")
            args = []

            if self.cur() != ")":
                while True:
                    args.append(self.p_term())
                    if self.cur() == ")":
                        break
                    self.adv(",")
            self.adv(")")
            return Atomic(name, tuple(args))

        # Otherwise, it's an atomic formula with no arguments, e.g. P
        return Atomic(name, ())

    def p_term(self) -> Term:
        """Parses terms"""

        name = self.adv()

        # Check for function arguments, e.g. f(x, y)
        if self.cur() == "(":
            self.adv("(")
            args = []

            if self.cur() != ")":
                while True:
                    args.append(self.p_term())
                    if self.cur() == ")":
                        break
                    self.adv(",")
            self.adv(")")
            return Func(name, tuple(args))

        # Otherwise, it's a constant or variable
        # If the name is currently bound by a quantifier,
        # it's a variable,ie. ! x. P(x) or ? x. P(x)
        if name in self.bound_vars:
            return Var(name)

        return Const(name)


class Solver:

    def __init__(
        self,
        max_time: float = 60,
        max_depth: int = 1000,
        max_branches: int = 10000,
        rng: random.Random | None = None,
        trace: bool = False,
    ):
        """Initializes the solver with any necessary state."""

        # Counter for generating fresh constants c_1, c_2, etc
        self.const_counter = 0

        # Initialize the random seed if provided
        self.rng = rng if rng is not None else random.Random()

        # Used for printing sequent steps when trace is True
        self.trace = trace

        # Metrics to track for each formula
        self.rule_steps = 0  # Number of rule applications
        self.proof_calls = 0  # Number of prove function calls (branches entered)
        self.depth_reached = 0  # Max Recursive depth reached
        self.branches_created = 0  # Number of branches created

        # Variables for interrupting the solver
        self.max_time = max_time
        self.max_branches = max_branches
        self.max_depth = max_depth
        self.start_time = None
        self.interrupt = False
        self.status = ""

    def new_max_time(self, new_time: float):
        """Updates the maximum time allowed for solving a formula."""
        self.max_time = new_time

    def reset(self):
        """Resets the solver state for a new formula."""

        self.rule_steps = 0
        self.depth_reached = 0
        self.branches_created = 0
        self.const_counter = 0
        self.proof_calls = 0
        self.start_time = None
        self.interrupt = False
        self.status = ""

    def solve(self, formula: Formula) -> bool:
        """Checks whether the formula is valid/provable using sequent proof search."""

        # Reset the solver state and start the timer for this formula
        self.reset()
        self.start_time = time.perf_counter()

        # Start the proof search with the initial sequent |- formula
        return self.prove([], [formula])

    def check_limits(self, depth: int) -> bool:
        """Checks if the solver has exceeded any of the maximum limits."""

        if self.start_time is None:
            return False

        if time.perf_counter() - self.start_time > self.max_time:
            self.interrupt = True
            self.status = "TIMEOUT"
            return True

        if self.proof_calls >= self.max_branches:
            self.interrupt = True
            self.status = "BRANCH_LIMIT"
            return True

        if depth >= self.max_depth:
            self.interrupt = True
            self.status = "DEPTH_LIMIT"
            return True

        return False

    def prove(
        self,
        left: list[Formula],
        right: list[Formula],
        tried_terms: dict[Formula, set[Term]] | None = None,
        depth: int = 0,
    ) -> bool:
        """Proves the sequent left |- right by applying the appropriate rules based on the main connectives of the formulas in left and right."""

        # Check for interrupt before doing any work
        if self.check_limits(depth):
            return False

        if tried_terms is None:
            tried_terms = {}

        self.proof_calls += 1

        if depth > self.depth_reached:
            self.depth_reached = depth

        # ID, TR, FL (Close Branch)
        # &L, |R, ->R, ~L, ~R, !R, ?L (Fresh terms) (Continue Branch)
        # &R, |L, ->L (New Branches)
        # !l, ?R (Use existing term) (Continue Branch)
        # !l, ?R (Use new term) (Continue Branch)

        # ID, TR, FL (Close Branch)
        while not self.interrupt and not self.close(left, right):

            # Check for timeout before doing any work in the loop
            if self.check_limits(depth):
                return False

            # &L (Continue Branch)
            changed, new_left = self.expanded_and_or(left, And)
            if changed:
                left = new_left
                self.trace_sequent("&L", left, right, depth)
                continue

            # |R (Continue Branch)
            changed, new_right = self.expanded_and_or(right, Or)
            if changed:
                right = new_right
                self.trace_sequent("|R", left, right, depth)
                continue

            # ->R (Continue Branch)
            changed, new_left, new_right = self.imp_r(left, right)
            if changed:
                left = new_left
                right = new_right
                self.trace_sequent("->R", left, right, depth)
                continue

            # ~L (Continue Branch)
            changed, new_left, new_right = self.expanded_negation(left, right, "L")
            if changed:
                left = new_left
                right = new_right
                self.trace_sequent("~L", left, right, depth)
                continue

            # ~R (Continue Branch)
            changed, new_left, new_right = self.expanded_negation(left, right, "R")
            if changed:
                left = new_left
                right = new_right
                self.trace_sequent("~R", left, right, depth)
                continue

            # !R (Continue Branch) (Fresh terms)
            changed, new_right = self.fresh_quantifier(right, ForAll)
            if changed:
                right = new_right
                self.trace_sequent("!R", left, right, depth)
                continue

            # ?L (Continue Branch) (Fresh terms)
            changed, new_left = self.fresh_quantifier(left, Exists)
            if changed:
                left = new_left
                self.trace_sequent("?L", left, right, depth)
                continue

            # &R (New Branches)
            changed, b1_r, b2_r = self.and_r(right)
            if changed:
                self.branches_created += 2
                self.trace_sequent("&R", left, b1_r, depth + 1)
                self.trace_sequent("&R", left, b2_r, depth + 1)
                # Recursively prove both branches
                return self.prove(
                    left, b1_r, self.copy_terms(tried_terms), depth + 1
                ) and self.prove(left, b2_r, self.copy_terms(tried_terms), depth + 1)

            # |L (New Branches)
            changed, b1_l, b2_l = self.or_l(left)
            if changed:
                self.branches_created += 2
                self.trace_sequent("|L", b1_l, right, depth + 1)
                self.trace_sequent("|L", b2_l, right, depth + 1)
                # Recursively prove both branches
                return self.prove(
                    b1_l, right, self.copy_terms(tried_terms), depth + 1
                ) and self.prove(b2_l, right, self.copy_terms(tried_terms), depth + 1)

            # ->L (New Branches)
            changed, b1_l, b1_r, b2_l, b2_r = self.imp_l(left, right)
            if changed:
                self.branches_created += 2
                self.trace_sequent("->L", b1_l, b1_r, depth + 1)
                self.trace_sequent("->L", b2_l, b2_r, depth + 1)
                # Recursively prove both branches
                return self.prove(
                    b1_l, b1_r, self.copy_terms(tried_terms), depth + 1
                ) and self.prove(b2_l, b2_r, self.copy_terms(tried_terms), depth + 1)

            # !l/?R (Continue Branch) (unused existing term)
            changed, left, right = self.try_existing(left, right, tried_terms, depth)
            if changed:
                continue

            # !l/?R (Continue Branch) (fresh term)
            changed, left, right = self.try_fresh(left, right, tried_terms, depth)
            if changed:
                continue

            # No applicable rules, and not closed, so this branch fails
            self.trace_sequent("OPEN", left, right, depth)
            return False

        closed = not self.interrupt and self.close(left, right)

        if closed:
            self.trace_sequent("CLOSED", left, right, depth)

        return closed

    def close(self, left: list[Formula], right: list[Formula]) -> bool:
        """Handles ID, TR, and FL rules.

        Checks if the current branch can be closed:

        if sequent is of the form A |- A (ID)

        if sequent is of the form |- T (TR)

        if sequent is of the form F |- (FL)"""

        # ID: A, B |- A, D
        for fl in left:
            for f2 in right:
                if fl == f2:
                    return True

        # TR: |- T
        for f in right:
            if isinstance(f, Top):
                return True

        # FL: F |-
        for f in left:
            if isinstance(f, Bottom):
                return True

        # No closing condition met, continue proof search
        return False

    def expanded_and_or(
        self, formulas: list[Formula], rule_type: type[And] | type[Or]
    ) -> tuple[bool, list[Formula]]:
        """Handles &L and |R rules.

        Checks if the formula is of the form
        A & B or A | B, and if so, expands it into A, B or A, B respectively."""

        # &L
        # A, B, C |- D
        # (A & B), C | -D

        # |R
        # C |- A, B, D
        # C |- (A|B), D

        for i, f in enumerate(formulas):
            if isinstance(f, rule_type):
                new_formulas = formulas[:i] + [f.left, f.right] + formulas[i + 1 :]

                self.rule_steps += 1
                return True, new_formulas

        return False, formulas

    def imp_r(
        self, left: list[Formula], right: list[Formula]
    ) -> tuple[bool, list[Formula], list[Formula]]:
        """Handles ->R rule.

        Checks if the formula is of the form A -> B,
        and if so, expands it into A |- B."""

        # ->R
        # C, A |- B, D
        # C |- (A -> B), D
        for i, f in enumerate(right):
            if isinstance(f, Implies):
                new_left = left + [f.left]
                new_right = right[:i] + [f.right] + right[i + 1 :]

                self.rule_steps += 1
                return True, new_left, new_right

        return False, left, right

    def expanded_negation(
        self, left: list[Formula], right: list[Formula], neg_side: str
    ) -> tuple[bool, list[Formula], list[Formula]]:
        """Handles ~L and ~R rules:

        checks if the formula is of the form ~A,
        and if so, expands it into A |- or |- A respectively."""

        # ~L
        # C |- A, D
        # ~A, C |- D
        if neg_side == "L":
            for i, f in enumerate(left):
                if isinstance(f, Not):
                    new_left = left[:i] + left[i + 1 :]
                    new_right = right + [f.arg]

                    self.rule_steps += 1
                    return True, new_left, new_right
        # ~R
        # A, C |- D
        # C |- ~A, D
        elif neg_side == "R":
            for i, f in enumerate(right):
                if isinstance(f, Not):
                    new_left = left + [f.arg]
                    new_right = right[:i] + right[i + 1 :]

                    self.rule_steps += 1
                    return True, new_left, new_right

        return False, left, right

    def fresh_quantifier(
        self, formulas: list[Formula], rule_type: ForAll | Exists
    ) -> tuple[bool, list[Formula]]:
        """Handles: !R and ?L rules.

        Checks if the formula is of the form !x. A(x) or ?x. A(x),
        and if so, expands it into A(a), where a is a fresh term."""

        # !R (Continue Branch) (Fresh terms)
        # C |- D, A[a/t]
        # C |- D, (!x. A)

        # ?L (Continue Branch) (Fresh terms)
        # A[a/t], C |- D
        # (?x. A), C |- D

        # Get new fresh term to substitute bound variable
        for i, f in enumerate(formulas):
            if isinstance(f, rule_type):
                fresh_term = self.fresh()
                # Replace bound variables in the body
                # of the quantifier with the fresh term
                new_body = self.substitute_formula(f.body, f.var, fresh_term)
                # Replace the quantifier formula with the new body formula
                new_formulas = formulas[:i] + [new_body] + formulas[i + 1 :]

                self.rule_steps += 1
                return True, new_formulas

        return False, formulas

    def and_r(self, right: list[Formula]) -> tuple[bool, list[Formula], list[Formula]]:
        """Handles the &R rule.

        Checks if the formula is of the form |- A & B,  and if so,
        creates two branches, one with |- A  and one with  |- B."""

        # &R (New Branches)
        # Branch 1: C |- A, D
        # Branch 2: C |- B, D
        # C |- (A & B), D
        for i, f in enumerate(right):
            if isinstance(f, And):
                branch1 = right[:i] + [f.left] + right[i + 1 :]
                branch2 = right[:i] + [f.right] + right[i + 1 :]

                self.rule_steps += 1
                return True, branch1, branch2

        return False, right, right

    def or_l(self, left: list[Formula]) -> tuple[bool, list[Formula], list[Formula]]:
        """Handles the |L rule.

        Checks if the formula is of the form A | B |- C, and if so,
        creates two branches, one with A |- C and one with B |- C."""

        # |L (New Branches)
        # Branch 1: A, C |- D
        # Branch 2: B, C |- D
        # (A | B), C |- D
        for i, f in enumerate(left):
            if isinstance(f, Or):
                branch1 = left[:i] + [f.left] + left[i + 1 :]
                branch2 = left[:i] + [f.right] + left[i + 1 :]

                self.rule_steps += 1
                return True, branch1, branch2
        return False, left, left

    def imp_l(
        self,
        left: list[Formula],
        right: list[Formula],
    ) -> tuple[bool, list[Formula], list[Formula], list[Formula], list[Formula]]:
        """Handles the ->L rule.

        Checks if the formula is of the form A -> B |- C, and if so,
        creates two branches, one with C |- A and one with B |- C."""

        # ->L (New Branches)
        # Branch 1: C |- A, D
        # Branch 2: B, C |- D
        # (A -> B), C |- D
        for i, f in enumerate(left):
            if isinstance(f, Implies):
                # Branch 1: C |- A, D
                branch1_left = left[:i] + left[i + 1 :]
                branch1_right = right + [f.left]

                # Branch 2: B, C |- D
                branch2_left = left[:i] + [f.right] + left[i + 1 :]
                branch2_right = right

                self.rule_steps += 1
                return True, branch1_left, branch1_right, branch2_left, branch2_right

        return False, left, right, left, right

    def try_existing(
        self,
        left: list[Formula],
        right: list[Formula],
        tried_terms: dict[Formula, set[Term]],
        depth,
    ) -> tuple[bool, list[Formula], list[Formula]]:
        """Handles the !L & ?R rules using existing terms.

        Checks if the formula is of the form !x. A(x) |-, or
        |- ?x. A(x) and if so. If so, adds A[t/x] to the same side,
        where t is an untried existing ground term
        in the sequent if possible.

        Does not remove the original formula from the left side,
        since it can be used as a means of backtracking to try
        different terms if the first term does not lead to a solution."""

        # Get all formulas and ground terms in the sequent, then shuffle them
        formulas = left + right
        self.rng.shuffle(formulas)
        sequent_terms = list(self.terms_in_sequent(left, right))
        self.rng.shuffle(sequent_terms)

        for f in formulas:
            # !l
            # A[t/x], (!x. A), C |- D
            # (!x. A), C |- D
            if f in left and isinstance(f, ForAll):
                used_terms = tried_terms.setdefault(f, set())

                for t in sequent_terms:

                    if t in used_terms:
                        continue

                    new_formula = self.substitute_formula(f.body, f.var, t)
                    used_terms.add(t)

                    if new_formula in left:
                        continue

                    new_left = list(left) + [new_formula]
                    self.rule_steps += 1
                    return True, new_left, right
            # ?R
            # C |- D, (?x. A), A[t/x]
            # C |- D, (?x. A)
            if f in right and isinstance(f, Exists):
                used_terms = tried_terms.setdefault(f, set())

                for t in sequent_terms:

                    if t in used_terms:
                        continue

                    new_formula = self.substitute_formula(f.body, f.var, t)
                    used_terms.add(t)

                    if new_formula in right:
                        continue

                    new_right = list(right) + [new_formula]
                    self.rule_steps += 1
                    return True, left, new_right

        return False, left, right

    def try_fresh(
        self,
        left: list[Formula],
        right: list[Formula],
        tried_terms: dict[Formula, set[Term]],
        depth: int,
    ) -> tuple[bool, list[Formula], list[Formula]]:
        """Handles the !L & ?R rules using fresh terms.

        Checks if the formula is of the form !x. A(x) |-, or
        |- ?x. A(x) and if so. If so, adds A[t/x] to the same side,
        where t is a fresh constant term.

        Does not remove the original formula,
        since it can be used as a means of backtracking to try
        different terms if the first term does not lead to a solution."""

        formulas = left + right
        self.rng.shuffle(formulas)

        for f in formulas:
            # !l
            # A[t/x], (!x. A), C |- D
            # (!x. A), C |- D
            if f in left and isinstance(f, ForAll):
                # Get fresh term to substitute bound variable
                fresh_term = self.fresh()

                # Create new formula with the term
                new_formula = self.substitute_formula(f.body, f.var, fresh_term)

                # Append if not already in left
                new_left = list(left)
                if new_formula in new_left:
                    continue

                # Add to new left and update tried terms
                new_left.append(new_formula)
                tried_terms.setdefault(f, set()).add(fresh_term)

                self.rule_steps += 1
                return True, new_left, right
            # ?R
            # C |- D, (?x. A), A[t/x]
            # C |- D, (?x. A)
            if f in right and isinstance(f, Exists):
                # Get fresh term to substitute bound variable
                fresh_term = self.fresh()

                # Create new formula with the term
                new_formula = self.substitute_formula(f.body, f.var, fresh_term)

                # Append if not already in right
                new_right = list(right)
                if new_formula in new_right:
                    continue

                # Add to new right and update tried terms for this formula
                new_right.append(new_formula)
                tried_terms.setdefault(f, set()).add(fresh_term)

                self.rule_steps += 1
                return True, left, new_right

        return False, left, right

    def fresh(self) -> Const:
        """Generates a fresh constant term."""
        self.const_counter += 1
        return Const(f"__fresh_{self.const_counter}")

    def substitute_term(self, term: Term, var: Var, sub: Term) -> Term:
        """Within a term, replace every var term inside the term with the sub term.
        Used for substituting terms when applying quantifier rules."""

        # Term is a variable
        if isinstance(term, Var):
            # Check if it is the variable we want to substitute
            # e.g in the term f(x,y), only substitute x if var is x, not y
            if term == var:
                return sub
            return term

        # Term is a constant, no variables to substitute
        if isinstance(term, Const):
            return term

        # Term is a function, recursively substitute in the arguments
        if isinstance(term, Func):
            new_args = tuple(self.substitute_term(arg, var, sub) for arg in term.args)
            return Func(term.name, new_args)

        raise ValueError(f"Unknown term type: {term}")

    def substitute_formula(self, formula: Formula, var: Var, sub: Term) -> Formula:
        """Within a formula, substitute every var term inside the formula with the substitute term.
        Used for substituting terms when applying quantifier rules."""

        # Top and Bottom contain no terms to substitute
        if isinstance(formula, Top) or isinstance(formula, Bottom):
            return formula

        # If it is an atomic formula, substitute in the arguments,
        # e.g. R(x,y) becomes R(a,y) if var is x and sub is a,
        # but a formula P remains P if it has no arguments,
        # since there are no terms to substitute
        if isinstance(formula, Atomic):
            new_args = tuple(
                self.substitute_term(arg, var, sub) for arg in formula.args
            )
            return Atomic(formula.name, new_args)

        # Recurse for ~
        if isinstance(formula, Not):
            new_arg = self.substitute_formula(formula.arg, var, sub)
            return Not(new_arg)

        # Recurse for &, substituting in both left and right sides
        if isinstance(formula, And):
            new_left = self.substitute_formula(formula.left, var, sub)
            new_right = self.substitute_formula(formula.right, var, sub)
            return And(new_left, new_right)

        # Recurse for |, substituting in both left and right sides
        if isinstance(formula, Or):
            new_left = self.substitute_formula(formula.left, var, sub)
            new_right = self.substitute_formula(formula.right, var, sub)
            return Or(new_left, new_right)

        # Recurse for ->, substituting in both left and right sides
        if isinstance(formula, Implies):
            new_left = self.substitute_formula(formula.left, var, sub)
            new_right = self.substitute_formula(formula.right, var, sub)
            return Implies(new_left, new_right)

        # Recurse for quantifiers, substituting in the body of the quantifier,
        if isinstance(formula, ForAll) or isinstance(formula, Exists):

            if formula.var == var:
                # If the quantifier binds the variable we want to substitute,
                # we do not substitute it in the body
                # if replacing x with a:
                # ! x. P(x, y) = ! x. P(x, y)
                # but if replacing y with a:
                # ! x. P(x, y) = ! x. P(x, a)
                return formula

            new_body = self.substitute_formula(formula.body, var, sub)
            return (
                ForAll(formula.var, new_body)
                if isinstance(formula, ForAll)
                else Exists(formula.var, new_body)
            )

        raise ValueError(f"Unknown formula type: {formula}")

    def ground_term(self, term: Term) -> bool:
        """Checks if a term is a ground term, i.e. contains no variables.

        Returns True if the term is a ground term, and False otherwise."""

        # Ground term, specific item in the domain, e.g. 1, "hello", etc.
        if isinstance(term, Const):
            return True

        # Not ground term, placeholder for any item in domain
        if isinstance(term, Var):
            return False

        # Ground term if all arguments ground terms, otherwise not ground term
        # e.g. f(const, const) = ground term, f(var, const) = not ground term
        if isinstance(term, Func):
            return all(self.ground_term(arg) for arg in term.args)

        raise ValueError(f"Unknown term type: {term}")

    def append_unique(self, items: list[Term], seen: set[Term], term: Term) -> None:
        """Append term only if it has not already been added."""
        if term not in seen:
            seen.add(term)
            items.append(term)

    def terms_in_term(self, term: Term) -> list[Term]:
        """Returns an ordered unique list of all ground terms contained within a term.

        For example:
        - a gives [a]
        - f(a) gives [a, f(a)]
        - f(x) gives []
        - f(x, a) gives [a]
        """

        terms: list[Term] = []
        seen: set[Term] = set()

        def visit(t: Term) -> None:
            if isinstance(t, Const):
                self.append_unique(terms, seen, t)
                return

            if isinstance(t, Var):
                return

            if isinstance(t, Func):
                # First collect inner terms, so a appears before f(a).
                for arg in t.args:
                    visit(arg)

                # Then include the function term itself if it is ground.
                if self.ground_term(t):
                    self.append_unique(terms, seen, t)
                return

            raise ValueError(f"Unknown term type: {t}")

        visit(term)
        return terms

    def terms_in_formula(self, formula: Formula) -> list[Term]:
        """Returns an ordered unique list of all ground terms contained within a formula."""

        terms: list[Term] = []
        seen: set[Term] = set()

        def add_terms(new_terms: list[Term]) -> None:
            for t in new_terms:
                self.append_unique(terms, seen, t)

        if isinstance(formula, Top) or isinstance(formula, Bottom):
            return []

        if isinstance(formula, Atomic):
            for arg in formula.args:
                add_terms(self.terms_in_term(arg))
            return terms

        if isinstance(formula, Not):
            return self.terms_in_formula(formula.arg)

        if (
            isinstance(formula, And)
            or isinstance(formula, Or)
            or isinstance(formula, Implies)
        ):
            add_terms(self.terms_in_formula(formula.left))
            add_terms(self.terms_in_formula(formula.right))
            return terms

        if isinstance(formula, ForAll) or isinstance(formula, Exists):
            return self.terms_in_formula(formula.body)

        raise ValueError(f"Unknown formula type: {formula}")

    def terms_in_formulas(self, formulas: list[Formula]) -> list[Term]:
        """Returns an ordered unique list of all ground terms contained within a list of formulas."""

        terms: list[Term] = []
        seen: set[Term] = set()

        for formula in formulas:
            for t in self.terms_in_formula(formula):
                self.append_unique(terms, seen, t)

        return terms

    def terms_in_sequent(self, left: list[Formula], right: list[Formula]) -> list[Term]:
        """Returns an ordered unique list of all ground terms contained within the sequent."""

        terms: list[Term] = []
        seen: set[Term] = set()

        for t in self.terms_in_formulas(left):
            self.append_unique(terms, seen, t)

        for t in self.terms_in_formulas(right):
            self.append_unique(terms, seen, t)

        return terms

    def copy_terms(
        self, tried_terms: dict[Formula, set[Term]]
    ) -> dict[Formula, set[Term]]:
        """Returns a copy of the tried_terms dictionary.

        Used for creating separate tried_terms for different branches
        when applying rules that create new branches, e.g. &R, |L, ->L."""

        new_tried = {}

        for formula, terms in tried_terms.items():
            new_tried[formula] = set(terms)

        return new_tried

    # Functions used to print steps for tracing and debugging

    def term_to_str(self, term: Term) -> str:
        """Converts a term back into readable text."""

        if isinstance(term, Const):
            return term.name

        if isinstance(term, Var):
            return term.name

        if isinstance(term, Func):
            args = ", ".join(self.term_to_str(arg) for arg in term.args)
            return f"{term.name}({args})"

        raise ValueError(f"Unknown term type: {term}")

    def formula_to_str(self, formula: Formula) -> str:
        """Converts a formula back into readable text."""

        if isinstance(formula, Top):
            return "T"

        if isinstance(formula, Bottom):
            return "F"

        if isinstance(formula, Atomic):
            if len(formula.args) == 0:
                return formula.name

            args = ", ".join(self.term_to_str(arg) for arg in formula.args)
            return f"{formula.name}({args})"

        if isinstance(formula, Not):
            return f"~{self.formula_to_str(formula.arg)}"

        if isinstance(formula, And):
            return f"({self.formula_to_str(formula.left)} & {self.formula_to_str(formula.right)})"

        if isinstance(formula, Or):
            return f"({self.formula_to_str(formula.left)} | {self.formula_to_str(formula.right)})"

        if isinstance(formula, Implies):
            return f"({self.formula_to_str(formula.left)} -> {self.formula_to_str(formula.right)})"

        if isinstance(formula, ForAll):
            return f"!{formula.var.name}. {self.formula_to_str(formula.body)}"

        if isinstance(formula, Exists):
            return f"?{formula.var.name}. {self.formula_to_str(formula.body)}"

        raise ValueError(f"Unknown formula type: {formula}")

    def sequent_to_str(self, left: list[Formula], right: list[Formula]) -> str:
        """Converts a sequent into readable text."""

        left_str = ", ".join(self.formula_to_str(f) for f in left)
        right_str = ", ".join(self.formula_to_str(f) for f in right)

        return f"{left_str} |- {right_str}"

    def trace_sequent(
        self,
        rule_name: str,
        left: list[Formula],
        right: list[Formula],
        depth: int,
    ):
        """Prints the current sequent if tracing is enabled."""

        if not self.trace:
            return

        if self.rule_steps >= 20:
            return

        indent = "  " * depth
        log(
            f"{indent}[{self.rule_steps}] {rule_name}: {self.sequent_to_str(left, right)}"
        )


class Imp_Solver_Term(Solver):

    def left_forall_inner_first(self, left: list[Formula]) -> list[ForAll]:
        """Prefer left-side universal formulae whose body is not another quantifier.

        This prevents an outer !L formula from starving inner !L formulae.
        """

        inner: list[ForAll] = []
        outer: list[ForAll] = []

        for f in left:
            if isinstance(f, ForAll):
                if isinstance(f.body, (ForAll, Exists)):
                    outer.append(f)
                else:
                    inner.append(f)

        return inner + outer

    def right_exists_inner_first(self, right: list[Formula]) -> list[Exists]:
        """Prefer right-side existential formulae whose body is not another quantifier.

        This prevents an outer ?R formula from starving inner ?R formulae.
        """

        inner: list[Exists] = []
        outer: list[Exists] = []

        for f in right:
            if isinstance(f, Exists):
                if isinstance(f.body, (ForAll, Exists)):
                    outer.append(f)
                else:
                    inner.append(f)

        return inner + outer

    def ground_richness(self, f: Formula) -> int:
        """Count ground terms in a quantifier's body.
        Higher = more useful for proof search heuristics."""
        if isinstance(f, (ForAll, Exists)):
            return len(self.terms_in_formula(f.body))
        return 0

    def try_existing(
        self,
        left: list[Formula],
        right: list[Formula],
        tried_terms: dict[Formula, set[Term]],
        depth: int,
    ) -> tuple[bool, list[Formula], list[Formula]]:
        """Improved !L / ?R using existing terms.

        Matching phase:
        - !L only tries right-side terms.
        - ?R only tries left-side terms.

        Fallback phase:
        - If no match is found, try any existing sequent term.
        """

        right_terms = self.terms_in_formulas(right)
        left_terms = self.terms_in_formulas(left)
        all_terms = self.terms_in_sequent(left, right)
        self.rng.shuffle(right_terms)
        self.rng.shuffle(left_terms)
        self.rng.shuffle(all_terms)

        # Fresh lists to shuffle without modifying original lists used for substitution
        shuffled_left = list(left)
        shuffled_right = list(right)
        self.rng.shuffle(shuffled_left)
        self.rng.shuffle(shuffled_right)

        _, right_atoms = self.predicate_data_in_formulas(right)
        _, left_atoms = self.predicate_data_in_formulas(left)
        # Exact match using opposite-side terms only
        # !L: match against right.
        for f in shuffled_left:
            if not isinstance(f, ForAll):
                continue

            used_terms = tried_terms.setdefault(f, set())
            for t in right_terms:
                if t in used_terms:
                    continue

                new_formula = self.substitute_formula(f.body, f.var, t)

                if new_formula in left:
                    used_terms.add(t)
                    continue

                if new_formula in right:
                    new_left = left + [new_formula]
                    used_terms.add(t)
                    self.rule_steps += 1
                    self.trace_sequent("!L (existing match)", new_left, right, depth)
                    return True, new_left, right

        # ?R: match against left.
        for f in shuffled_right:
            if not isinstance(f, Exists):
                continue

            used_terms = tried_terms.setdefault(f, set())

            for t in left_terms:
                if t in used_terms:
                    continue

                new_formula = self.substitute_formula(f.body, f.var, t)

                if new_formula in right:
                    used_terms.add(t)
                    continue

                if new_formula in left:
                    new_right = right + [new_formula]
                    used_terms.add(t)
                    self.rule_steps += 1
                    self.trace_sequent("?R (existing match)", left, new_right, depth)
                    return True, left, new_right

        # Atom overlap using opposite-side terms only
        # !L atom overlap.
        for f in shuffled_left:
            if not isinstance(f, ForAll):
                continue

            used_terms = tried_terms.setdefault(f, set())

            for t in right_terms:
                if t in used_terms:
                    continue

                new_formula = self.substitute_formula(f.body, f.var, t)

                if new_formula in left:
                    used_terms.add(t)
                    continue

                _, new_atoms = self.predicate_data(new_formula)

                if new_atoms & right_atoms:
                    new_left = left + [new_formula]
                    used_terms.add(t)
                    self.rule_steps += 1
                    self.trace_sequent("!L (atom overlap)", new_left, right, depth)
                    return True, new_left, right
        # ?R atom overlap.
        for f in shuffled_right:
            if not isinstance(f, Exists):
                continue

            used_terms = tried_terms.setdefault(f, set())

            for t in left_terms:
                if t in used_terms:
                    continue

                new_formula = self.substitute_formula(f.body, f.var, t)

                if new_formula in right:
                    used_terms.add(t)
                    continue

                _, new_atoms = self.predicate_data(new_formula)

                if new_atoms & left_atoms:
                    new_right = right + [new_formula]
                    used_terms.add(t)
                    self.rule_steps += 1
                    self.trace_sequent("?R (atom overlap)", left, new_right, depth)
                    return True, left, new_right

        # # Fallback: any unused existing term
        # shuffled_left = [f for f in shuffled_left if isinstance(f, ForAll)]
        # shuffled_right = [f for f in shuffled_right if isinstance(f, Exists)]

        # # Soft preference: 80% sort by ground richness, 20% leave shuffled
        # if self.rng.random() < 0.8:
        #     shuffled_left.sort(key=self.ground_richness, reverse=True)
        #     shuffled_right.sort(key=self.ground_richness, reverse=True)

        for f in self.left_forall_inner_first(shuffled_left):
            if not isinstance(f, ForAll):
                continue

            used_terms = tried_terms.setdefault(f, set())

            for t in all_terms:
                if t in used_terms:
                    continue

                new_formula = self.substitute_formula(f.body, f.var, t)
                used_terms.add(t)

                if new_formula in left:
                    continue

                new_left = left + [new_formula]

                self.rule_steps += 1
                self.trace_sequent("!L (fallback)", new_left, right, depth)
                return True, new_left, right

        for f in self.right_exists_inner_first(shuffled_right):
            if not isinstance(f, Exists):
                continue

            used_terms = tried_terms.setdefault(f, set())

            for t in all_terms:
                if t in used_terms:
                    continue

                new_formula = self.substitute_formula(f.body, f.var, t)
                used_terms.add(t)

                if new_formula in right:
                    continue

                new_right = right + [new_formula]
                self.rule_steps += 1
                self.trace_sequent("?R (fallback)", left, new_right, depth)
                return True, left, new_right

        return False, left, right

    def try_fresh(
        self,
        left: list[Formula],
        right: list[Formula],
        tried_terms: dict[Formula, set[Term]],
        depth,
    ) -> tuple[bool, list[Formula], list[Formula]]:
        """Fresh !L / ?R fallback.

        Prefer fresh !L before fresh ?R.
        """

        shuffled_left = list(left)
        shuffled_right = list(right)
        self.rng.shuffle(shuffled_left)
        self.rng.shuffle(shuffled_right)

        # Prefer !L fresh.
        for f in shuffled_left:
            if not isinstance(f, ForAll):
                continue

            fresh_term = self.fresh()
            new_formula = self.substitute_formula(f.body, f.var, fresh_term)

            tried_terms.setdefault(f, set()).add(fresh_term)

            if new_formula in left:
                continue

            new_left = left + [new_formula]

            self.rule_steps += 1
            self.trace_sequent("!L (fresh)", new_left, right, depth)
            return True, new_left, right

        # Only use ?R fresh if no !L fresh move is available.
        for f in shuffled_right:
            if not isinstance(f, Exists):
                continue

            fresh_term = self.fresh()
            new_formula = self.substitute_formula(f.body, f.var, fresh_term)

            tried_terms.setdefault(f, set()).add(fresh_term)

            if new_formula in right:
                continue

            new_right = right + [new_formula]
            self.rule_steps += 1
            self.trace_sequent("?R (fresh)", left, new_right, depth)
            return True, left, new_right

        return False, left, right

    def fresh(self) -> Const:
        """Generates a fresh constant term."""
        self.const_counter += 1
        return Const(f"__fresh_{self.const_counter}")

    def predicate_data(self, formula: Formula) -> tuple[set[str], set[Atomic]]:
        """Returns predicate names and complete atomic formulae in a formula.

        Predicate names:
            P from P(a)

        Complete atoms:
            Atomic("P", (Const("a"),)) from P(a)
        """

        if isinstance(formula, (Top, Bottom)):
            return set(), set()

        if isinstance(formula, Atomic):
            return {formula.name}, {formula}

        if isinstance(formula, Not):
            return self.predicate_data(formula.arg)

        if isinstance(formula, (And, Or, Implies)):
            left_names, left_atoms = self.predicate_data(formula.left)
            right_names, right_atoms = self.predicate_data(formula.right)

            return left_names | right_names, left_atoms | right_atoms

        if isinstance(formula, (ForAll, Exists)):
            return self.predicate_data(formula.body)

        raise ValueError(f"Unknown formula type: {formula}")

    def predicate_data_in_formulas(
        self,
        formulas: list[Formula],
    ) -> tuple[set[str], set[Atomic]]:
        """Returns predicate names and complete atoms in a list of formulae."""

        names: set[str] = set()
        atoms: set[Atomic] = set()

        for formula in formulas:
            formula_names, formula_atoms = self.predicate_data(formula)
            names.update(formula_names)
            atoms.update(formula_atoms)

        return names, atoms


class Imp_Solver_Term_Branch(Imp_Solver_Term):

    def prove(
        self,
        left: list[Formula],
        right: list[Formula],
        tried_terms: dict[Formula, set[Term]] | None = None,
        depth: int = 0,
    ) -> bool:
        """Proves the sequent left |- right by applying the appropriate rules based on the main connectives of the formulas in left and right."""

        # Check for interrupt before doing any work
        if self.check_limits(depth):
            return False

        if tried_terms is None:
            tried_terms = {}

        self.proof_calls += 1

        if depth > self.depth_reached:
            self.depth_reached = depth

        # ID, TR, FL (Close Branch)
        # &L, |R, ->R, ~L, ~R, !R, ?L (Fresh terms) (Continue Branch)
        # &R, |L, ->L (New Branches)
        # !l, ?R (Use existing term) (Continue Branch)
        # !l, ?R (Use new term) (Continue Branch)

        # ID, TR, FL (Close Branch)
        while not self.interrupt and not self.close(left, right):

            # Check for timeout before doing any work in the loop
            if self.check_limits(depth):
                return False

            # &L (Continue Branch)
            changed, new_left = self.expanded_and_or(left, And)
            if changed:
                left = new_left
                self.trace_sequent("&L", left, right, depth)
                continue

            # |R (Continue Branch)
            changed, new_right = self.expanded_and_or(right, Or)
            if changed:
                right = new_right
                self.trace_sequent("|R", left, right, depth)
                continue

            # ->R (Continue Branch)
            changed, new_left, new_right = self.imp_r(left, right)
            if changed:
                left = new_left
                right = new_right
                self.trace_sequent("->R", left, right, depth)
                continue

            # ~L (Continue Branch)
            changed, new_left, new_right = self.expanded_negation(left, right, "L")
            if changed:
                left = new_left
                right = new_right
                self.trace_sequent("~L", left, right, depth)
                continue

            # ~R (Continue Branch)
            changed, new_left, new_right = self.expanded_negation(left, right, "R")
            if changed:
                left = new_left
                right = new_right
                self.trace_sequent("~R", left, right, depth)
                continue

            # !R (Continue Branch) (Fresh terms)
            changed, new_right = self.fresh_quantifier(right, ForAll)
            if changed:
                right = new_right
                self.trace_sequent("!R (fresh)", left, right, depth)
                continue

            # ?L (Continue Branch) (Fresh terms)
            changed, new_left = self.fresh_quantifier(left, Exists)
            if changed:
                left = new_left
                self.trace_sequent("?L (fresh)", left, right, depth)
                continue

            # Get a list of branch tuples from available branching rules
            branch_candidates = self.branching_candidates(left, right)

            if branch_candidates:
                rule_name, b1_left, b1_right, b2_left, b2_right = branch_candidates[0]
                self.branches_created += 2
                self.rule_steps += 1
                self.trace_sequent(rule_name, b1_left, b1_right, depth + 1)
                self.trace_sequent(rule_name, b2_left, b2_right, depth + 1)

                # Recursively attempt to prove both branches
                return self.prove(
                    b1_left, b1_right, self.copy_terms(tried_terms), depth + 1
                ) and self.prove(
                    b2_left, b2_right, self.copy_terms(tried_terms), depth + 1
                )

            # !l/?R (Continue Branch) (unused existing term)
            changed, left, right = self.try_existing(left, right, tried_terms, depth)
            if changed:
                continue

            # !l/?R (Continue Branch) (fresh term)
            changed, left, right = self.try_fresh(left, right, tried_terms, depth)
            if changed:
                continue

            # No applicable rules, and not closed, so this branch fails
            self.trace_sequent("OPEN", left, right, depth)
            return False

        closed = not self.interrupt and self.close(left, right)

        if closed:
            self.trace_sequent("CLOSED", left, right, depth)

        return closed

    def sequent_score(self, left: list[Formula], right: list[Formula]) -> int:
        """Higher score means the branch looks closer to closure."""

        score = 0

        # Whole formula match: closes by ID
        formula_overlap = set(left) & set(right)
        if formula_overlap:
            score += 1000000

        # Top-right / Bottom-left closure
        if any(isinstance(f, Top) for f in right):
            score += 1000000
        if any(isinstance(f, Bottom) for f in left):
            score += 1000000

        # Predicate names and complete atoms
        left_pred_names, left_atoms = self.predicate_data_in_formulas(left)
        right_pred_names, right_atoms = self.predicate_data_in_formulas(right)

        # Overlaps between left and right
        pred_name_overlap = left_pred_names & right_pred_names
        atom_overlap = left_atoms & right_atoms

        # complete atomic overlap, e.g. P(a) exists on both sides
        score += 100 * len(atom_overlap)

        # Predicate-name overlap, e.g. P(a) on the left and P(b) on the right
        score += 20 * len(pred_name_overlap)

        # Ground term overlap, e.g. P(a) on left and Q(a) on right
        left_terms = set(self.terms_in_formulas(left))
        right_terms = set(self.terms_in_formulas(right))
        term_overlap = left_terms & right_terms
        score += 10 * len(term_overlap)

        # Prefer smaller sequents
        score -= 5 * (len(left) + len(right))

        return score

    def branch_candidate_score(
        self,
        candidate: tuple[
            str, list[Formula], list[Formula], list[Formula], list[Formula]
        ],
    ) -> int:
        """Score a branching candidate.

        Since both branches must close, the weaker branch matters most.
        """

        _, b1_left, b1_right, b2_left, b2_right = candidate

        s1 = self.sequent_score(b1_left, b1_right)
        s2 = self.sequent_score(b2_left, b2_right)

        # Weight the weaker branch more heavily, since both branches must close.
        return 2 * min(s1, s2) + max(s1, s2)

    def branching_candidates(
        self,
        left: list[Formula],
        right: list[Formula],
    ) -> list[tuple[str, list[Formula], list[Formula], list[Formula], list[Formula]]]:
        """Generate all available branching rule candidates. Sorted by best scored branch first.

        Branching rules:
        - &R
        - |L
        - ->L

        Each candidate is:
        (rule_name, branch1_left, branch1_right, branch2_left, branch2_right)
        """

        candidates = []

        # &R:
        for i, f in enumerate(right):
            if isinstance(f, And):
                b1_left = list(left)
                b1_right = right[:i] + [f.left] + right[i + 1 :]

                b2_left = list(left)
                b2_right = right[:i] + [f.right] + right[i + 1 :]

                candidates.append(
                    (
                        "&R",
                        b1_left,
                        b1_right,
                        b2_left,
                        b2_right,
                    )
                )

        # |L:
        for i, f in enumerate(left):
            if isinstance(f, Or):
                b1_left = left[:i] + [f.left] + left[i + 1 :]
                b1_right = list(right)

                b2_left = left[:i] + [f.right] + left[i + 1 :]
                b2_right = list(right)

                candidates.append(
                    (
                        "|L",
                        b1_left,
                        b1_right,
                        b2_left,
                        b2_right,
                    )
                )

        # ->L:
        for i, f in enumerate(left):
            if isinstance(f, Implies):
                b1_left = left[:i] + left[i + 1 :]
                b1_right = right + [f.left]

                b2_left = left[:i] + [f.right] + left[i + 1 :]
                b2_right = list(right)

                candidates.append(
                    (
                        "->L",
                        b1_left,
                        b1_right,
                        b2_left,
                        b2_right,
                    )
                )

        if len(candidates) <= 1:
            return candidates

        return sorted(
            candidates,
            key=self.branch_candidate_score,
            reverse=True,
        )


# --------------------------------------------------
# Functions
# --------------------------------------------------


# Needs log_file to be defined before this function
def log(message):
    """Logs a message to both the console and the log file."""

    print(message)
    with open("testing_log.txt", "a", encoding="utf-8") as log_file:
        log_file.write(message + "\n")


def tokeniser(s: str) -> list[str]:
    """Tokenises a string into a list of tokens for parsing."""

    tokens = []
    i = 0

    while i < len(s):

        # Skip whitespace
        if s[i].isspace():
            i += 1
            continue

        # Single-character tokens
        if s[i] in "~&|()!?,.":
            tokens.append(s[i])
            i += 1
            continue

        # Two-character token for implication
        if s[i : i + 2] == "->":
            tokens.append("->")
            i += 2
            continue

        # Relations, functions, variables
        if s[i].isalnum() or s[i] == "_":
            start = i
            while i < len(s) and (s[i].isalnum() or s[i] == "_"):
                i += 1
            tokens.append(s[start:i])
            continue

        raise SyntaxError(f"Unexpected character: {s[i]}")

    return tokens


def use_solver(
    solver: Solver,
    text_file: str,
    times: list[float],
    proof_calls: list[int],
    branches_created: list[int],
    depths: list[int],
    rule_steps: list[int],
    results: list[str],
    valid_count: int,
    invalid_count: int,
    interrupt_count: int,
) -> tuple[
    list[float],
    list[int],
    list[int],
    list[int],
    list[int],
    list[str],
    int,
    int,
    int,
]:
    """Uses the given solver to solve each formula in the given text file,
    records the time taken, proof calls, branches created, depth reached,
    rule steps, and results for each formula."""
    # Open the file "formulas.txt" and read each line as a formula to solve
    count = 0
    with open(text_file, "r") as file:

        # Read each formula, attempt to solve it, and print the time taken to solve it
        for line in file:

            count += 1
            # Strip whitespace and tokenize the formula
            line = line.strip()
            if line == "" or line.startswith("#"):
                continue

            # Try to parse the formula, skipping if there is an error
            try:
                formula = tokeniser(line)
                parser = Parser(formula)
                parsed_formula = parser.parse()

            except SyntaxError as e:
                log(f"Formula Line: {count} | PARSE ERROR | {line} | {e}")
                continue

            start = time.perf_counter()
            proof_status = solver.solve(parsed_formula)
            time_taken = time.perf_counter() - start

            times.append(time_taken)
            proof_calls.append(solver.proof_calls)
            branches_created.append(solver.branches_created)
            depths.append(solver.depth_reached)
            rule_steps.append(solver.rule_steps)

            if solver.interrupt:
                result = solver.status
                interrupt_count += 1
            else:
                result = str(proof_status)
                if proof_status:
                    valid_count += 1
                else:
                    invalid_count += 1

            results.append(result)

            log(
                f"Formula Line:{count} | "
                f"Proof Calls: {solver.proof_calls} | "
                f"Depth Reached: {solver.depth_reached} | "
                f"Rule Steps: {solver.rule_steps} | "
                f"Branches Created: {solver.branches_created} | "
                f"Time taken: {time_taken:.4f}s | "
                f"Result: {result} "
            )

    # Calculate average time for completed proofs (excluding interrupts)
    complete_times = []
    for i, (t, r) in enumerate(zip(times, results)):
        if r == "True" or r == "False":
            complete_times.append(t)
    average_time = sum(complete_times) / len(complete_times) if complete_times else 0

    log(
        f"Summary: {valid_count} valid | "
        f" {invalid_count} invalid | "
        f" {interrupt_count} unknown | "
        f"Average Time of complete proofs: {average_time:.4f}s\n"
    )
    return (
        times,
        proof_calls,
        branches_created,
        depths,
        rule_steps,
        results,
        valid_count,
        invalid_count,
        interrupt_count,
    )


# --------------------------------------------------
# Main program
# --------------------------------------------------

text_file = "formulas.txt"  # File containing formulas

with open("testing_log.txt", "a", encoding="utf-8") as log_file:
    log_file.write(
        f"\n\n===== New Run: {datetime.datetime.now()} | testing file: {text_file} =====\n\n"
    )

sys.setrecursionlimit(10000)

seed = 2807900

# Use separate RNG objects so one solver does not advance another solver's RNG state.
baseline_rng = random.Random(seed)
term_rng = random.Random(seed)
term_branch_rng = random.Random(seed)

max_time = 60
max_depth = 3000
max_branches = 50000000


# --------------------------------------------------
# Result storage
# --------------------------------------------------

baseline_times = []
baseline_proof_calls = []
baseline_branches_created = []
baseline_depths = []
baseline_rule_steps = []
baseline_results = []
baseline_valid_count = 0
baseline_invalid_count = 0
baseline_interrupt_count = 0

term_times = []
term_proof_calls = []
term_branches_created = []
term_depths = []
term_rule_steps = []
term_results = []
term_valid_count = 0
term_invalid_count = 0
term_interrupt_count = 0

term_branch_times = []
term_branch_proof_calls = []
term_branch_branches_created = []
term_branch_depths = []
term_branch_rule_steps = []
term_branch_results = []
term_branch_valid_count = 0
term_branch_invalid_count = 0
term_branch_interrupt_count = 0


# --------------------------------------------------
# Solver setup
# --------------------------------------------------

baseline_sol = Solver(
    max_time=max_time,
    max_depth=max_depth,
    max_branches=max_branches,
    rng=baseline_rng,
)

term_sol = Imp_Solver_Term(
    max_time=max_time,
    max_depth=max_depth,
    max_branches=max_branches,
    rng=term_rng,
    trace=False,
)

term_branch_sol = Imp_Solver_Term_Branch(
    max_time=max_time,
    max_depth=max_depth,
    max_branches=max_branches,
    rng=term_branch_rng,
    trace=False,
)


# --------------------------------------------------
# Run solvers
# --------------------------------------------------

log("Testing baseline solver...")
(
    baseline_times,
    baseline_proof_calls,
    baseline_branches_created,
    baseline_depths,
    baseline_rule_steps,
    baseline_results,
    baseline_valid_count,
    baseline_invalid_count,
    baseline_interrupt_count,
) = use_solver(
    baseline_sol,
    text_file,
    baseline_times,
    baseline_proof_calls,
    baseline_branches_created,
    baseline_depths,
    baseline_rule_steps,
    baseline_results,
    baseline_valid_count,
    baseline_invalid_count,
    baseline_interrupt_count,
)

log("Testing improved term-selection solver...")
(
    term_times,
    term_proof_calls,
    term_branches_created,
    term_depths,
    term_rule_steps,
    term_results,
    term_valid_count,
    term_invalid_count,
    term_interrupt_count,
) = use_solver(
    term_sol,
    text_file,
    term_times,
    term_proof_calls,
    term_branches_created,
    term_depths,
    term_rule_steps,
    term_results,
    term_valid_count,
    term_invalid_count,
    term_interrupt_count,
)

log("Testing improved term-selection + branch-ordering solver...")
(
    term_branch_times,
    term_branch_proof_calls,
    term_branch_branches_created,
    term_branch_depths,
    term_branch_rule_steps,
    term_branch_results,
    term_branch_valid_count,
    term_branch_invalid_count,
    term_branch_interrupt_count,
) = use_solver(
    term_branch_sol,
    text_file,
    term_branch_times,
    term_branch_proof_calls,
    term_branch_branches_created,
    term_branch_depths,
    term_branch_rule_steps,
    term_branch_results,
    term_branch_valid_count,
    term_branch_invalid_count,
    term_branch_interrupt_count,
)


# # --------------------------------------------------
# # Final comparison summary
# # --------------------------------------------------


def average(values: list[float | int]) -> float:
    """Returns the average of a list, or 0 if the list is empty."""
    return sum(values) / len(values) if values else 0


def completed(result: str) -> bool:
    """Returns True if the solver completed without interruption."""
    return result == "True" or result == "False"


def average_completed_time(times: list[float], results: list[str]) -> float:
    """Average time for completed proofs only."""
    return average([t for t, r in zip(times, results) if completed(r)])


# Indices where all three solvers completed.
all_completed_indices = []

for i, (baseline_result, term_result, term_branch_result) in enumerate(
    zip(baseline_results, term_results, term_branch_results)
):
    if (
        completed(baseline_result)
        and completed(term_result)
        and completed(term_branch_result)
    ):
        all_completed_indices.append(i)


# Comparable stats: only formulae completed by all three solvers.
baseline_completed_times = [baseline_times[i] for i in all_completed_indices]
term_completed_times = [term_times[i] for i in all_completed_indices]
term_branch_completed_times = [term_branch_times[i] for i in all_completed_indices]

baseline_completed_proof_calls = [
    baseline_proof_calls[i] for i in all_completed_indices
]
term_completed_proof_calls = [term_proof_calls[i] for i in all_completed_indices]
term_branch_completed_proof_calls = [
    term_branch_proof_calls[i] for i in all_completed_indices
]

baseline_completed_branches = [
    baseline_branches_created[i] for i in all_completed_indices
]
term_completed_branches = [term_branches_created[i] for i in all_completed_indices]
term_branch_completed_branches = [
    term_branch_branches_created[i] for i in all_completed_indices
]

baseline_completed_rule_steps = [baseline_rule_steps[i] for i in all_completed_indices]
term_completed_rule_steps = [term_rule_steps[i] for i in all_completed_indices]
term_branch_completed_rule_steps = [
    term_branch_rule_steps[i] for i in all_completed_indices
]

baseline_completed_depths = [baseline_depths[i] for i in all_completed_indices]
term_completed_depths = [term_depths[i] for i in all_completed_indices]
term_branch_completed_depths = [term_branch_depths[i] for i in all_completed_indices]


# Overall completed-proof average times.
baseline_avg_time = average_completed_time(baseline_times, baseline_results)
term_avg_time = average_completed_time(term_times, term_results)
term_branch_avg_time = average_completed_time(
    term_branch_times,
    term_branch_results,
)


log("Final Summary:")
log(f"All three completed: {len(all_completed_indices)} formulas")
log("")

log("Baseline totals:")
log(f"  Valid:      {baseline_valid_count}")
log(f"  Invalid:    {baseline_invalid_count}")
log(f"  Interrupts: {baseline_interrupt_count}")
log(f"  Average time of completed proofs: {baseline_avg_time:.4f}s")
log("")

log("Term-selection totals:")
log(f"  Valid:      {term_valid_count}")
log(f"  Invalid:    {term_invalid_count}")
log(f"  Interrupts: {term_interrupt_count}")
log(f"  Average time of completed proofs: {term_avg_time:.4f}s")
log("")

log("Term-selection + branch-ordering totals:")
log(f"  Valid:      {term_branch_valid_count}")
log(f"  Invalid:    {term_branch_invalid_count}")
log(f"  Interrupts: {term_branch_interrupt_count}")
log(f"  Average time of completed proofs: {term_branch_avg_time:.4f}s")
log("")

log("Averages where all three solvers completed:")
log(
    f"  Proof calls:      "
    f"baseline={average(baseline_completed_proof_calls):.2f}, "
    f"term={average(term_completed_proof_calls):.2f}, "
    f"term+branch={average(term_branch_completed_proof_calls):.2f}"
)
log(
    f"  Branches created: "
    f"baseline={average(baseline_completed_branches):.2f}, "
    f"term={average(term_completed_branches):.2f}, "
    f"term+branch={average(term_branch_completed_branches):.2f}"
)
log(
    f"  Rule steps:       "
    f"baseline={average(baseline_completed_rule_steps):.2f}, "
    f"term={average(term_completed_rule_steps):.2f}, "
    f"term+branch={average(term_branch_completed_rule_steps):.2f}"
)
log(
    f"  Depth reached:    "
    f"baseline={average(baseline_completed_depths):.2f}, "
    f"term={average(term_completed_depths):.2f}, "
    f"term+branch={average(term_branch_completed_depths):.2f}"
)
log(
    f"  Time taken:       "
    f"baseline={average(baseline_completed_times):.6f}s, "
    f"term={average(term_completed_times):.6f}s, "
    f"term+branch={average(term_branch_completed_times):.6f}s"
)
log("")


# # --------------------------------------------------
# # Run solvers
# # --------------------------------------------------

# log("Testing improved term-selection solver...")
# (
#     term_times,
#     term_proof_calls,
#     term_branches_created,
#     term_depths,
#     term_rule_steps,
#     term_results,
#     term_valid_count,
#     term_invalid_count,
#     term_interrupt_count,
# ) = use_solver(
#     term_sol,
#     text_file,
#     term_times,
#     term_proof_calls,
#     term_branches_created,
#     term_depths,
#     term_rule_steps,
#     term_results,
#     term_valid_count,
#     term_invalid_count,
#     term_interrupt_count,
# )

# log("Testing improved term-selection + branch-ordering solver...")
# (
#     term_branch_times,
#     term_branch_proof_calls,
#     term_branch_branches_created,
#     term_branch_depths,
#     term_branch_rule_steps,
#     term_branch_results,
#     term_branch_valid_count,
#     term_branch_invalid_count,
#     term_branch_interrupt_count,
# ) = use_solver(
#     term_branch_sol,
#     text_file,
#     term_branch_times,
#     term_branch_proof_calls,
#     term_branch_branches_created,
#     term_branch_depths,
#     term_branch_rule_steps,
#     term_branch_results,
#     term_branch_valid_count,
#     term_branch_invalid_count,
#     term_branch_interrupt_count,
# )


# # --------------------------------------------------
# # Final comparison summary
# # --------------------------------------------------


# def average(values: list[float | int]) -> float:
#     """Returns the average of a list, or 0 if the list is empty."""
#     return sum(values) / len(values) if values else 0


# def completed(result: str) -> bool:
#     """Returns True if the solver completed without interruption."""
#     return result == "True" or result == "False"


# def average_completed_time(times: list[float], results: list[str]) -> float:
#     """Average time for completed proofs only."""
#     return average([t for t, r in zip(times, results) if completed(r)])


# # Indices where both improved solvers completed.
# both_completed_indices = []

# for i, (term_result, term_branch_result) in enumerate(
#     zip(term_results, term_branch_results)
# ):
#     if completed(term_result) and completed(term_branch_result):
#         both_completed_indices.append(i)


# # Comparable stats: only formulae completed by both improved solvers.
# term_completed_times = [term_times[i] for i in both_completed_indices]
# term_branch_completed_times = [term_branch_times[i] for i in both_completed_indices]

# term_completed_proof_calls = [term_proof_calls[i] for i in both_completed_indices]
# term_branch_completed_proof_calls = [
#     term_branch_proof_calls[i] for i in both_completed_indices
# ]

# term_completed_branches = [term_branches_created[i] for i in both_completed_indices]
# term_branch_completed_branches = [
#     term_branch_branches_created[i] for i in both_completed_indices
# ]

# term_completed_rule_steps = [term_rule_steps[i] for i in both_completed_indices]
# term_branch_completed_rule_steps = [
#     term_branch_rule_steps[i] for i in both_completed_indices
# ]

# term_completed_depths = [term_depths[i] for i in both_completed_indices]
# term_branch_completed_depths = [term_branch_depths[i] for i in both_completed_indices]


# # Overall completed-proof average times.
# term_avg_time = average_completed_time(term_times, term_results)
# term_branch_avg_time = average_completed_time(
#     term_branch_times,
#     term_branch_results,
# )


# log("Final Summary:")
# log(f"Both improved solvers completed: {len(both_completed_indices)} formulas")
# log("")

# log("Term-selection totals:")
# log(f"  Valid:      {term_valid_count}")
# log(f"  Invalid:    {term_invalid_count}")
# log(f"  Interrupts: {term_interrupt_count}")
# log(f"  Average time of completed proofs: {term_avg_time:.4f}s")
# log("")

# log("Term-selection + branch-ordering totals:")
# log(f"  Valid:      {term_branch_valid_count}")
# log(f"  Invalid:    {term_branch_invalid_count}")
# log(f"  Interrupts: {term_branch_interrupt_count}")
# log(f"  Average time of completed proofs: {term_branch_avg_time:.4f}s")
# log("")

# log("Averages where both improved solvers completed:")
# log(
#     f"  Proof calls:      "
#     f"term={average(term_completed_proof_calls):.2f}, "
#     f"term+branch={average(term_branch_completed_proof_calls):.2f}"
# )
# log(
#     f"  Branches created: "
#     f"term={average(term_completed_branches):.2f}, "
#     f"term+branch={average(term_branch_completed_branches):.2f}"
# )
# log(
#     f"  Rule steps:       "
#     f"term={average(term_completed_rule_steps):.2f}, "
#     f"term+branch={average(term_branch_completed_rule_steps):.2f}"
# )
# log(
#     f"  Depth reached:    "
#     f"term={average(term_completed_depths):.2f}, "
#     f"term+branch={average(term_branch_completed_depths):.2f}"
# )
# log(
#     f"  Time taken:       "
#     f"term={average(term_completed_times):.6f}s, "
#     f"term+branch={average(term_branch_completed_times):.6f}s"
# )
# log("")
