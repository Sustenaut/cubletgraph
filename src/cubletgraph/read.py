"""What the cublet layer reads from one package's checkout.

- its cublet record, ``src/<name>/cublets.json``, by its format number: a
  format this package does not know is refused, never guessed at, so the
  layer needs no import of pubdep;
- its modules' first docstring paragraph and their functions, by ``ast``;
- its Gherkin rules, by their ``@rule:<id>`` tags, with their scenarios;
- pubtest's links (``coverage/links.json``), when the suite kept them: which
  scenarios ran which function.

Nothing here works out a dependency: every link the layer draws is a
record's ``uses``, or a test pubtest saw run.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

#: The cublet record formats this package reads.
RECORD_FORMATS = (3,)

RULE_TAG = re.compile(r"@rule:([\w.\-]+)")


class Refused(Exception):
    """A checkout this layer cannot read as it is."""


@dataclass
class Test:
    scenario: str
    feature: str
    line: int
    rules: list[str]


@dataclass
class Package:
    name: str
    root: Path
    record: dict
    version: str | None
    commit: str
    #: Rule id -> {"rule", "file", "line", "scenarios": [{"name", "line"}]}.
    rules: dict[str, dict] = field(default_factory=dict)
    #: None when the suite kept no links.
    tests: list[Test] | None = None
    #: Dotted module -> qualified function -> indices into `tests`.
    ran: dict[str, dict[str, list[int]]] = field(default_factory=dict)

    @property
    def src(self) -> Path:
        return self.root / "src" / self.name


def record(root: Path, name: str) -> dict:
    """The package's cublet record, or a refusal that says why not."""
    path = root / "src" / name / "cublets.json"
    if not path.is_file():
        raise Refused(f"{name} has no cublet record at {path.relative_to(root)}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") not in RECORD_FORMATS:
        raise Refused(
            f"{name}'s cublet record is format {data.get('format')!r}; "
            f"this cubletgraph reads format {', '.join(map(str, RECORD_FORMATS))}"
        )
    if not isinstance(data.get("cublets"), dict):
        raise Refused(f"{name}'s cublet record has no cublets")
    return data


def commit(root: Path) -> str:
    """The commit the checkout is at."""
    done = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise Refused(f"{root.name} is not a git checkout: {done.stderr.strip()}")
    return done.stdout.strip()


def version(root: Path) -> str | None:
    path = root / "pyproject.toml"
    if not path.is_file():
        return None
    return tomllib.loads(path.read_text(encoding="utf-8")).get("project", {}).get("version")


def source(pkg: Package, cublet: str) -> Path | None:
    """A cublet's module: `a.b` is src/<pkg>/a/b.py or src/<pkg>/a/b/__init__.py."""
    parts = [] if cublet == "__init__" else cublet.split(".")
    for path in (pkg.src.joinpath(*parts).with_suffix(".py") if parts else None, pkg.src.joinpath(*parts, "__init__.py")):
        if path is not None and path.is_file():
            return path
    return None


def summary(path: Path | None) -> str:
    """The first paragraph of a module's docstring, on one line."""
    if path is None:
        return ""
    try:
        doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8")))
    except SyntaxError:
        return ""
    return " ".join((doc or "").strip().split("\n\n")[0].split())


def functions(path: Path | None) -> dict[str, int]:
    """Qualified name (``Class.method``, as pubtest names them) -> first line."""
    if path is None:
        return {}
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return {}
    out: dict[str, int] = {}

    def walk(body: list[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[prefix + node.name] = node.lineno
            elif isinstance(node, ast.ClassDef):
                walk(node.body, f"{prefix}{node.name}.")

    walk(tree.body, "")
    return out


def rules(root: Path) -> dict[str, dict]:
    """Every tagged rule of the package's features, with its scenarios."""
    found: dict[str, dict] = {}
    for feature in sorted(root.glob("tests/**/*.feature")):
        pending: list[str] = []
        current: list[dict] = []
        fence: str | None = None
        for number, line in enumerate(feature.read_text(encoding="utf-8").splitlines(), 1):
            text = line.strip()
            # A doc string (between """ or ``` lines) is text, never a rule or scenario.
            if fence is not None:
                if text.startswith(fence):
                    fence = None
                continue
            if text.startswith(('"""', "```")):
                fence = text[:3]
                continue
            if text.startswith("@"):
                pending += RULE_TAG.findall(text)
                continue
            if text.startswith("Rule:"):
                current = [
                    found.setdefault(
                        tag,
                        {"rule": text[5:].strip(), "file": feature.relative_to(root).as_posix(), "line": number, "scenarios": []},
                    )
                    for tag in pending
                ]
            elif text.startswith(("Scenario:", "Scenario Outline:", "Example:")):
                for entry in current:
                    entry["scenarios"].append({"name": text.split(":", 1)[1].strip(), "line": number})
            if text and not text.startswith("#"):
                pending = []
    return found


def links(root: Path) -> tuple[list[Test] | None, dict[str, dict[str, list[int]]]]:
    """pubtest's links: the tests, and which of them ran each function."""
    path = root / "coverage" / "links.json"
    if not path.is_file():
        return None, {}
    data = json.loads(path.read_text(encoding="utf-8"))
    tests = [
        Test(
            scenario=t.get("scenario") or "",
            feature=t.get("feature") or "",
            line=int(t.get("line") or 0),
            rules=sorted(x[5:] for x in t.get("tags", []) if x.startswith("rule:")),
        )
        for t in data.get("tests", [])
    ]
    ran = {
        module: {name: sorted(f.get("tests", [])) for name, f in entry.get("functions", {}).items()}
        for module, entry in data.get("modules", {}).items()
    }
    return tests, ran


def package(root: Path, name: str) -> Package:
    """Everything the layer reads from one checkout."""
    tests, ran = links(root)
    return Package(
        name=name,
        root=root,
        record=record(root, name),
        version=version(root),
        commit=commit(root),
        rules=rules(root),
        tests=tests,
        ran=ran,
    )
