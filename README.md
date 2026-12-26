# First-order logic theorem prover

Can a conclusion be proved from a set of assumptions? This Python program parses first-order formulae and searches backwards for a proof using the LK′ sequent calculus. It runs each formula through three search strategies so you can see how the order of proof steps affects the work required.

## Try three formulae

Use Python 3.12 from the repository root. The prover uses the standard library. Create a plain text file named `formulas.txt` in that directory with the following three lines.

```text
P(a) -> P(a)
P(a) -> Q(a)
(! x. P(x)) -> P(a)
```

Run [the prover](Primary%20System/prover.py) from the repository root.

```sh
python "Primary System/prover.py"
```

Each solver should report **2 valid, 1 invalid and 0 unknown**. The second implication fails because knowing `P(a)` tells us nothing about `Q(a)`. The third follows because a property that holds for every object holds for `a`.

The program prints results and appends them to `testing_log.txt` in the working directory. It skips blank lines and lines starting with `#`. A search interrupted by a limit counts as unknown.

## Compare the strategies

| Class | What changes |
| --- | --- |
| `Solver` | Provides the baseline backward search. |
| `Imp_Solver_Term` | Prioritises terms when instantiating quantifiers. |
| `Imp_Solver_Term_Branch` | Also chooses which branch to explore first. |

Look at proof calls, branches created, rule applications and depth alongside runtime. The final comparison uses formulae that all three strategies completed.

The [Dataset Converters folder](Dataset%20Converters/) includes separate tools for preparing TPTP, FOLIO and ProverQA inputs. The example above runs without those datasets.
