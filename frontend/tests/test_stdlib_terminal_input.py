"""Single-reader terminal ownership, key decoding and cleanup."""
from pathlib import Path
import os
import signal
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(os.environ.get("AEVIX_TEST_CLI", ROOT / "aevix"))

SOURCE = '''
import "std:terminal" as terminal;
let h = terminal.open_keys();
print h;
if (h <= 0) { exit(0); }
print terminal.open_keys(), file_stdin(), len(input());
print terminal.read_key(h, -1), terminal.read_key(h, 0);
let got: int = 0;
while (got < 5) {
    let k = terminal.read_key(h, 1000);
    if (k >= 0) { print k; got += 1; }
    else if (k != -1) { exit(4); }
}
print terminal.close_keys(h), terminal.read_key(h, 0);
let again = terminal.open_keys();
print again, terminal.close_keys(again);
'''

@pytest.fixture
def compiled_keys(tmp_path):
    (tmp_path / "main.aev").write_text(SOURCE, encoding="utf-8")
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n', encoding="utf-8")
    exe = tmp_path / ("keys.exe" if os.name == "nt" else "keys")
    p = subprocess.run([CLI, "build", "-o", exe], cwd=tmp_path, capture_output=True, timeout=60)
    assert p.returncode == 0, p.stderr
    return exe


def test_key_session_rejects_pipe(compiled_keys):
    p = subprocess.run([compiled_keys], input=b"untouched\n", capture_output=True, timeout=5)
    assert (p.returncode, p.stdout, p.stderr) == (0, b"0\n", b"")


@pytest.mark.skipif(os.name == "nt", reason="POSIX terminal mode")
@pytest.mark.parametrize("interrupt", [False, True])
def test_key_session_on_real_pty(compiled_keys, interrupt):
    import pty
    import select
    import termios
    master, slave = pty.openpty()
    before = termios.tcgetattr(slave)
    p = subprocess.Popen([compiled_keys], stdin=slave, stdout=slave, stderr=slave)
    pending = b""

    def receiving(marker):
        nonlocal pending
        until = time.monotonic() + 8
        while marker not in pending and time.monotonic() < until:
            if select.select([master], [], [], 0.1)[0]:
                pending += os.read(master, 8192)
        assert marker in pending, (pending, marker)
        pending = pending.split(marker, 1)[1]

    try:
        receiving(b"1\r\n-1 0 0\r\n-3 -1\r\n")
        assert not termios.tcgetattr(slave)[3] & termios.ICANON
        if interrupt:
            p.send_signal(signal.SIGINT)
            assert p.wait(timeout=5) == -signal.SIGINT
        else:
            os.write(master, b"w")
            receiving(b"119\r\n")
            os.write(master, b"\x1b[A")
            receiving(b"256\r\n")
            os.write(master, b"\x1b")
            receiving(b"27\r\n")
            os.write(master, "ю".encode())
            receiving(b"209\r\n142\r\n")
            receiving(b"true -2\r\n2 true\r\n")
            assert p.wait(timeout=5) == 0
        after = termios.tcgetattr(slave)
        # Darwin may raise the transient PENDIN bit on re-entering ICANON.
        transient = getattr(termios, "PENDIN", 0x20000000 if sys.platform == "darwin" else 0)
        after[3] &= ~transient
        before[3] &= ~transient
        assert after == before
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=5)
        os.close(slave)
        os.close(master)


TYPED_SOURCE = '''
import "std:terminal" as terminal;

func describe(event: terminal.KeyEvent): string {
    return match (event) {
        case terminal.KeyEvent.Byte(value) => "byte " + to_str(value),
        case terminal.KeyEvent.Arrow(key) => match (key) {
            case terminal.ArrowKey.Up => "up",
            case terminal.ArrowKey.Down => "down",
            case terminal.ArrowKey.Right => "right",
            case terminal.ArrowKey.Left => "left"
        },
        case terminal.KeyEvent.Timeout => "timeout",
        case terminal.KeyEvent.Interrupted => "interrupted",
        case terminal.KeyEvent.End => "end",
        case terminal.KeyEvent.UnknownSequence => "unknown",
        case terminal.KeyEvent.Failed(reason) => match (reason) {
            case terminal.KeyReadError.Closed => "closed",
            case terminal.KeyReadError.InvalidTimeout => "invalid-timeout",
            case terminal.KeyReadError.Unsupported => "unsupported",
            case terminal.KeyReadError.Io => "io"
        }
    };
}

let session = terminal.open_input();
match (session) {
    case Result.Err(reason): {
        print match (reason) {
            case terminal.KeyOpenError.NotTerminal => "not-tty",
            case terminal.KeyOpenError.Busy => "busy",
            case terminal.KeyOpenError.Io => "io"
        };
    }
    case Result.Ok(keys): {
        print describe(terminal.read_event(keys, -1));
        print describe(terminal.read_event(keys, 0));
        print "ready";
        print describe(terminal.read_event(keys, 1000));
        print describe(terminal.read_event(keys, 1000));
        let copy = keys;
        print terminal.close_input(keys);
        print describe(terminal.read_event(copy, 0));
    }
}
'''


@pytest.fixture
def compiled_typed_keys(tmp_path):
    (tmp_path / "main.aev").write_text(TYPED_SOURCE, encoding="utf-8")
    (tmp_path / "aevix.toml").write_text('[build]\nentry = "main.aev"\n', encoding="utf-8")
    exe = tmp_path / ("typed.exe" if os.name == "nt" else "typed")
    build = subprocess.run([CLI, "build", "-o", exe], cwd=tmp_path, capture_output=True, timeout=60)
    assert build.returncode == 0, build.stderr.decode(errors="replace")
    return exe


def test_typed_key_open_classifies_the_pipe(compiled_typed_keys):
    p = subprocess.run([compiled_typed_keys], input=b"untouched\n", capture_output=True, timeout=8)
    assert (p.returncode, p.stdout, p.stderr) == (0, b"not-tty\n", b"")


@pytest.mark.skipif(os.name == "nt", reason="POSIX terminal mode")
def test_typed_key_session_distinguishes_input_and_closed(compiled_typed_keys):
    import pty
    import select
    import termios
    master, slave = pty.openpty()
    before = termios.tcgetattr(slave)
    p = subprocess.Popen([compiled_typed_keys], stdin=slave, stdout=slave, stderr=slave)
    pending = b""

    def receiving(marker):
        nonlocal pending
        until = time.monotonic() + 8
        while marker not in pending and time.monotonic() < until:
            if select.select([master], [], [], 0.1)[0]:
                pending += os.read(master, 8192)
        assert marker in pending, (pending, marker)
        pending = pending.split(marker, 1)[1]

    try:
        receiving(b"invalid-timeout\r\ntimeout\r\nready\r\n")
        os.write(master, b"q\x1b[A")
        receiving(b"byte 113\r\nup\r\ntrue\r\nclosed\r\n")
        assert p.wait(timeout=5) == 0
        after = termios.tcgetattr(slave)
        transient = getattr(termios, "PENDIN", 0x20000000 if sys.platform == "darwin" else 0)
        after[3] &= ~transient
        before[3] &= ~transient
        assert after == before
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=5)
        os.close(slave)
        os.close(master)
