"""getip, weather, chmodcalc, addpath and repeat; the same in bash and zsh."""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SHELLS = {"bash": ["bash", "--norc", "-i", "-c"], "zsh": ["zsh", "-f", "-i", "-c"]}


@pytest.fixture(params=sorted(SHELLS))
def run(request, tmp_path):
    (tmp_path / "bin").mkdir()

    def curl(body):
        (tmp_path / "bin/curl").write_text(f'#!/bin/bash\necho "${{@: -1}}" >> "$HOME/urls"\n{body}\n')
        (tmp_path / "bin/curl").chmod(0o755)

    def _run(name, line):
        source = f"source {ROOT}/.config/bash.d/functions/{name}.sh"
        load = source if request.param == "bash" else f'emulate sh -c "{source}"'   # as .zshrc does it
        r = subprocess.run(SHELLS[request.param] + [f"{load}; {line}; echo RC=$?"], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env={"HOME": str(tmp_path), "PATH": f"{tmp_path}/bin:/usr/bin:/bin"})
        return re.sub(r"\033\[[0-9;]*m", "", r.stdout + r.stderr)

    _run.curl, _run.urls = curl, lambda: (tmp_path / "urls").read_text().split()
    return _run


def test_getip_ends_the_line(run):
    run.curl("printf 203.0.113.7")
    assert "203.0.113.7\nRC=0" in run("getip", "getip") and len(run.urls()) == 1


def test_getip_asks_the_next_site_and_reports_failure(run):
    run.curl('case "${@: -1}" in *ifconfig.me) echo "<html>busy</html>" ;; *icanhazip*) exit 22 ;; *) echo 2001:db8::1 ;; esac')
    out = run("getip", "getip")
    assert "2001:db8::1\nRC=0" in out and "html" not in out and len(run.urls()) == 3
    run.curl("exit 6")
    out = run("getip", "getip")
    assert "could not get the address" in out and "RC=1" in out


def test_weather(run):
    run.curl("echo Overcast")
    assert "Overcast\nRC=0" in run("weather", "weather New York")
    assert run.urls() == ["https://wttr.in/New+York?1&n&F&u&T"]


def test_weather_errors(run):
    run.curl("exit 22")
    out = run("weather", "weather Nowhere")
    assert "no weather for 'Nowhere'" in out and "RC=1" in out
    assert "Usage: weather" in run("weather", "weather")
    out = run("weather", "weather 'a?b'")
    assert "is not a location" in out and len(run.urls()) == 1, "nothing is sent"


def test_chmodcalc(run):
    out = run("chmodcalc", "chmodcalc 754")
    assert "rwx r-x r--\n" in out and "u=rwx,g=rx,o=r ./*" in out and "RC=0" in out
    assert "--- rwx rwx\n" in run("chmodcalc", "chmodcalc 77")
    out = run("chmodcalc", "chmodcalc rwx r-x r--")
    assert "754\nrwx r-x r--\n" in out and "RC=0" in out
    for bad in ("chmodcalc 888", "chmodcalc 7 5 5", "chmodcalc"):
        assert "Error" in (out := run("chmodcalc", bad)) and "RC=1" in out


@pytest.mark.parametrize("args, want", [
    ("/tmp", "/b:/a/x y:/c:/tmp"), ("/tmp/ first", "/tmp:/b:/a/x y:/c"), ("/c remove", "/b:/a/x y"), ("'/a/x y' remove", "/b:/c"),
    ("/no/such", "/b:/a/x y:/c"), ("/gone remove", "/b:/a/x y:/c")])
def test_addpath_keeps_the_order(run, args, want):
    assert f"V={want}\n" in run("addpath", f"LIST='/b:/a/x y:/c'; AP_VAR_NAME=LIST; addpath {args}; echo \"V=$LIST\"")


def test_addpath_path_empty_variable_and_export(run):
    assert "V=/bin-first\n" not in run("addpath", "addpath /bin-first first; echo V=$PATH"), "does not exist"
    out = run("addpath", "addpath /tmp; addpath /tmp first verbose; bash -c 'echo V=$PATH'")
    assert re.search(r"V=.*/bin:/usr/bin:/bin:/tmp\n", out) and "already in PATH" in out
    assert "V=/tmp\n" in run("addpath", "AP_VAR_NAME=EMPTYLIST; addpath /tmp; bash -c 'echo V=$EMPTYLIST'")
    assert "V=/a;/b;/tmp\n" in run("addpath", "L='/a;/b'; AP_VAR_NAME=L; AP_VAR_DELIM=';'; addpath /tmp; echo \"V=$L\"")
    out = run("addpath", "addpath; echo V=$PATH")
    assert "Usage: addpath" in out


def test_repeat(run):
    assert "hi  there\nhi  there\nRC=0" in run("repeat", "repeat 2 echo 'hi  there'")
    assert "a\nb\na\nb\nRC=0" in run("repeat", "repeat 2 eval 'echo a; echo b'")
    assert "RC=3" in run("repeat", "repeat 2 sh -c 'exit 3'")
