"""functions/ai-vault.sh: claude, grok and gemini unlock the vault (if locked and on a terminal) before running the real program."""
import os
import pathlib
import pty
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
FUNC = ROOT / ".config" / "bash.d" / "functions" / "ai-vault.sh"
NAMES = ["claude", "grok", "gemini"]
SHELLS = [
    pytest.param(["bash", "-c"], id="bash"),
    pytest.param(["zsh", "--emulate", "sh", "-c"], id="zsh-sh"),
]
def msg(name):
    return f'{name}: vault is still locked; "command {name}" starts {name} without it'

VAULT = """#!/bin/sh
echo "vault $*" >> "$LOG"
case "$1" in
  status) echo "unlocked, 5 entries"; exit "${STUB_STATUS:-0}" ;;
  unlock) exit "${STUB_UNLOCK:-0}" ;;
esac
exit 9
"""
PROG = """#!/bin/sh
printf '%s' "$(basename "$0")" >> "$LOG"
for a in "$@"; do printf ' [%s]' "$a" >> "$LOG"; done
echo >> "$LOG"
echo "real $(basename "$0") ran"
exit "${STUB_CLAUDE_RC:-0}"
"""


def stubs(tmp_path, with_vault=True):
    d = tmp_path / "bin"
    d.mkdir()
    for n in NAMES:
        (d / n).write_text(PROG)
        (d / n).chmod(0o755)
    if with_vault:
        (d / "vault").write_text(VAULT)
        (d / "vault").chmod(0o755)
    return d


def run(shell, tmp_path, call, tty=True, with_vault=True, **extra):
    d = stubs(tmp_path, with_vault)
    log = tmp_path / "log"
    log.write_text("")
    env = {"PATH": f"{d}:/usr/bin:/bin", "HOME": str(tmp_path), "LOG": str(log), "TERM": "dumb"}
    env.update({k: str(v) for k, v in extra.items()})
    script = f'. "{FUNC}"; {call}; echo "rc=$?"'
    if tty:
        master, slave = pty.openpty()
        p = subprocess.run(shell + [script], stdin=slave, capture_output=True, text=True, env=env, timeout=30)
        os.close(slave); os.close(master)
    else:
        p = subprocess.run(shell + [script], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env, timeout=30)
    return p, log.read_text().splitlines()


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("shell", SHELLS)
def test_sourcing_prints_nothing_and_defines_a_function(shell, name, tmp_path):
    # Sourcing the file must be silent and must define each name as a shell function.
    p, _ = run(shell, tmp_path, f'type {name} | head -1 | grep -q function && echo isfunc', tty=False)
    assert p.stdout.splitlines() == ["isfunc", "rc=0"], p.stdout + p.stderr
    assert p.stderr == ""


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("shell", SHELLS)
def test_unlocked_runs_real_program_with_exact_args(shell, name, tmp_path):
    # R1/R4: unlocked (status 0) -> no unlock; real program gets every argument exactly.
    p, log = run(shell, tmp_path, f'{name} "a b" "" c', STUB_STATUS=0)
    assert log == ["vault status", f"{name} [a b] [] [c]"], log
    assert f"real {name} ran" in p.stdout and "rc=0" in p.stdout


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("shell", SHELLS)
def test_exit_code_of_real_program_is_returned(shell, name, tmp_path):
    # R2: the function returns the real program's exit code.
    p, _ = run(shell, tmp_path, name, STUB_STATUS=0, STUB_CLAUDE_RC=7)
    assert "rc=7" in p.stdout


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("shell", SHELLS)
def test_locked_on_terminal_unlocks_first(shell, name, tmp_path):
    # R4/R6: status 3 on a terminal -> vault unlock, then the real program.
    p, log = run(shell, tmp_path, f"{name} -c", STUB_STATUS=3, STUB_UNLOCK=0)
    assert log == ["vault status", "vault unlock", f"{name} [-c]"], log
    assert "rc=0" in p.stdout


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("shell", SHELLS)
def test_failed_unlock_stops_with_message(shell, name, tmp_path):
    # R5: unlock fails -> real program never runs, one exact line on stderr, return 1.
    p, log = run(shell, tmp_path, name, STUB_STATUS=3, STUB_UNLOCK=1)
    assert log == ["vault status", "vault unlock"], log
    assert p.stderr.strip() == msg(name)
    assert "rc=1" in p.stdout and f"real {name} ran" not in p.stdout


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("shell", SHELLS)
def test_not_a_terminal_skips_vault(shell, name, tmp_path):
    # R3: stdin is not a terminal -> no vault calls at all, even when locked.
    p, log = run(shell, tmp_path, f"{name} -p hi", tty=False, STUB_STATUS=3)
    assert log == [f"{name} [-p] [hi]"], log
    assert "rc=0" in p.stdout


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("shell", SHELLS)
def test_no_vault_program_just_runs(shell, name, tmp_path):
    # R3: no vault on PATH -> the real program runs normally.
    p, log = run(shell, tmp_path, f"{name} x", with_vault=False, STUB_CLAUDE_RC=4)
    assert log == [f"{name} [x]"], log
    assert "rc=4" in p.stdout and p.stderr == ""


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("shell", SHELLS)
def test_status_error_does_not_unlock(shell, name, tmp_path):
    # R4: status 1 (not set up / error) -> no unlock, real program runs; status output hidden.
    p, log = run(shell, tmp_path, name, STUB_STATUS=1)
    assert log == ["vault status", name], log
    assert "unlocked, 5 entries" not in p.stdout + p.stderr


def test_each_function_runs_its_own_program(tmp_path):
    # R1: claude runs claude, grok runs grok, gemini runs gemini (no mix-ups), in one shell.
    p, log = run(["bash", "-c"], tmp_path, "claude 1; grok 2; gemini 3", STUB_STATUS=0)
    assert log == ["vault status", "claude [1]", "vault status", "grok [2]", "vault status", "gemini [3]"], log
