# cubletgraph

The cublet layer of the network explorer. It reads each package's checkout
and writes [pgraph](https://github.com/Sustenaut/pgraph)'s two files,
format 1:

- `code.graph.json`: packages, their cublets, each cublet's functions and
  Gherkin rules, and the links between them;
- `code.kinds.json`: how each kind looks and what its panel shows, with
  links into the code on GitHub.

```sh
cubletgraph ROOT pubbase pubdep pubrules [--owner Sustenaut] [--own NAME]... [--out code.graph.json] [--kinds code.kinds.json]
```

ROOT holds one git checkout per package (`ROOT/pubdep`, …). The files go to
the private `cubletgraph-data` repository, never to a public place. Name each package of ours with `--own` (pubint, say): one without a record is then shown as having none, not as outside our control.

## What it reads

| From a checkout | Becomes |
| --- | --- |
| `src/<name>/cublets.json`, format 3 | a `package` node, a `cublet` node for each cublet, and a `uses` link for each of its `uses` |
| a cublet's `programs` and `unnamed_programs`, each package's `package.programs` (pubdep 0.4.1 and later) | a `runs` link to the cublet that starts each program, or to a `program` node when no package read here installs it (git, cargo), and the tag `unnamed-programs` |
| the module of each cublet | its summary (the docstring's first paragraph) and a `function` node for each function, with its line |
| `@rule:<id>` tags in `tests/**/*.feature` | a `rule` node in the cublet that names the rule, with its text, file, line and scenarios |
| pubtest's `coverage/links.json` (`make links`), when the suite kept it | the scenarios that ran each function, a `test` link from a rule to each function in its own cublet that its scenarios ran, and `uncovered` on a function no test ran |
| `pyproject.toml`, `git rev-parse HEAD` | the package's version on main and the commit every link into GitHub names |

A package a record names that has no record of its own is an `outside`
node, and so is a third-party package, tagged `third-party`.

It works out nothing: every link is a record's `uses` or a test pubtest saw
run. It reads the record by its format number and refuses one it doesn't
know, so it never imports pubdep. The file names no instance and no host. The
same checkouts give the same bytes.

## pgraph's schemas

`src/cubletgraph/schema/` holds copies of pgraph's `graph-1.json` and
`kinds-1.json`, pinned by `SHA256SUMS` (see `SOURCE`). The tests check what
it writes against them, and fail when a copy differs from its sum.

## Tests

`make venv functional`: the Gherkin suite in `tests/features/`, on pubtest's
steps, over two fixture checkouts in `tests/fixtures/checkouts/`.

## Minimum Python version

<!-- pubrules:begin minimum -->

The oldest Python version it runs on is `requires-python` in [`pyproject.toml`](https://github.com/Sustenaut/cubletgraph/blob/main/pyproject.toml).

<!-- pubrules:end minimum -->

## Security

<!-- pubrules:begin security -->

Please report a vulnerability [privately](https://github.com/Sustenaut/cubletgraph/security/advisories/new), not in a public issue. [`SECURITY.md`](https://github.com/Sustenaut/cubletgraph/blob/main/SECURITY.md) says what is checked, and what it doesn't protect against.

<!-- pubrules:end security -->

## Licence

<!-- pubrules:begin licence -->

Licensed under Apache-2.0: see [`LICENSE`](https://github.com/Sustenaut/cubletgraph/blob/main/LICENSE).

<!-- pubrules:end licence -->
