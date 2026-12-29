"""The cublet layer's graph file, in pgraph's format 1.

Nodes, each id starting with ``code:``:

- ``code:package/<name>``: a package with a record; one that a record names
  but which has none is ``outside`` (third-party ones are tagged so);
- ``code:cublet/<package>/<cublet>``, inside its package;
- ``code:function/<package>/<cublet>#<Qualified.name>``, inside its cublet,
  tagged ``uncovered`` when pubtest's links say no test ran it;
- ``code:rule/<package>/<rule id>``, inside the cublet that names it.

Links: ``uses`` from a cublet to each cublet its record uses (to the
package, when that package has no record), and ``test`` from a rule to each
function its scenarios ran, weighted by how many did.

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


def build(packages: list[read.Package], owner: str, by: str) -> dict:
    """The graph file for these packages' checkouts."""
    nodes: dict[str, dict] = {}
    links: dict[tuple[str, str, str], int] = {}
    named = {p.name: p for p in packages}

    def link(source: str, target: str, kind: str, weight: int = 1) -> None:
        links[(source, target, kind)] = links.get((source, target, kind), 0) + weight

    def outside(name: str, ecosystem: str | None) -> str:
        key = f"code:package/{name}"
        if key not in nodes:
            nodes[key] = {
                "id": key,
                "kind": "outside",
                "label": name,
                "summary": "Has no cublet record." if ecosystem is None else f"A {ecosystem} package outside our control.",
                "tags": [] if ecosystem is None else ["third-party"],
                "fields": {} if ecosystem is None else {"ecosystem": ecosystem},
            }
        return key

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
            nodes[cid] = {"id": cid, "kind": "cublet", "label": name, "parent": pkg, "summary": read.summary(path), "fields": fields}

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

    for p in packages:
        for name, c in p.record["cublets"].items():
            source = f"code:cublet/{p.name}/{name}"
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
