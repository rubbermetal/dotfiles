"""The cd function: CDPATH lookup, zoxide, then a search on disk; the same in bash and zsh."""
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SHELLS = {"bash": ["bash", "--norc", "-i", "-c"], "zsh": ["zsh", "-f", "-i", "-c"]}


@pytest.fixture(params=sorted(SHELLS))
def run(request, tmp_path):
    (tmp_path / "src/github.com/rubbermetal/proj").mkdir(parents=True)
    (tmp_path / "here/proj").mkdir(parents=True)

    def _run(script):
        source = f"source {ROOT}/.config/bash.d/functions/cd.sh"
        load = source if request.param == "bash" else f'emulate sh -c "{source}"'   # as .zshrc does it
        line = next(l for l in (ROOT / ".config/bash.d/shell_common.sh").read_text().splitlines() if l.startswith("CDPATH="))
        r = subprocess.run(SHELLS[request.param] + [f"{line}; {load}; {script}"], cwd=tmp_path, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, env={"HOME": str(tmp_path), "PATH": f"{tmp_path}/bin:/usr/bin:/bin", "DATA_DIR": str(tmp_path),
                                "CD_SEARCH_ROOT": str(tmp_path / "system")})
        return r.stdout + r.stderr

    _run.home, _run.shell = tmp_path, request.param
    return _run


@pytest.mark.parametrize("name", ["github.com/rubbermetal/proj/", "proj", "github.com"])
def test_finds_folders_under_src_from_home(run, name):
    want = {"github.com": "src/github.com"}.get(name, "src/github.com/rubbermetal/proj")
    assert f"AT={run.home}/{want}\n" in run(f"cd {name}; echo AT=$PWD")


def test_current_folder_wins(run):
    assert f"AT={run.home}/here/proj\n" in run("cd here; cd proj; echo AT=$PWD")


def test_falls_back_to_zoxide_in_native_mode(run):
    out = run("z() { a=(x y); echo \"Z=$1 ${a[1]}\"; }; cd nowhere")
    assert "Z=nowhere" in out
    if run.shell == "zsh":
        assert "Z=nowhere x" in out, "zoxide must run with zsh's own arrays, counted from 1"


def test_unknown_folder_fails_and_stays(run):
    out = run("cd nowhere; echo RC=$? AT=$PWD")
    assert f"RC=1 AT={run.home}\n" in out and "no folder named 'nowhere' found" in out


NOZ = "z() { echo 'zoxide: no match found' >&2; return 1; }; "


def mk(run, *dirs):
    for d in dirs:
        (run.home / d).mkdir(parents=True)


@pytest.mark.parametrize("typed", ["Walls", "walls", "walls/", "pics/walls"])
def test_unseen_folder_is_found_by_name(run, typed):
    mk(run, "deep/Pics/Walls")
    out = run(NOZ + f"cd {typed}; echo AT=$PWD")
    assert f"AT={run.home}/deep/Pics/Walls\n" in out and "no match" not in out


def test_search_also_works_without_zoxide(run):
    mk(run, "deep/walls")
    assert f"AT={run.home}/deep/walls\n" in run("cd walls; echo AT=$PWD")


def test_visible_folder_beats_hidden_and_caches_are_skipped(run):
    mk(run, ".config/walls", "deep/er/walls", "app/node_modules/walls")
    assert f"AT={run.home}/deep/er/walls\n" in run(NOZ + "cd walls; echo AT=$PWD")


def test_hidden_folder_is_found_when_it_is_the_only_one(run):
    mk(run, ".config/bash.d")
    assert f"AT={run.home}/.config/bash.d\n" in run(NOZ + "cd bash.d; echo AT=$PWD")


def test_odd_names(run):
    mk(run, "deep/my [old] files", "deep/my o files")
    assert f"AT={run.home}/deep/my [old] files\n" in run(NOZ + "cd 'my [old] files'; echo AT=$PWD")


def test_rest_of_the_system_only_when_home_has_none(run):
    (run.home / "system/etc/nginx").mkdir(parents=True)
    home = run.home / "user"
    home.mkdir()
    out = run(NOZ + f"HOME={home}; cd nginx; echo AT=$PWD")
    assert f"AT={run.home}/system/etc/nginx\n" in out


def test_several_matches_ask_fzf_nearest_first(run):
    mk(run, ".cfg/walls", "a/b/c/walls", "x/walls", "bin")
    fzf = run.home / "bin/fzf"
    fzf.write_text('#!/bin/sh\ncat > "$HOME/list"; tail -n 1 "$HOME/list"\n')
    fzf.chmod(0o755)
    out = run(NOZ + "cd walls; echo AT=$PWD")
    assert (run.home / "list").read_text() == f"{run.home}/x/walls\n{run.home}/a/b/c/walls\n{run.home}/.cfg/walls\n", (
        "visible ones first, nearest first, hidden ones last")
    assert f"AT={run.home}/.cfg/walls\n" in out, "goes to the one picked in fzf"
    fzf.write_text("#!/bin/sh\ncat >/dev/null; exit 130\n")
    assert f"AT={run.home}\n" in run(NOZ + "cd walls; echo AT=$PWD"), "Esc in fzf stays where you are"


@pytest.mark.parametrize("typed", ["/nope/walls", "./walls", "../walls", "wal ls"])
def test_fixed_paths_and_several_words_are_not_searched(run, typed):
    mk(run, "deep/walls")
    assert f"AT={run.home}\n" in run(NOZ + f"cd {typed}; echo AT=$PWD")
