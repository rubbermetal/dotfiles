"""autoload/picker.vim: the fzf finder. picker#Files(), #Words(), #Buffers(), #Recent()."""
import subprocess

import pytest
from vimscreen import VimScreen

RC = """
nnoremap <F2> <Cmd>call picker#Files()<CR>
nnoremap <F3> <Cmd>call picker#Words()<CR>
nnoremap <F4> <Cmd>call picker#Buffers()<CR>
nnoremap <F5> <Cmd>call picker#Recent()<CR>
"""


def tree(tmp_path):
    d = tmp_path / "proj"
    (d / "sub").mkdir(parents=True)
    (d / "apple.txt").write_text("one\ntwo\nthree needleword\nfour\n")
    (d / "sub" / "my notes #1.txt").write_text("odd name\n")
    (d / "banana.txt").write_text("yellow\n")
    return d


@pytest.fixture
def vim(tmp_path):
    d = tree(tmp_path)
    with VimScreen(tmp_path, RC, cwd=d, files=["banana.txt"]) as v:
        yield v


def test_files_opens_the_choice(vim):
    vim.keys("F2")
    vim.wait("apple.txt", "Files(): fzf lists the files under the current folder.")
    assert "Files" in vim.screen(), "The popup title is ' Files '"
    vim.type("apple")
    vim.keys("Enter")
    vim.wait("three needleword", "Files(): Enter opens the chosen file.")
    vim.wait_gone(" Files ", "The popup must close after choosing.")
    assert vim.expr("expand('%:t')") == "'apple.txt'"


def test_files_with_odd_name(vim):
    vim.keys("F2")
    vim.wait("apple.txt")
    vim.type("notes")
    vim.keys("Enter")
    vim.wait("odd name", "Rule: use fnameescape(); a name with a space and # must open.")
    assert vim.expr("expand('%:t')") == "'my notes #1.txt'"


def test_escape_changes_nothing(vim):
    vim.keys("F2")
    vim.wait("apple.txt")
    vim.keys("Escape")
    vim.wait_gone(" Files ", "Esc in fzf closes the popup.")
    assert vim.expr("expand('%:t')") == "'banana.txt'", "Esc must leave the current file alone"
    assert vim.expr("len(filter(range(1, bufnr('$')), 'bufexists(v:val)'))") == "1", "the finished terminal buffer must be wiped"


def test_words_jumps_to_the_line(vim):
    vim.keys("F3")
    vim.wait("needleword", "Words(): lists every line of every file as path:line:text.")
    vim.type("needleword")
    vim.keys("Enter")
    vim.wait_gone(" Words ", "The popup must close after choosing.")
    assert vim.expr("expand('%:t')") == "'apple.txt'"
    assert vim.expr("line('.')") == "3", "Words(): the cursor goes to the matching line (3), not line 1"


def test_words_in_git_repo_skips_ignored_files(tmp_path):
    d = tree(tmp_path)
    (d / ".gitignore").write_text("secret.txt\n")
    (d / "secret.txt").write_text("IGNOREDWORD\n")
    subprocess.run(["git", "init", "-q"], cwd=d, check=True)
    with VimScreen(tmp_path, RC, cwd=d, files=["banana.txt"]) as v:
        v.keys("F3")
        v.wait("needleword", "Words() in a git repo must include files that are not committed yet (git grep --untracked).")
        assert "IGNOREDWORD" not in v.screen(), "Words() in a git repo uses git grep, which skips ignored files"


def test_buffers_switches(vim):
    vim.type(":edit apple.txt")
    vim.keys("Enter")
    vim.wait("needleword")
    vim.keys("F4")
    vim.wait("banana.txt", "Buffers(): lists the open files.")
    assert " Buffers " in vim.screen(), "The popup title is ' Buffers '"
    vim.type("banana")
    vim.keys("Enter")
    vim.wait("yellow", "Buffers(): Enter switches to that buffer.")
    assert vim.expr("expand('%:t')") == "'banana.txt'"


def test_recent_lists_only_files_that_exist(tmp_path):
    d = tree(tmp_path)
    rc = RC + f"\nautocmd VimEnter * let v:oldfiles = ['{d}/apple.txt', '{d}/gone.txt']\n"
    with VimScreen(tmp_path, rc, cwd=d, files=["banana.txt"]) as v:
        v.keys("F5")
        v.wait("apple.txt", "Recent(): lists v:oldfiles.")
        assert "gone.txt" not in v.screen(), "Recent(): skip files that no longer exist (filereadable)"
        v.keys("Enter")
        v.wait("three needleword", "Recent(): Enter opens the file.")


def test_works_twice_in_a_row(vim):
    for word, text in (("apple", "three needleword"), ("banana", "yellow")):
        vim.keys("F2")
        vim.wait(" Files ", "The finder must open again after it was used once.")
        vim.type(word)
        vim.keys("Enter")
        vim.wait_gone(" Files ")
        vim.wait(text)
