"""autoload/popterm.vim: the pop-up terminal, popterm#Toggle()."""
import time

import pytest
from vimscreen import VimScreen

RC = """
nnoremap <F12> <Cmd>call popterm#Toggle()<CR>
tnoremap <F12> <Cmd>call popterm#Toggle()<CR>
"""


@pytest.fixture
def vim(tmp_path):
    (tmp_path / "note.txt").write_text("FILETEXT here\n" * 3)
    with VimScreen(tmp_path, RC, files=[tmp_path / "note.txt"]) as v:
        yield v


def test_opens_a_shell_over_the_file(vim):
    vim.keys("F12")
    vim.wait("SHELLPROMPT", "Rule 2: Toggle() opens the shell in a popup window.")
    assert "Terminal" in vim.screen(), "Rule 3: the popup title is ' Terminal '"
    assert "FILETEXT" in vim.screen(), "Rule 3: the popup is 80% of the screen and centred, so the file shows around it"
    vim.type("echo $((40+2))x")
    vim.keys("Enter")
    vim.wait("42x", "Typed text must reach the shell")


def test_toggle_hides_and_keeps_the_same_shell(vim):
    vim.keys("F12")
    vim.wait("SHELLPROMPT")
    vim.type("KEEP=abc")
    vim.keys("Enter", "F12")
    vim.wait_gone("SHELLPROMPT", "Rule 1: Toggle() with the popup open closes the popup.")
    vim.keys("F12")
    vim.wait("SHELLPROMPT", "Rule 2: Toggle() again shows the popup again.")
    vim.type("echo [$KEEP]")
    vim.keys("Enter")
    vim.wait("[abc]", "Rule 2: the SAME shell comes back: reuse the terminal buffer while its job still runs.")


def test_new_shell_after_exit(vim):
    vim.keys("F12")
    vim.wait("SHELLPROMPT")
    vim.type("exit")
    vim.keys("Enter")
    vim.wait_gone("Terminal", "Rule 4: when the shell exits the popup closes by itself (term_finish: 'close').")
    vim.keys("F12")
    vim.wait("SHELLPROMPT", "Rule 2: after the shell has exited, Toggle() starts a new one.")


def test_hidden_from_buffer_list(vim):
    vim.keys("F12")
    vim.wait("SHELLPROMPT")
    vim.keys("F12")
    vim.wait_gone("SHELLPROMPT")
    assert vim.expr("len(getbufinfo({'buflisted': 1}))") == "1", "Rule 5: the terminal buffer is not listed, only note.txt is"


def test_quit_all_works_with_hidden_shell(vim):
    vim.keys("F12")
    vim.wait("SHELLPROMPT")
    vim.keys("F12")
    vim.wait_gone("SHELLPROMPT")
    vim.type(":qa")
    vim.keys("Enter")
    end = time.time() + 4
    while vim.alive() and time.time() < end:
        time.sleep(0.1)
    assert not vim.alive(), "Rule 6: :qa must quit even though the hidden shell still runs (term_kill: 'hup').\n" + vim.screen()
