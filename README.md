# First-order logic theorem prover

This Python program checks whether a conclusion follows from a set of assumptions. It parses logical formulae, builds a syntax tree and searches backwards for a proof using the LK′ sequent calculus.

**The order of proof steps changes the size of the search.** I implemented three strategies and instrumented each to count proof calls, branches, rule applications and depth. On the third example below, changing the branch order reduces the search from seven proof calls to three.

## Try three formulae

Use Python 3.12 and the standard library. From the repository root, create a plain text file called `formulas.txt` with these three lines.

```text
P(a) -> Q(a)
((! x. (P(x) -> Q(x))) & P(a)) -> Q(a)
((P(a) | Q(a)) & (R(a) | S(a))) -> (S(a) | R(a))
```

```sh
python "Primary System/prover.py"
```

Each solver should report **2 valid, 1 invalid and 0 unknown**. The first line is invalid because knowing `P(a)` alone tells us nothing about `Q(a)`. The second supplies the missing rule for every object. In the third, the conclusion follows from `R(a) | S(a)` alone.

## Compare the third proof

| Search strategy | Proof calls | Branches created |
| --- | ---: | ---: |
| [Baseline](Primary%20System/prover.py#L313) | 7 | 6 |
| [Prioritise terms for quantifiers](Primary%20System/prover.py#L1189) | 7 | 6 |
| [Also prioritise branches](Primary%20System/prover.py#L1519) | 3 | 2 |

The [branch scoring function](Primary%20System/prover.py#L1686-L1704) gives more weight to the weaker of two branches because both must succeed. The figures above describe this particular formula. Other inputs can favour different strategies.

The program appends results to `testing_log.txt` and reports an unknown result when a search hits a limit. The [dataset converters](Dataset%20Converters/) prepare TPTP, FOLIO and ProverQA inputs for larger experiments.
