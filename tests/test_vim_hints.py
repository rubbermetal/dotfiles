"""autoload/hints.vim: the key hint popup, hints#Show(title, tree)."""
import pytest
from vimscreen import VimScreen

RC = """
let g:hit = ''
let g:tree = {
  \\ 'f': ['Find', {'a': ['Alpha thing', "let g:hit = 'alpha'"], 'b': ['Beta thing', "let g:hit = 'beta'"]}],
  \\ 's': ['Save it', "let g:hit = 'saved'"],
  \\ '/': ['Comment', "let g:hit = 'comment'"],
  \\ }
nnoremap <Space> <Cmd>call hints#Show('Keys', g:tree)<CR>
"""


@pytest.fixture
def vim(tmp_path):
    with VimScreen(tmp_path, RC) as v:
        yield v


def test_popup_lists_keys_and_labels(vim):
    vim.keys("Space")
    vim.wait("Save it", "Rule 2: the popup shows every key with its label.")
    s = vim.screen()
    assert "Comment" in s, "Rule 2: every entry is listed, also the '/' key"
    assert "+Find" in s, "Rule 2: a label whose value is a dict (a group) is shown with a + in front: +Find"
    assert "+Save it" not in s, "Rule 2: only groups get the +; a command does not"
    assert "Keys" in s, "Rule 3: the title given to Show() is the popup title"


def test_key_runs_command_and_closes(vim):
    vim.keys("Space", "s")
    vim.wait_gone("Save it", "Rule 5: close the popup before running the command.")
    assert vim.expr("g:hit") == "'saved'", "Rule 5: pressing s runs its command with feedkeys(\"\\<Cmd>...\\<CR>\", 'in')"


def test_group_opens_second_level_and_runs(vim):
    vim.keys("Space", "f")
    vim.wait("Alpha thing", "Rule 6: pressing a group key shows that group's entries.")
    assert "Save it" not in vim.screen(), "Rule 6: the first level's popup is closed when the group opens"
    vim.keys("b")
    assert vim.expr("g:hit") == "'beta'", "Rule 6: a key inside the group runs its command"


def test_escape_closes_without_running(vim):
    vim.keys("Space")
    vim.wait("Save it")
    vim.keys("Escape")
    vim.wait_gone("Save it", "Rule 7: Esc closes the popup.")
    assert vim.expr("g:hit") == "''", "Rule 7: Esc runs nothing"


def test_backspace_goes_back_one_level(vim):
    vim.keys("Space", "f")
    vim.wait("Alpha thing")
    vim.keys("BSpace")
    vim.wait("Save it", "Rule 8: Backspace inside a group goes back to the level above.")
    vim.keys("s")
    assert vim.expr("g:hit") == "'saved'", "Rule 8: keys of the upper level work again after Backspace"


def test_unknown_key_closes_and_runs_nothing(vim):
    vim.keys("Space", "z")
    vim.wait_gone("Save it", "Rule 9: a key that is not listed closes the popup.")
    assert vim.expr("g:hit") == "''", "Rule 9: an unknown key runs nothing"
    assert "E716" not in vim.screen(), "Rule 9: check has_key() first, do not look up a missing key"


def test_fast_typing_works(vim):
    vim.type(" fa")
    assert vim.expr("g:hit") == "'alpha'", "Typing Space f a quickly must work the same as typing it slowly"


def test_tree_is_not_changed(vim):
    before = vim.expr("g:tree")
    vim.keys("Space", "f", "b")
    assert vim.expr("g:tree") == before, "Show() must not modify the dictionary it is given"


def test_error_from_a_command_is_short(tmp_path):
    with VimScreen(tmp_path, RC + "let g:tree.q = ['Quit', 'quit']") as v:
        v.type("ichanged")
        v.keys("Escape", "Space", "q")
        v.wait("E37", "Rule 5: quitting with unsaved changes shows Vim's normal E37 message.")
        assert "Error detected" not in v.screen() and "hints#" not in v.screen(), (
            "Rule 5: run the command with feedkeys() after the function ended, so no function traceback is shown")
