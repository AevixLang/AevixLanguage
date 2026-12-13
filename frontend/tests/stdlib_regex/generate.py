"""Generate executable Aevix fixtures using Python stdlib re as a byte oracle."""
from pathlib import Path
import random
import re

HEAD = r'''
import "std:regex" as regex;

func bytes(values: int[]): string {
    let data = new u8[len(values)];
    let i = 0;
    while (i < len(values)) { data[i] = to_u8(values[i]); i += 1; }
    return string_from_bytes(data, len(data));
}
func check_case(p: string, s: string, want_full: bool, want_contains: bool, number: int) {
    match (regex.regex_full_match(p,s)) {
        case Result.Ok(got): { if (got != want_full) { print(f"full case {number}"); exit(1); } }
        default: { print(f"full error case {number}"); exit(2); }
    }
    match (regex.regex_contains(p,s)) {
        case Result.Ok(got): { if (got != want_contains) { print(f"contains case {number}"); exit(3); } }
        default: { print(f"contains error case {number}"); exit(4); }
    }
}
func check_error(p: string, s: string, want: regex.RegexCode, offset: int) {
    match (regex.regex_full_match(p,s)) {
        case Result.Err(issue): { assert(issue.code == want); assert(issue.offset == offset); }
        default: { exit(5); }
    }
}
func main(): int {
'''

def lit(value):
    return 'bytes([' + ','.join(map(str,value)) + '])' if value else '""'

def boolean(value):
    return str(value).lower()

def generate():
    fixed = [(b'',b''),(b'',b'x'),(b'a+',b'abb'),(b'(ab|cd)+e?',b'abcde'),(b'(a?|b*)*c',b'c'),
             (br'\x00.\xff',b'\x00a\xff'),(br'\x00.\xff',b'\x00\n\xff'),
             (br'\(\[\$\\\)',br'([$\)'),(b'a|bc',b'bc'),(b'^(a|b)$',b'xxb'),
             (b'$',b'a\n'),(b'a$',b'a\n'),(b'.',b'\n'),(b'^$',b''),
             (b'(a*)*b',b'a'*8),(b'a'*256,b'a'*256),(b'('*32+b'a'+b')'*32,b'a')]
    rng = random.Random(180)
    def expr(depth=0):
        branches=[]
        for _ in range(rng.randrange(1,3)):
            branch=[]
            for _ in range(rng.randrange(1,4)):
                if depth < 2 and rng.random() < .25:
                    atom = b'(' + expr(depth+1) + b')'
                else:
                    atom = rng.choice((b'a',b'b',b'.',br'\x00',br'\xFF',br'\n',br'\?',br'\|'))
                branch.append(atom + rng.choice((b'',b'',b'',b'?',b'+',b'*')))
            branches.append(b''.join(branch))
        return b'|'.join(branches)
    cases = fixed + [(expr(),bytes(rng.choice(b'ab\x00\xff\n?|') for _ in range(rng.randrange(14)))) for _ in range(160)]
    lines = [HEAD]
    for i, (p, s) in enumerate(cases,1):
        reference = re.compile(p.replace(b'$',br'\Z') if b'$' in p and br'\$' not in p else p)
        lines.append(f'check_case({lit(p)}, {lit(s)}, {boolean(bool(reference.fullmatch(s)))}, {boolean(bool(reference.search(s)))}, {i});')
    bad = [(b'*a','QuantifierWithoutAtom',0),(b'a**','QuantifierWithoutAtom',2),(b'()?','Unexpected',1),
           (b')','Unexpected',0),(b'a|','Unexpected',2),(b'a||b','Unexpected',2),(b'((ab','UnclosedGroup',1),
           (b'[abc]','Unsupported',0),(b'a{2}','Unsupported',1),(br'\1','InvalidEscape',0),
           (br'\xG1','InvalidEscape',0),(br'\xA','InvalidEscape',0),(b'\\','InvalidEscape',0),
           ('é'.encode(),'NonAsciiPattern',0),(b'('*33+b'a'+b')'*33,'NestingTooDeep',32),
           (b'x'*257,'PatternTooLarge',256)]
    for p, code, offset in bad:
        lines.append(f'check_error({lit(p)}, "", regex.RegexCode.{code}, {offset});')
    lines.extend([r'''
let large = new u8[16385];
let subject = string_from_bytes(large, len(large));
check_error("a", subject, regex.RegexCode.SubjectTooLarge, 16384);
let exact = substr(subject,0,16384);
check_case("(.*)*z",exact,false,false,9001);
check_case("a*$",exact,false,true,9002);
check_case(".",exact,false,true,9003);
print("bounded regex ok");
return 0;
}
exit(main());
'''])
    return '\n'.join(lines)
if __name__ == '__main__':
    Path(__file__).with_name('main.aev').write_text(generate(), encoding='utf-8')
