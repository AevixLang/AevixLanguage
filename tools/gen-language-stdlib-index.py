#!/usr/bin/env python3
"""Regenerate a documented stdlib signature inventory from an exact ref."""

import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TYPE_PARAMETER = r"[A-Za-z_]\w*(?:\s*:\s*[A-Za-z_]\w*)?"
PARAMETERS = rf"(?:<\s*{TYPE_PARAMETER}(?:\s*,\s*{TYPE_PARAMETER})*\s*>)?"
FUNCTION = re.compile(r"^(?:pub\s+)?func\s+([A-Za-z_]\w*)" + PARAMETERS +
                      r"\s*\([^\n]*?\)(?:\s*:\s*[^\n{]+)?\s*(?=\{)")
TYPE = re.compile(r"^(?:pub\s+)?(?:struct|enum)\s+([A-Za-z_]\w*)(" + PARAMETERS + r")")


def logical_declarations(source, path):
    """Fold continued function signatures while leaving type/import declarations intact."""
    pending = []
    for line in source.splitlines():
        if pending or line.startswith(("func ", "pub func ")):
            piece = line.split("//", 1)[0].strip()
            pending.append(piece)
            if "{" in piece:
                yield " ".join(part for part in pending if part)
                pending = []
            continue
        yield line
    if pending:
        raise ValueError(f"{path}: function signature ended before its body: {pending[0]}")


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True)


def filtered_declarations(source, path, public_api):
    lines = list(logical_declarations(source, path))
    strict = public_api and any(
        line.startswith(("pub func ", "pub struct ", "pub enum ")) for line in lines
    )
    return (line for line in lines if not strict or line.startswith(("pub ", "import ")))


def inventory(version, ref, released, public_api=False):
    commit = git("rev-parse", f"{ref}^{{commit}}").strip()
    paths = sorted(
        p for p in git("ls-tree", "-r", "--name-only", commit, "stdlib").splitlines()
        if p.endswith(".aev")
    )
    if not paths:
        raise ValueError(f"{ref} has no stdlib sources")
    source_id = git("rev-parse", f"{commit}:stdlib").strip() if public_api else commit
    lines = [
        f"# Standard library signatures in {version}", "",
        "[Back to the reference](README.md) · [Library contracts and builtins](stdlib.md)", "",
        f"Source tree: `{source_id}`.", "",
        "This index records the module's non-underscore source declarations.",
        "It does not grant foreign ABI or layout guarantees. Leading-underscore",
        "helpers are implementation details and are omitted. Builtins do not",
        "belong to any of these modules; see the library contract chapter for them.",
        "",
    ]
    if public_api:
        lines[2] += " · [Русский](api-index.ru.md)"
        lines[6:10] = [
            "The source identity is the Git tree for the exact stdlib, independent of docs-only changes.",
            "Modules with explicit exports list only `pub` declarations; modules without",
            "`pub` show their legacy declarations. Check module contracts for support and",
            "limits. Builtins and the foreign ABI are outside this index.",
        ]
    total = 0
    for path in paths:
        stem = Path(path).stem
        module = "std:" if stem == "lib" else f"std:{stem}"
        repo = "AevixLanguage" if tuple(map(int, version.split("."))) >= (0, 16, 0) else "Aevix"
        link = f"https://github.com/AevixLang/{repo}/blob/v{version}/{path}" if released else f"../../../{path}"
        lines += [f"## `{module}`", "", f"[Module source]({link})", ""]
        types = []
        functions = []
        imports = []
        for line in filtered_declarations(git("show", f"{commit}:{path}"), path, public_api):
            if line.startswith("import "):
                imports.append(line.strip())
            if line.startswith(("func ", "pub func ")):
                fn = FUNCTION.match(line)
                if fn is None:
                    raise ValueError(f"{path}: unrecognized function signature: {line}")
                if public_api or not fn[1].startswith("_"):
                    functions.append(fn[0].strip())
            typ = TYPE.match(line)
            if typ and (public_api or not typ[1].startswith("_")):
                types.append(typ[1] + typ[2])
        if types:
            lines += ["Declared types: " + ", ".join(f"`{t}`" for t in types) + ".", ""]
        if module == "std:" and imports:
            lines += ["Convenience imports:", "", "```aev", *imports, "```", ""]
        if functions:
            total += len(functions)
            lines += ["```aev", *functions, "```", ""]
    lines += [f"Indexed {total} function declarations in {len(paths)} module files.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", required=True, help="edition, e.g. 0.13.0")
    parser.add_argument("--ref", required=True, help="source tag or exact commit")
    parser.add_argument("--released", action="store_true", help="use links pinned to the edition's tag")
    parser.add_argument("--public-api", action="store_true", help="use explicit module exports and pin the stdlib tree")
    parser.add_argument("--repo", type=Path, help="override source repository (for docs-only previews)")
    args = parser.parse_args()
    if args.repo:
        global ROOT
        ROOT = args.repo.resolve()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", args.edition):
        parser.error("invalid edition")
    if args.released and args.ref != f"v{args.edition}":
        parser.error("released inventory must be based on the exact edition tag")
    print(inventory(args.edition, args.ref, args.released, args.public_api), end="")


if __name__ == "__main__":
    main()
