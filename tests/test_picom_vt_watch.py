"""Tests for .local/bin/picom-vt-watch. Run: python3 -m pytest -q tests/test_picom_vt_watch.py"""
import os
import subprocess
import time

import pytest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", ".local", "bin", "picom-vt-watch")
STEP = 0.1  # PVW_INTERVAL in the tests


class Watch:
    """Runs the script with stand-in commands that write to a log instead of touching the real picom."""

    def __init__(self, tmp, start_on="tty1", running=True):
        self.tmp = tmp
        self.active = tmp / "active"
        self.log = tmp / "log"
        self.log.write_text("")
        self.set(start_on)
        self.parent = subprocess.Popen(["sleep", "60"])
        env = dict(os.environ)
        env.update({
            "PVW_ACTIVE": str(self.active), "PVW_VT": "tty1", "PVW_INTERVAL": str(STEP), "PVW_SETTLE": "0",
            "PVW_RUNNING": "true" if running else "false",
            "PVW_STOP": f"echo stop >> {self.log}", "PVW_START": f"echo start >> {self.log}",
            "PVW_PARENT": str(self.parent.pid),
        })
        self.proc = subprocess.Popen(["sh", SCRIPT], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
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
        self.parent.kill()
        self.parent.wait()
        try:
            out, err = self.proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            pytest.fail("the script did not end after its parent ended (check kill -0 on PVW_PARENT every round)")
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
