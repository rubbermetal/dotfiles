"""Tests for .local/bin/picom-vt-watch. Run: python3 -m pytest -q tests/test_picom_vt_watch.py"""
import fcntl
import os
import pty
import subprocess
import termios
import time

import pytest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", ".local", "bin", "picom-vt-watch")
STEP = 0.1  # PVW_INTERVAL in the tests


class Watch:
    """Runs the script with stand-in commands that write to a log instead of touching the real picom."""

    def __init__(self, tmp, start_on="tty1", running=True, vt="tty1", ctty=False):
        self.tmp = tmp
        self.active = tmp / "active"
        self.log = tmp / "log"
        self.log.write_text("")
        self.set(start_on)
        self.parent = subprocess.Popen(["sleep", "60"])
        env = dict(os.environ)
        env.update({
            "PVW_ACTIVE": str(self.active), "PVW_INTERVAL": str(STEP), "PVW_SETTLE": "0",
            "PVW_RUNNING": "true" if running else "false",
            "PVW_STOP": f"echo stop >> {self.log}", "PVW_START": f"echo start >> {self.log}",
            "PVW_PARENT": str(self.parent.pid),
        })
        env.pop("PVW_VT", None)
        if vt is not None:
            env["PVW_VT"] = vt
        # ctty=True: the script runs in its own session with a pseudo-terminal as its controlling
        # terminal (like the desktop's tty2); ctty=False: its own session with no terminal at all.
        self.tty_name = None
        master = slave = None
        if ctty:
            master, slave = pty.openpty()
            self.tty_name = os.ttyname(slave)[len("/dev/"):]  # for example "pts/4", what ps -o tty= prints

        def setup():
            os.setsid()
            if slave is not None:
                fcntl.ioctl(slave, termios.TIOCSCTTY, 0)

        self.proc = subprocess.Popen(["sh", SCRIPT], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     text=True, stdin=subprocess.DEVNULL, preexec_fn=setup)
        if slave is not None:
            os.close(slave)
        self.master = master
        time.sleep(STEP * 3)

    def set(self, value):
        if value is None:
            if self.active.exists():
                self.active.unlink()
        else:
            self.active.write_text(value + "\n")

    def go(self, *values):
        for v in values:
            self.set(v)
            time.sleep(STEP * 4)
        time.sleep(0.8)  # the 0.5 s between stop and start

    def lines(self):
        return self.log.read_text().split()

    def end(self):
        # The pseudo-terminal is closed only after the script has ended: closing it first would
        # send the script a hangup signal, which is not what this test is about.
        self.parent.kill()
        self.parent.wait()
        try:
            out, err = self.proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            pytest.fail("the script did not end after its parent ended (check kill -0 on PVW_PARENT every round)")
        finally:
            if self.master is not None:
                os.close(self.master)
                self.master = None
        return self.proc.returncode, out, err


def test_return_to_the_desktop_restarts_picom_once(tmp_path):
    w = Watch(tmp_path)
    w.go("tty2", "tty1")
    code, out, err = w.end()
    assert w.lines() == ["stop", "start"], "one trip away and back: stop, then start, once"
    assert "picom restarted after the return to tty1" in out
    assert code == 0 and err == ""


def test_staying_on_the_desktop_does_nothing(tmp_path):
    w = Watch(tmp_path)
    w.go("tty1", "tty1")
    w.end()
    assert w.lines() == [], "no change of console, no restart"


def test_starting_away_and_coming_back_counts(tmp_path):
    w = Watch(tmp_path, start_on="tty2")
    w.go("tty1")
    w.end()
    assert w.lines() == ["stop", "start"]


def test_picom_not_running_is_left_alone(tmp_path):
    w = Watch(tmp_path, running=False)
    w.go("tty2", "tty1")
    w.end()
    assert w.lines() == [], "never start picom when it was not running"


def test_two_trips_two_restarts(tmp_path):
    w = Watch(tmp_path)
    w.go("tty2", "tty1", "tty3", "tty1")
    w.end()
    assert w.lines() == ["stop", "start", "stop", "start"]


def test_ends_when_the_parent_ends(tmp_path):
    w = Watch(tmp_path)
    t0 = time.time()
    code, _, _ = w.end()
    assert code == 0
    assert time.time() - t0 < 1.5, "end within about one interval after the parent is gone"


def test_missing_file_is_not_an_error(tmp_path):
    w = Watch(tmp_path)
    w.go(None, None)
    code, _, err = w.end()
    assert code == 0 and err == "", "a missing active file is read as empty, silently"
    assert w.lines() == [], "tty1 to empty is leaving, not a return"


def test_plain_posix_sh():
    src = open(SCRIPT).read()
    assert src.startswith("#!/bin/sh\n")
    assert "[[" not in src and "set -e" not in src


def test_default_console_is_the_one_the_script_runs_on(tmp_path):
    # No PVW_VT: the desktop's console is the script's own controlling terminal, as `ps -o tty=` names it
    # (tty2 when startx ran on tty2). Here that is a pseudo-terminal such as pts/4.
    w = Watch(tmp_path, start_on="tty1", vt=None, ctty=True)
    w.go("tty9", w.tty_name)
    code, out, err = w.end()
    assert w.lines() == ["stop", "start"], f"returning to {w.tty_name} (the script's own terminal) restarts picom"
    assert f"picom restarted after the return to {w.tty_name}" in out
    assert code == 0 and err == ""


def test_default_console_does_not_react_to_tty1(tmp_path):
    # No PVW_VT and the script runs on another terminal: going to tty1 is NOT a return to the desktop.
    w = Watch(tmp_path, start_on="tty9", vt=None, ctty=True)
    w.go("tty1")
    w.end()
    assert w.lines() == [], "tty1 is not the desktop's console here"


def test_no_terminal_falls_back_to_tty1(tmp_path):
    # No PVW_VT and no controlling terminal (ps -o tty= prints "?" or nothing): use tty1.
    w = Watch(tmp_path, vt=None, ctty=False)
    w.go("tty2", "tty1")
    code, out, err = w.end()
    assert w.lines() == ["stop", "start"]
    assert "picom restarted after the return to tty1" in out
    assert code == 0 and err == ""


def test_pvw_vt_still_wins_over_the_terminal(tmp_path):
    # PVW_VT set by hand overrides the detected terminal.
    w = Watch(tmp_path, start_on="tty9", vt="tty3", ctty=True)
    w.go(w.tty_name, "tty9", "tty3")
    w.end()
    assert w.lines() == ["stop", "start"], "only the return to PVW_VT (tty3) counts"
