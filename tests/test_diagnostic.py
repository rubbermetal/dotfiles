"""diagnostic: one line for each section, the worst status counts; checked against a faked machine."""
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PROGRAM = Path(os.environ.get("DIAG_PROGRAM", ROOT / ".local/share/diagnostic/diagnostic"))
SHELLS = {"bash": ["bash", "--norc", "-i", "-c"], "zsh": ["zsh", "-f", "-i", "-c"]}
TOOLS = "bash sh cat sed awk grep head tail sort uniq cut tr wc dirname basename env seq rm mktemp id tac paste date expr".split()
DF = "Filesystem Type 1024-blocks Used Available Capacity Mounted on\n/dev/sdb3 btrfs 100 17 83 17% /\n"
OK_DISKS = 'echo "=== sda ==="; echo "  PASSED SMART overall health"; echo "  status: OK"; exit 0'


class Machine:
    def __init__(self, home):
        self.home, self.bin, self.root = home, home / "bin", home / "root"
        self.bin.mkdir()
        for tool in TOOLS:
            real = next((p for p in (f"/usr/bin/{tool}", f"/bin/{tool}") if Path(p).exists()), None)
            if real:
                (self.bin / tool).symlink_to(real)
        self.tool("uname", 'case "$1" in -n) echo testbox ;; -r) echo 6.1.2 ;; *) echo Linux ;; esac')
        self.tool("uptime", "echo up 2 days")
        self.tool("sudo", 'echo "$*" >> "$HOME/sudo.log"; exec "$@"')
        self.tool("df", f"cat <<'E'\n{DF}E")
        self.tool("systemctl", "exit 0")
        self.tool("journalctl", "exit 0")
        self.tool("ip", "echo default via 192.168.0.1 dev eth0")
        self.tool("ping", "exit 0")
        self.tool("getent", "echo 1.2.3.4 example.com")
        self.file("proc/meminfo", "MemTotal:       1000 kB\nMemFree:         100 kB\nMemAvailable:    800 kB\n")
        self.temp(0, "coretemp", 1, 40000, "Core 0", 100000)
        self.disks(OK_DISKS)

    def tool(self, name, body):
        (self.bin / name).write_text(f"#!/bin/bash\n{body}\n")
        (self.bin / name).chmod(0o755)

    def file(self, path, text):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text)

    def temp(self, hwmon, name, n, value, label=None, crit=None):
        base = f"sys/class/hwmon/hwmon{hwmon}"
        self.file(f"{base}/name", name + "\n")
        self.file(f"{base}/temp{n}_input", f"{value}\n")
        if label:
            self.file(f"{base}/temp{n}_label", label + "\n")
        if crit is not None:
            self.file(f"{base}/temp{n}_crit", f"{crit}\n")

    def disks(self, body):
        prog = self.home / ".local/share/chkdsk/chkdsk"
        prog.parent.mkdir(parents=True, exist_ok=True)
        prog.write_text(body + "\n")

    def run(self, *args):
        r = subprocess.run(["bash", str(PROGRAM), *args], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env={"HOME": str(self.home), "PATH": str(self.bin), "DIAG_ROOT": str(self.root)})
        return r.returncode, r.stdout + r.stderr


@pytest.fixture
def box(tmp_path):
    return Machine(tmp_path)


def line(out, name):
    """The section line, with runs of spaces as one space."""
    return next((" ".join(l.split()) for l in out.splitlines() if l.startswith(name + " ")), f"no line for {name} in:\n{out}")


def test_healthy_machine(box):
    rc, out = box.run()
    assert out.splitlines()[0] == "diagnostic: testbox, Linux 6.1.2, up 2 days"
    assert [line(out, n) for n in ("Disks", "Disk space", "Memory", "Temperatures", "Services", "Kernel", "Network")] == [
        "Disks OK", "Disk space OK fullest / 17%", "Memory OK 80% available", "Temperatures OK highest 40 C", "Services OK none failed",
        "Kernel OK no errors in the last 24 hours", "Network OK internet and DNS work"]
    assert out.splitlines()[-1] == "Overall: OK" and rc == 0
    assert "\033" not in out, "no colors when the output is not a terminal"


def test_disks_show_only_what_is_wrong(box):
    box.disks('printf "=== sda ===\\n  size:   1T\\n  PASSED SMART overall health\\n  status: OK\\n\\n=== sdd ===\\n  size: 1T\\n  warning attribute ID 187 raw=3\\n'
              '  status: WARNING\\n\\nOverall: WARNING\\n"; exit 1')
    rc, out = box.run()
    assert rc == 1 and line(out, "Disks") == "Disks WARNING" and "\n    sdd: attribute ID 187 raw=3\n" in out
    assert "sda:" not in out and "size" not in out and out.splitlines()[-1] == "Overall: WARNING"
    assert "chkdsk/chkdsk" in (box.home / "sudo.log").read_text(), "SMART needs sudo"


def test_disks_critical_and_not_run(box):
    box.disks('printf "=== sda ===\\n  FAILED SMART overall health\\n  CRITICAL the disk is FAILING\\n"; exit 2')
    rc, out = box.run()
    assert rc == 2 and line(out, "Disks") == "Disks CRITICAL" and "    sda: FAILED SMART overall health\n    sda: CRITICAL the disk is FAILING\n" in out
    box.disks("exit 127")
    rc, out = box.run()
    assert rc == 1 and "    chkdsk did not run (exit code 127)\n" in out


