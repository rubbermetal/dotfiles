"""Run a real Vim in a private, hidden tmux server and read what it shows.

    with VimScreen(tmp_path, "nnoremap <Space> :call hints#Show('Keys', g:tree)<CR>") as v:
        v.keys("Space")
        v.wait("Find")
"""
import os
import pathlib
import subprocess
import time
import uuid

VIMDIR = pathlib.Path(__file__).resolve().parent.parent / ".vim"


class VimScreen:
    def __init__(self, tmp_path, vimrc="", cwd=None, files=(), full=False):
        self.sock = "vimtest-" + uuid.uuid4().hex[:8]
        self.out = tmp_path / "echo.txt"
        self.cwd = cwd or tmp_path
        rc = tmp_path / "test-vimrc"
        if full:
            rc.write_text(f"set rtp^={VIMDIR}\nsource {VIMDIR}/vimrc\nset shell=/bin/sh\n{vimrc}\n")
        else:
            rc.write_text(f"set nocompatible hidden noswapfile shell=/bin/sh\nset rtp^={VIMDIR}\n{vimrc}\n")
        env = dict(os.environ, HOME=str(tmp_path), PS1="SHELLPROMPT ", ENV="", FZF_DEFAULT_OPTS="")
        env.pop("TMUX", None)
        self.cmd = ["tmux", "-L", self.sock, "-f", "/dev/null"]
        subprocess.run(self.cmd + ["new-session", "-d", "-x", "120", "-y", "40", "-c", str(self.cwd),
                                   "vim", "-i", "NONE", "-u", str(rc), *map(str, files)], check=True, env=env)
        self.ready()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        subprocess.run(self.cmd + ["kill-server"], capture_output=True)
        # tmux leaves its socket file behind
        pathlib.Path(os.environ.get("TMUX_TMPDIR", "/tmp"), f"tmux-{os.getuid()}", self.sock).unlink(missing_ok=True)

    def ready(self):
        end = time.time() + 5
        while time.time() < end and not self.screen().strip():
            time.sleep(0.05)
        time.sleep(0.3)

    def keys(self, *keys):
        for k in keys:
            subprocess.run(self.cmd + ["send-keys", k], check=True)
            time.sleep(0.15)

    def type(self, text):
        subprocess.run(self.cmd + ["send-keys", "-l", text], check=True)
        time.sleep(0.2)

    def screen(self):
        return subprocess.run(self.cmd + ["capture-pane", "-p"], capture_output=True, text=True).stdout

    def alive(self):
        return subprocess.run(self.cmd + ["has-session"], capture_output=True).returncode == 0

    def wait(self, text, why="", timeout=6):
        end = time.time() + timeout
        while time.time() < end:
            if text in self.screen():
                return
            time.sleep(0.1)
        raise AssertionError(f"{why}\nExpected to see {text!r} on the Vim screen, but it shows:\n{self.screen()}")

    def wait_gone(self, text, why="", timeout=4):
        end = time.time() + timeout
        while time.time() < end:
            if text not in self.screen():
                return
            time.sleep(0.1)
        raise AssertionError(f"{why}\n{text!r} should be gone from the Vim screen, but it shows:\n{self.screen()}")

    def expr(self, vimexpr):
        """Value of a Vim expression, read from Normal mode."""
        self.out.unlink(missing_ok=True)
        self.type(f":call writefile([string({vimexpr})], '{self.out}')")
        self.keys("Enter")
        end = time.time() + 4
        while time.time() < end and not self.out.exists():
            time.sleep(0.05)
        assert self.out.exists(), f"Vim did not answer {vimexpr}; it is not in Normal mode. Screen:\n{self.screen()}"
        time.sleep(0.05)
        return self.out.read_text().strip()
