"""chkdsk: the function starts the program with sudo only when SMART is read; the program judges fake disks."""
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PROGRAM = ROOT / ".local/share/chkdsk/chkdsk"
SHELLS = {"bash": ["bash", "--norc", "-i", "-c"], "zsh": ["zsh", "-f", "-i", "-c"]}

SMARTCTL = r"""#!/bin/bash
dev="${@: -1}"; echo "$dev" >> "$CALLS"
case "$dev" in /dev/sda) rc=${RC_A:-0} ;; /dev/sdb) rc=0 ;; *) echo "Smartctl open device: $dev failed"; exit 2 ;; esac
(( rc & 3 )) && exit $rc
(( rc & 8 )) && word='FAILED!' || word=PASSED
echo "SMART overall-health self-assessment test result: $word"
echo "  5 Reallocated_Sector_Ct   0x0033   100   100   036    Pre-fail  Always       -       0"
exit $rc
"""
LSBLK = r"""#!/bin/bash
dev="${@: -1}"
case "$dev" in /dev/sda|/dev/sdb) ;; /dev/*) echo "lsblk: $dev: not a block device" >&2; exit 32 ;; *) printf 'sda disk\nsdb disk\n'; exit 0 ;; esac
case "$*" in *RO*) echo 0 ;; *NAME*) echo "${dev#/dev/}" ;; *) echo X ;; esac
"""


def fake(folder, name, text):
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(text)
    (folder / name).chmod(0o755)


@pytest.fixture
def check(tmp_path):
    bin = tmp_path / "bin"
    fake(bin, "smartctl", SMARTCTL)
    fake(bin, "lsblk", LSBLK)
    fake(bin, "dmesg", "#!/bin/sh\nexit 0\n")
    fake(bin, "id", "#!/bin/sh\necho 0\n")

    def _check(*args, **env):
        calls = tmp_path / "calls"
        calls.write_text("")
        r = subprocess.run(["bash", str(PROGRAM), *args], capture_output=True, text=True,
                           env={"PATH": f"{bin}:/usr/bin:/bin", "CALLS": str(calls), **env})
        return r.returncode, r.stdout + r.stderr, calls.read_text().split()

    return _check


def test_healthy_disks(check):
    rc, out, calls = check()
    assert rc == 0 and "Overall: OK" in out and calls == ["/dev/sda", "/dev/sdb"]


@pytest.mark.parametrize("args", [["sda", "sdb"], ["/dev/sda", "/dev/sdb"], ["-d", "sda", "-d", "/dev/sdb"]])
def test_named_disks_stay_apart_and_the_worst_one_counts(check, args):
    rc, out, calls = check(*args, RC_A="8")
    assert rc == 2 and "Overall: UNHEALTHY" in out and calls == ["/dev/sda", "/dev/sdb"]


@pytest.mark.parametrize("args", [["sdz"], ["--no-smart", "sdz"]])
def test_missing_disk_is_never_ok(check, args):
    rc, out, _ = check(*args)
    assert rc == 1 and "OK" not in out


@pytest.mark.parametrize("code, want", [("2", 1), ("4", 1), ("8", 2), ("16", 1), ("32", 1), ("64", 1), ("128", 1)])
def test_smartctl_exit_codes(check, code, want):
    rc, out, _ = check("sda", RC_A=code)
    assert rc == want, out


def test_json(check):
    rc, out, _ = check("--json", "sda", "sdz", RC_A="8")
    data = json.loads(out)
    assert rc == 2 and data["overall"] == "unhealthy" and [d["status"] for d in data["disks"]] == ["unhealthy", "warning"]


@pytest.mark.parametrize("shell", sorted(SHELLS))
def test_function_uses_sudo_only_for_smart_and_returns_the_result(shell, tmp_path):
    fake(tmp_path / "bin", "sudo", '#!/bin/sh\necho "SUDO"\nexec "$@"\n')
    prog = tmp_path / ".local/share/chkdsk/chkdsk"
    prog.parent.mkdir(parents=True)
    source = f"source {ROOT}/.config/bash.d/functions/chkdsk.sh"
    load = source if shell == "bash" else f'emulate sh -c "{source}"'   # as .zshrc does it

    def run(line):
        r = subprocess.run(SHELLS[shell] + [f"{load}; {line}; echo RC=$?"], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env={"HOME": str(tmp_path), "PATH": f"{tmp_path}/bin:/usr/bin:/bin"})
        return r.stdout + r.stderr

    assert "RC=127" in run("chkdsk")
    prog.write_text('echo "ARGS=$*"; exit 2\n')
    assert "SUDO\nARGS=sda /dev/sdd\nRC=2" in run("chkdsk sda /dev/sdd")
    out = run("chkdsk --no-smart sda")
    assert "ARGS=--no-smart sda\nRC=2" in out and "SUDO" not in out
    assert "SUDO" not in run("chkdsk --help")
