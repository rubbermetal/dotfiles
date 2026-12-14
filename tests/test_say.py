"""say: finds gtts-cli and a player, passes the text on, cleans up; the same in bash and zsh."""
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SHELLS = {"bash": ["bash", "--norc", "-i", "-c"], "zsh": ["zsh", "-f", "-i", "-c"]}
GTTS = '#!/bin/sh\necho "GTTS=$*" | sed "s|$TMPDIR[^ ]*|FILE|"\nexit ${GTTS_RC:-0}\n'


@pytest.fixture(params=sorted(SHELLS))
def say(request, tmp_path):
    (tmp_path / "tmp").mkdir()

    def add(name, text='#!/bin/sh\necho "${0##*/}: ${1}" > "$HOME/played"\n', folder="bin"):
        (tmp_path / folder).mkdir(parents=True, exist_ok=True)
        (tmp_path / folder / name).write_text(text)
        (tmp_path / folder / name).chmod(0o755)

    for tool in ("cat", "mktemp", "rm", "sed", "sh"):   # a PATH without the machine's own players
        (tmp_path / "bin").mkdir(exist_ok=True)
        (tmp_path / "bin" / tool).symlink_to(f"/usr/bin/{tool}" if Path(f"/usr/bin/{tool}").exists() else f"/bin/{tool}")

    def run(line, stdin="", **env):
        source = f"source {ROOT}/.config/bash.d/functions/say.sh"
        load = source if request.param == "bash" else f'emulate sh -c "{source}"'   # as .zshrc does it
        shell = [f"/usr/bin/{request.param}" if Path(f"/usr/bin/{request.param}").exists() else f"/bin/{request.param}"] + SHELLS[request.param][1:]
        r = subprocess.run(shell + [f"{load}; {line}; echo RC=$?"], input=stdin, capture_output=True, text=True,
                           env={"HOME": str(tmp_path), "PATH": f"{tmp_path}/bin", "TMPDIR": f"{tmp_path}/tmp", **env})
        assert not list((tmp_path / "tmp").iterdir()), "the mp3 must be removed"
        return r.stdout + r.stderr

    run.add, run.played = add, tmp_path / "played"
    return run


def test_speaks_arguments_and_piped_text(say):
    say.add("gtts-cli", GTTS)
    say.add("mpg123")
    out = say("say Hello big world")
    assert "GTTS=-l en -o FILE -- Hello big world\nRC=0" in out and say.played.read_text() == "mpg123: -q\n"
    assert "-- from a pipe\nRC=0" in say("echo 'from a pipe' | say")
    assert "-- -5 degrees\nRC=0" in say("say '-5 degrees'"), "text that starts with a dash is not an option"


def test_prefers_mpv_and_still_finds_the_old_venv(say):
    say.add("gtts-cli", GTTS, "venv/bin")
    say.add("mpg123")
    say.add("mpv")
    assert "RC=0" in say("say hi") and say.played.read_text() == "mpv: --no-video\n"


def test_errors(say):
    assert "gtts-cli not found" in say("say hi")
    say.add("gtts-cli", GTTS)
    out = say("say hi")
    assert "no audio player found" in out and "RC=1" in out
    say.add("mpg123")
    out = say("say")
    assert "Usage: say" in out and "RC=1" in out
    out = say("say hi", GTTS_RC="1")
    assert "could not make the speech" in out and "RC=1" in out and not say.played.exists(), "nothing is played"
