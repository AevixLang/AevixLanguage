"""Generate deterministic Aevix assertions from Python's independent oracles."""
from pathlib import Path
import random
import sys

HEADER = r'''
import "std:text" as txt;
import "std:utf8" as uni;

func b(values: int[]): string {
    if (len(values) == 0) { return ""; }
    let bytes = new u8[len(values)];
    let i = 0;
    while (i < len(values)) { bytes[i] = to_u8(values[i]); i += 1; }
    return string_from_bytes(bytes, len(values));
}

func split_case(data: string, delim: string, max_splits: int, want: string[]) {
    let result = txt.split_literal(data, delim, max_splits);
    match (result) {
        case Result.Ok(parts): {
            assert(len(parts) == len(want));
            let i = 0;
            while (i < len(parts)) { assert(parts[i] == want[i]); i += 1; }
            match (txt.join_bounded(parts, delim)) {
                case Result.Ok(joined): { assert(joined == data); }
                default: { exit(11); }
            }
        }
        default: { exit(10); }
    }
}

func replace_case(data: string, needle: string, replacement: string, count: int, want: string) {
    match (txt.replace_literal(data, needle, replacement, count)) {
        case Result.Ok(observed): { assert(observed == want); }
        default: { exit(12); }
    }
}

func utf8_case(data: string, first: int, end: int, want_slice: string, want_reverse: string) {
    match (uni.utf8_slice(data, first, end)) {
        case Result.Ok(value): { assert(value == want_slice); }
        default: { exit(13); }
    }
    match (uni.utf8_reverse_scalars(data)) {
        case Result.Ok(value): { assert(value == want_reverse); }
        default: { exit(14); }
    }
}
'''

BOUNDARIES = r'''
assert(txt.index_of("x", "x") == 0);
let baseline_utf8 = uni.utf8_validate("aé");
assert(baseline_utf8.count == 2);
match (txt.split_literal("a", "", 0)) {
    case Result.Err(problem): { assert(problem == txt.TextCode.EmptyDelimiter); }
    default: { exit(20); }
}
match (txt.split_literal("a", ",", -1)) {
    case Result.Err(problem): { assert(problem == txt.TextCode.InvalidLimit); }
    default: { exit(21); }
}
match (txt.split_literal("a", ",", txt.text_max_parts())) {
    case Result.Err(problem): { assert(problem == txt.TextCode.InvalidLimit); }
    default: { exit(22); }
}
let none: string[] = [];
match (txt.join_bounded(none, ",")) {
    case Result.Ok(text): { assert(text == ""); }
    default: { exit(23); }
}
let too_many = new string[txt.text_max_parts() + 1];
match (txt.join_bounded(too_many, "")) {
    case Result.Err(problem): { assert(problem == txt.TextCode.TooManyParts); }
    default: { exit(24); }
}
let padded = new u8[txt.text_max_bytes() + 1];
let giant = string_from_bytes(padded, len(padded));
match (txt.split_literal(giant, ",", 1)) {
    case Result.Err(problem): { assert(problem == txt.TextCode.InputTooLarge); }
    default: { exit(25); }
}
let exact = substr(giant, 0, txt.text_max_bytes());
match (txt.replace_literal("xx", "x", exact, 2)) {
    case Result.Err(problem): { assert(problem == txt.TextCode.OutputTooLarge); }
    default: { exit(26); }
}
let joined_parts: string[] = [exact, "x"];
match (txt.join_bounded(joined_parts, "")) {
    case Result.Err(problem): { assert(problem == txt.TextCode.OutputTooLarge); }
    default: { exit(27); }
}
match (uni.utf8_slice("é", 0, 2)) {
    case Result.Err(issue): { assert(issue.code == uni.Utf8Code.InvalidRange); assert(issue.position == 2); }
    default: { exit(28); }
}
match (uni.utf8_slice(b([97, 255]), 0, 1)) {
    case Result.Err(issue): { assert(issue.code == uni.Utf8Code.Malformed); assert(issue.position == 1); }
    default: { exit(29); }
}
match (uni.utf8_reverse_scalars(b([65, 226, 130]))) {
    case Result.Err(issue): { assert(issue.code == uni.Utf8Code.Malformed); assert(issue.position == 1); }
    default: { exit(30); }
}
match (uni.utf8_reverse_scalars(giant)) {
    case Result.Err(issue): { assert(issue.code == uni.Utf8Code.InputTooLarge); assert(issue.position == 1048576); }
    default: { exit(31); }
}
print "text baseline ok";
'''


def literal(data):
    return "b([" + ", ".join(map(str, data)) + "])" if data else '""'


def generate():
    lines = [HEADER]
    cases = [
        (b"", b"aa", b"x", 8), (b"::::", b"::", b"#", 4),
        (b"aaaaa", b"aa", b"a", 9), (b"aaaaabaaaab", b"aaaab", b"", 3),
        (b"a\x00b\xffa\x00", b"a\x00", b"\xff\x00", 3),
        (b"\xff\x00", b"\x00", b"\x00", 0), (b",a,b,,", b",", b":", 1),
    ]
    rng = random.Random(180)
    alphabet = (0, 65, 66, 255)
    def randbytes(n):
        return bytes(rng.choice(alphabet) for _ in range(n))
    cases.extend((randbytes(rng.randrange(24)), randbytes(rng.randrange(1, 4)),
                  randbytes(rng.randrange(5)), rng.randrange(8)) for _ in range(24))
    for src, delim, replacement, count in cases:
        fields = "[" + ", ".join(literal(x) for x in src.split(delim, count)) + "]"
        lines.append(f"split_case({literal(src)}, {literal(delim)}, {count}, {fields});")
        lines.append(f"replace_case({literal(src)}, {literal(delim)}, {literal(replacement)}, "
                     f"{count}, {literal(src.replace(delim, replacement, count))});")
    for value, first, end in [("", 0, 0), ("A\0я🙂", 1, 3), ("e\u0301👩\u200d💻", 1, 4),
                               ("\U0010ffffa", 2, 2), ("abc", 0, 3)]:
        lines.append(f"utf8_case({literal(value.encode())}, {first}, {end}, "
                     f"{literal(value[first:end].encode())}, {literal(value[::-1].encode())});")
    lines.append(BOUNDARIES)
    return "\n".join(lines)


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(generate(), encoding="utf-8")
