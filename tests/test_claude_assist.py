import os
import stat

import numpy as np
import pytest

from figstudio import claude_assist as A


def test_extract_code():
    assert A.extract_code("Sure!\n```python\nx = 1\n```\nbye") == "x = 1"
    assert A.extract_code("```py\ny=2\n```") == "y=2"
    assert A.extract_code("```\nz=3\n```") == "z=3"
    assert A.extract_code("  plain = 1  \n") == "plain = 1"


def test_data_preview(tmp_path):
    csv = tmp_path / "d.csv"
    csv.write_text("\n".join(f"{i},{i*i}" for i in range(20)))
    s = A.data_preview(str(csv), max_lines=3)
    assert s.splitlines() == ["File: d.csv", "0,0", "1,1", "2,4"]
    npy = tmp_path / "a.npy"
    np.save(npy, np.zeros((3, 4)))
    assert "shape (3, 4)" in A.data_preview(str(npy))
    b = tmp_path / "x.bin"
    b.write_bytes(b"1234")
    assert A.data_preview(str(b)) == "File: x.bin (binary, 4 bytes)"
    assert A.data_preview("/no/file.csv") == "File not found: /no/file.csv"


def test_build_prompt():
    p = A.build_prompt("plot y vs x", "old = 1", 70, 50, "Word: Arial", [], error="ValueError: bad",
                       preview_png="/tmp/p.png")
    for s in ["plot y vs x", "old = 1", "70", "50", "ValueError: bad", "/tmp/p.png", "```python"]:
        assert s in p
    assert "savefig" in p and "show" in p


def fake_claude(tmp_path, body):
    f = tmp_path / "claude"
    f.write_text("#!/bin/sh\n" + body)
    f.chmod(f.stat().st_mode | stat.S_IEXEC)
    return str(f)


def test_ask_claude_success(tmp_path):
    c = fake_claude(tmp_path, 'echo "$@" > "%s/args"\ncat > "%s/stdin"\nprintf "Here\\n\\140\\140\\140python\\nx=1\\n\\140\\140\\140\\n"\n' % (tmp_path, tmp_path))
    assert A.ask_claude("hello", claude=c) == "x=1"
    args = (tmp_path / "args").read_text()
    assert (tmp_path / "stdin").read_text() == "hello"
    assert "-p" in args and "--tools Read" in args and "--no-session-persistence" in args


def test_ask_claude_errors(tmp_path):
    with pytest.raises(RuntimeError, match="not found"):
        A.ask_claude("x", claude=str(tmp_path / "none"))
    bad = fake_claude(tmp_path, 'echo "boom happened" >&2\nexit 3\n')
    with pytest.raises(RuntimeError, match="Claude Code failed: boom happened"):
        A.ask_claude("x", claude=bad)
    slow = fake_claude(tmp_path, "sleep 10\n")
    with pytest.raises(RuntimeError, match="did not answer within"):
        A.ask_claude("x", claude=slow, timeout=1)


def test_find_claude():
    c = A.find_claude()
    assert c is None or os.path.exists(c)
