"""Steps for graph.feature: checkouts of the fixtures, and reading what
cubletgraph wrote. Running it, and the checks, are pubtest's."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from importlib import resources
from pathlib import Path

import jsonschema
from pubtest.steps import phrase
from pytest_bdd import given, scenarios, then, when

scenarios("graph.feature")

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "checkouts"
SCHEMA = resources.files("cubletgraph").joinpath("schema")
#: A commit made the same way each time, so its id does not change.
FIXED = {
    "GIT_AUTHOR_NAME": "fixture",
    "GIT_AUTHOR_EMAIL": "fixture@example.org",
    "GIT_AUTHOR_DATE": "2026-12-29T00:00:00Z",
    "GIT_COMMITTER_NAME": "fixture",
    "GIT_COMMITTER_EMAIL": "fixture@example.org",
    "GIT_COMMITTER_DATE": "2026-12-29T00:00:00Z",
}


def _here(ctx) -> Path:
    return Path(ctx.directory)


@given(phrase('checkouts of the fixtures "{names}" in "{where}"'))
def checkouts(pubtest_ctx, names, where):
    for name in (n.strip() for n in names.split(",")):
        target = _here(pubtest_ctx) / where / name
        shutil.copytree(FIXTURES / name, target)
        # A fixture's features are kept as .feature.in, so this suite's own
        # checks (pubrules' TEST-03) don't take them for scenarios to run.
        for kept in target.rglob("*.feature.in"):
            kept.rename(kept.with_suffix(""))
        env = {**os.environ, **FIXED}
        for command in (["init", "-q", "-b", "main"], ["add", "-A", "-f"], ["commit", "-q", "-m", "fixture"]):
            subprocess.run(["git", "-C", str(target), *command], check=True, env=env)


@given(phrase('the file "{path}" changes its format to {number:d}'))
def changes_format(pubtest_ctx, path, number):
    target = _here(pubtest_ctx) / path
    data = json.loads(target.read_text(encoding="utf-8"))
    data["format"] = number
    target.write_text(json.dumps(data), encoding="utf-8")


@when(phrase('I read the node "{key}" of "{path}"'))
def read_node(pubtest_ctx, key, path):
    nodes = json.loads((_here(pubtest_ctx) / path).read_text(encoding="utf-8"))["nodes"]
    pubtest_ctx.attempt(lambda: next(n for n in nodes if n["id"] == key))


@when(phrase('I read the links of "{path}"'))
def read_links(pubtest_ctx, path):
    links = json.loads((_here(pubtest_ctx) / path).read_text(encoding="utf-8"))["links"]
    pubtest_ctx.attempt(
        lambda: [
            f"{l['source']} {l['kind']} {l['target']}" + (f" ×{l['weight']}" if l.get("weight", 1) > 1 else "")
            for l in links
        ]
    )


@when("the schema copies are checked against their sums")
def sums(pubtest_ctx):
    def check():
        wrong = []
        for line in SCHEMA.joinpath("SHA256SUMS").read_text(encoding="utf-8").splitlines():
            digest, name = line.split()
            if hashlib.sha256(SCHEMA.joinpath(name).read_bytes()).hexdigest() != digest:
                wrong.append(name)
        return wrong

    pubtest_ctx.attempt(check)


@then(phrase("the file \"{path}\" passes pgraph's {which} schema"))
def passes(pubtest_ctx, path, which):
    schema = json.loads(SCHEMA.joinpath(f"{which}-1.json").read_text(encoding="utf-8"))
    data = json.loads((_here(pubtest_ctx) / path).read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(data)


@then(phrase('the files "{first}" and "{second}" are the same'))
def same(pubtest_ctx, first, second):
    a = (_here(pubtest_ctx) / first).read_bytes()
    b = (_here(pubtest_ctx) / second).read_bytes()
    assert a == b, f"{first} and {second} differ"
