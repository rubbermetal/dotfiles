"""The real vimrc with all parts together."""
import pytest
from vimscreen import VimScreen


@pytest.fixture
def vim(tmp_path):
    d = tmp_path / "proj"
    d.mkdir()
    (d / "a.py").write_text("x = 1\ny = 2\n")
    (d / "b.py").write_text("needleword = 3\n")
    with VimScreen(tmp_path, cwd=d, files=["a.py"], full=True) as v:
        yield v


def test_starts_clean_with_theme(vim):
    assert vim.expr("v:errmsg") == "''"
    assert vim.expr("g:colors_name") == "'tuxglass'"
    assert vim.expr("&termguicolors") == "1"


def test_hints_to_finder(vim):
    vim.keys("Space")
    vim.wait("+Find")
    vim.keys("f")
    vim.wait("Word in files")
    vim.keys("w")
    vim.wait("needleword")
    vim.type("needleword")
    vim.keys("Enter")
    vim.wait_gone(" Words ")
    assert vim.expr("expand('%:t')") == "'b.py'"


def test_hints_to_terminal_and_f12_hides_it(vim):
    vim.keys("Space", "t")
    vim.wait("SHELLPROMPT")
    vim.keys("F12")
    vim.wait_gone("SHELLPROMPT")
    assert vim.expr("expand('%:t')") == "'a.py'"


def test_comment_save_numbers_and_split(vim):
    vim.keys("Space", "/")
    vim.wait("# x = 1")
    vim.keys("Space", "s")
    assert vim.expr("&modified") == "0"
    assert vim.expr("readfile('a.py')[0]") == "'# x = 1'"
    vim.keys("Space", "n")
    assert vim.expr("&number") == "1"
    vim.keys("Space", "w", "v")
    assert vim.expr("winnr('$')") == "2"


def test_every_hint_command_is_real(vim):
    """Each Ex command in g:hint_keys starts with a command Vim knows."""
    cmds = "map(copy(values(g:hint_keys)), {_, v -> type(v[1]) == 4 ? map(values(v[1]), {_, w -> w[1]}) : [v[1]]})"
    assert vim.expr(f"filter(flatten({cmds}), {{_, c -> exists(':' . split(c)[0]) == 0}})") == "[]"


def test_f12_inside_the_finder_does_nothing(vim):
    """Vim allows one terminal popup at a time (E861), so F12 must wait until the finder is closed."""
    vim.keys("Space", "f", "f")
    vim.wait("b.py")
    vim.keys("F12")
    assert "E861" not in vim.screen() and "Error" not in vim.screen(), vim.screen()
    vim.keys("Escape")
    vim.wait_gone(" Files ")
    vim.keys("F12")
    vim.wait("SHELLPROMPT", "F12 works again after the finder is closed")
