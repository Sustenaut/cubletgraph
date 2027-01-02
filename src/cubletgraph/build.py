"""The cublet layer's graph file, in pgraph's format 1.

Nodes, each id starting with ``code:``:

- ``code:package/<name>``: a package with a record; one that a record names
  but which has none is ``outside``: one of ours says it has no record,
  any other is tagged ``third-party``;
- ``code:cublet/<package>/<cublet>``, inside its package;
- ``code:function/<package>/<cublet>#<Qualified.name>``, inside its cublet,
  tagged ``uncovered`` when pubtest's links say no test ran it;
- ``code:rule/<package>/<rule id>``, inside the cublet that names it;
- ``code:program/<name>``: a program a cublet starts that no package here installs.

Links: ``uses`` from a cublet to each cublet its record uses (to the
package, when that package has no record), and ``test`` from a rule to each
function its scenarios ran, weighted by how many did. ``runs`` from a cublet
to the cublet that starts each program its code starts (the record's
``programs``, found through each package's ``package.programs``), or to a
``code:program/<name>`` node when no package read here installs it (git,
cargo). A cublet that starts a program nobody named is tagged
``unnamed-programs``.

The file names no instance and no host: it is the code alone. The same
checkouts always give the same bytes.
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from . import read

#: How many of the scenarios that ran a function its panel lists.
SHOWN = 20

LAYER = "code"


def _sorted(nodes: dict[str, dict], links: dict[tuple[str, str, str], int]) -> tuple[list[dict], list[dict]]:
    out_links = [
        {"source": s, "target": t, "kind": k, **({"weight": w} if w > 1 else {})} for (s, t, k), w in sorted(links.items())
    ]
    return [nodes[k] for k in sorted(nodes)], out_links


def build(packages: list[read.Package], owner: str, by: str, own: frozenset[str] = frozenset()) -> dict:
    """The graph file for these packages' checkouts.

    ``own`` names the packages that are ours: one of them without a record is
    shown as such, never as outside our control.
    """
    packages = sorted(packages, key=lambda p: p.name)
    nodes: dict[str, dict] = {}
    links: dict[tuple[str, str, str], int] = {}
    named = {p.name: p for p in packages}

    def link(source: str, target: str, kind: str, weight: int = 1) -> None:
        links[(source, target, kind)] = links.get((source, target, kind), 0) + weight

    # Packages named but not read: ours (no record) or third-party, by ecosystem.
    # Ours wins whoever names it first, so the order of the packages doesn't matter.
    unread: dict[str, set[str | None]] = {}

    def outside(name: str, ecosystem: str | None) -> str:
        unread.setdefault(name, set()).add(None if name in own else ecosystem)
        return f"code:package/{name}"

    for p in packages:
        repo = f"{owner}/{p.name}"
        common = {"package": p.name, "repo": repo, "commit": p.commit}
        cublets = p.record["cublets"]
        pkg = f"code:package/{p.name}"
        nodes[pkg] = {
            "id": pkg,
            "kind": "package",
            "label": p.name,
            "fields": {
                **common,
                "version": p.version or "",
                "ecosystem": p.record.get("package", {}).get("ecosystem", ""),
                "cublets": len(cublets),
                "linked": p.tests is not None,
            },
        }
        for name, c in sorted(cublets.items()):
            cid = f"code:cublet/{p.name}/{name}"
            path = read.source(p, name)
            rel = path.relative_to(p.root).as_posix() if path else None
            module = p.name if name == "__init__" else f"{p.name}.{name}"
            ran = p.ran.get(module, {})
            fields: dict = {**common, "tier": c.get("tier")}
            if rel:
                fields["path"] = rel
            for key in ("interface", "behaviour", "implementation"):
                if c.get(key):
                    fields[key] = c[key]
            if c.get("third_party"):
                fields["third_party"] = sorted(c["third_party"])
            if c.get("programs"):
                fields["programs"] = sorted(c["programs"])
            ctags = ["unnamed-programs"] if c.get("unnamed_programs") else []
            nodes[cid] = {
                "id": cid,
                "kind": "cublet",
                "label": name,
                "parent": pkg,
                "summary": read.summary(path),
                "tags": ctags,
                "fields": fields,
            }

            fids: dict[str, str] = {}
            for fname, line in sorted(read.functions(path).items(), key=lambda x: (x[1], x[0])):
                fid = f"code:function/{p.name}/{name}#{fname}"
                fids[fname] = fid
                ran_by = ran.get(fname, [])
                tags = ["uncovered"] if p.tests is not None and not ran_by else []
                ffields: dict = {**common, "path": rel, "line": line}
                if p.tests is not None:
                    shown = sorted(ran_by, key=lambda i: (p.tests[i].feature, p.tests[i].line))[:SHOWN]
                    ffields["tests"] = len(ran_by)
                    ffields["ran_by"] = [
                        {"name": p.tests[i].scenario, "file": p.tests[i].feature, "line": p.tests[i].line} for i in shown
                    ]
                    ffields["ran_note"] = (
                        f"{len(ran_by)} scenarios ran it" + (f"; the first {SHOWN} are listed" if len(ran_by) > SHOWN else "")
                    )
                nodes[fid] = {"id": fid, "kind": "function", "label": fname, "parent": cid, "tags": tags, "fields": ffields}

            for rid in sorted(c.get("rules", [])):
                key = f"code:rule/{p.name}/{rid}"
                text = p.rules.get(rid, {})
                rfields: dict = {**common}
                for k in ("file", "line", "scenarios"):
                    if k in text:
                        rfields[k] = text[k]
                rule_tests = [i for i, t in enumerate(p.tests or []) if rid in t.rules]
                if p.tests is not None:
                    rfields["tests"] = len(rule_tests)
                nodes[key] = {"id": key, "kind": "rule", "label": rid, "parent": cid, "summary": text.get("rule", ""), "fields": rfields}
                ran_set = set(rule_tests)
                for fname, fid in fids.items():
                    n = len(ran_set.intersection(ran.get(fname, [])))
                    if n:
                        link(key, fid, "test", n)

    # Each program a read package installs, and the cublet it starts (package.programs).
    installed: dict[str, str] = {}
    for p in packages:
        for program, cublet in sorted(p.record.get("package", {}).get("programs", {}).items()):
            if cublet in p.record["cublets"]:
                installed.setdefault(program, f"code:cublet/{p.name}/{cublet}")

    for p in packages:
        for name, c in p.record["cublets"].items():
            source = f"code:cublet/{p.name}/{name}"
            for program in c.get("programs", []):
                target = installed.get(program)
                if target is None:
                    target = f"code:program/{program}"
                    nodes.setdefault(
                        target,
                        {
                            "id": target,
                            "kind": "program",
                            "label": program,
                            "summary": "A program no package read here installs.",
                        },
                    )
                if target != source:
                    link(source, target, "runs")
            for used in c.get("uses", []):
                owner_pkg, _, target = used.rpartition(":")
                owner_pkg = owner_pkg or p.name
                other = named.get(owner_pkg)
                if other and target in other.record["cublets"]:
                    link(source, f"code:cublet/{owner_pkg}/{target}", "uses")
                elif other:
                    link(source, f"code:package/{owner_pkg}", "uses")
                else:
                    link(source, outside(owner_pkg, None), "uses")
            for third in c.get("third_party", []):
                ecosystem, _, name3 = third.partition(":")
                if name3 in named:
                    continue
                link(source, outside(name3, ecosystem), "uses")

    for name, ecosystems in unread.items():
        theirs = sorted(e for e in ecosystems if e is not None)
        ours = None in ecosystems or not theirs
        nodes[f"code:package/{name}"] = {
            "id": f"code:package/{name}",
            "kind": "outside",
            "label": name,
            "summary": "Has no cublet record." if ours else f"A {theirs[0]} package outside our control.",
            "tags": [] if ours else ["third-party"],
            "fields": {} if ours else {"ecosystem": theirs[0]},
        }

    out_nodes, out_links = _sorted(nodes, links)
    return {
        "format": 1,
        "layer": LAYER,
        "made": {"by": by, "from": [{"repo": f"{owner}/{p.name}", "commit": p.commit} for p in sorted(packages, key=lambda p: p.name)]},
        "nodes": out_nodes,
        "links": out_links,
    }


def kinds() -> dict:
    """The cublet layer's kinds file, as shipped beside this module."""
    return json.loads(resources.files("cubletgraph").joinpath("kinds.json").read_text(encoding="utf-8"))


def write(data: dict, path: Path) -> None:
    """The same data always gives the same bytes."""
    path.write_text(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
