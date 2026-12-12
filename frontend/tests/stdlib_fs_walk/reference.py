"""Independent callable oracle: OS directory metadata and small regex segments."""
import os
from pathlib import Path
import re
from functools import lru_cache


def walk(root, depth):
    def descend(directory, relative, remaining):
        if not remaining:
            return []
        items = []
        with os.scandir(directory) as children:
            for entry in children:
                name = relative / entry.name
                items.append(str(name))
                if entry.is_dir(follow_symlinks=False):
                    items.extend(descend(entry.path, name, remaining - 1))
        return items

    return sorted(descend(root, Path(), depth), key=os.fsencode)


def matches(pattern, name):
    parts = os.fsencode(pattern).split(b"/")
    names = os.fsencode(name).split(b"/")

    def expression(part):
        units = []
        at = 0
        while at < len(part):
            token = part[at:at + 1]
            if token == b"\\":
                at += 1
                units.append(re.escape(part[at:at + 1]))
            elif token == b"*":
                units.append(b".*")
            elif token == b"?":
                units.append(b".")
            else:
                units.append(re.escape(token))
            at += 1
        return re.compile(b"".join(units), re.DOTALL)

    segments = [None if part == b"**" else expression(part) for part in parts]

    @lru_cache(maxsize=None)
    def consume(i, j):
        if i == len(segments):
            return j == len(names)
        expr = segments[i]
        if expr is None:
            return consume(i + 1, j) or (j < len(names) and consume(i, j + 1))
        return (j < len(names) and expr.fullmatch(names[j]) is not None
                and consume(i + 1, j + 1))

    return consume(0, 0)