def test_no_smart_needs_no_sudo(box):
    box.disks('[ "$1" = --no-smart ] && exit 0; exit 2')
    rc, _ = box.run("--no-smart")
    assert rc == 0 and not (box.home / "sudo.log").exists()


def test_disk_space(box):
    box.tool("df", "cat <<'E'\n" + DF + "/dev/sdb3 btrfs 100 17 83 17% /home\n/dev/sda1 ext4 100 93 7 93% /mnt/my data\nE")
    rc, out = box.run()
    assert rc == 1 and line(out, "Disk space") == "Disk space WARNING fullest /mnt/my data 93%" and "    /mnt/my data is 93% full\n" in out
    box.tool("df", "cat <<'E'\n" + DF + "/dev/sda1 ext4 100 95 5 95% /a\n/dev/sdc1 ext4 100 90 10 90% /b\nE")
    rc, out = box.run()
    assert rc == 2 and line(out, "Disk space") == "Disk space CRITICAL fullest /a 95%" and "/b is 90% full" in out, "a later warning must not hide the critical one"


@pytest.mark.parametrize("available, status, rc", [(100, "OK", 0), (99, "WARNING", 1), (49, "CRITICAL", 2)])
def test_memory(box, available, status, rc):
    box.file("proc/meminfo", f"MemTotal: 1000 kB\nMemAvailable: {available} kB\n")
    got, out = box.run()
    assert got == rc and line(out, "Memory") == f"Memory {status} {available // 10}% available"


def test_temperatures(box):
    box.temp(0, "coretemp", 2, 91000, "Core 1", 100000)
    box.temp(1, "acpitz", 1, 0)
    rc, out = box.run()
    assert rc == 1 and line(out, "Temperatures") == "Temperatures WARNING highest 91 C" and "    coretemp Core 1 is 91 C\n" in out and "Core 0 is" not in out
    box.temp(1, "nvme", 1, 85000, None, 85000)
    rc, out = box.run()
    assert rc == 2 and "    nvme is 85 C\n" in out, "its own limit counts, also without a label"


def test_gpu_temperature(box):
    box.tool("nvidia-smi", 'echo "NVIDIA GeForce GTX 1660 SUPER, 51"; echo "NVIDIA GeForce GTX 1660 SUPER, 86"')
    rc, out = box.run()
    assert rc == 1 and "    NVIDIA GeForce GTX 1660 SUPER is 86 C\n" in out and line(out, "Temperatures") == "Temperatures WARNING highest 86 C"


def test_services(box):
    box.tool("systemctl", 'case "$*" in *--user*) echo "sync.service loaded failed failed Sync" ;; *) echo "cron.service loaded failed failed Cron" ;; esac')
    rc, out = box.run()
    assert rc == 1 and line(out, "Services") == "Services WARNING 2 failed" and "    cron.service failed\n    sync.service failed (user)\n" in out


def test_kernel(box):
    box.tool("journalctl", "echo; echo a; echo b; echo b; echo c; echo d; echo e; printf 'f%.0s' {1..300}; echo")
    rc, out = box.run()
    assert rc == 1 and line(out, "Kernel") == "Kernel WARNING 7 errors in the last 24 hours"
    assert "    b\n    c\n    d\n    e\n    " + "f" * 150 + "\n" in out and "\n    a\n" not in out


@pytest.mark.parametrize("tool, body, rc, want", [("ip", "exit 0", 2, "CRITICAL no default route"), ("ping", "exit 1", 2, "CRITICAL no internet"),
                                                  ("getent", "exit 2", 1, "WARNING names are not found (DNS)")])
def test_network(box, tool, body, rc, want):
    box.tool(tool, body)
    got, out = box.run()
    assert got == rc and line(out, "Network") == f"Network {want}"


def test_missing_programs_are_not_errors(box):
    for tool in ("systemctl", "journalctl", "ping"):
        (box.bin / tool).unlink()
    (box.home / ".local/share/chkdsk/chkdsk").unlink()
    (box.root / "sys/class/hwmon/hwmon0/temp1_input").unlink()
    rc, out = box.run()
    assert rc == 0 and line(out, "Services") == "Services OK not checked: systemctl not installed" and line(out, "Disks") == "Disks OK not checked: chkdsk not installed"
    assert line(out, "Temperatures") == "Temperatures OK not checked: no sensors" and line(out, "Network") == "Network OK not checked: ping not installed"


def test_options(box):
    rc, out = box.run("--help")
    assert rc == 0 and "--no-smart" in out and "Overall" not in out
    rc, out = box.run("--nope")
    assert rc == 3 and "unknown option '--nope'" in out


@pytest.mark.parametrize("shell", sorted(SHELLS))
def test_function_starts_the_program(shell, tmp_path):
    source = f"source {ROOT}/.config/bash.d/functions/diagnostic.sh"
    load = source if shell == "bash" else f'emulate sh -c "{source}"'   # as .zshrc does it

    def run():
        r = subprocess.run(SHELLS[shell] + [f"{load}; diagnostic --no-smart; echo RC=$?"], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"})
        return r.stdout + r.stderr

    assert "RC=127" in run()
    prog = tmp_path / ".local/share/diagnostic/diagnostic"
    prog.parent.mkdir(parents=True)
    prog.write_text('echo "ARGS=$*"; exit 2\n')
    assert "ARGS=--no-smart\nRC=2" in run()
