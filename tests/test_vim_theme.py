"""colors/tuxglass.vim loads cleanly and defines what the popups need."""
import re

from vimscreen import VIMDIR, VimScreen


def test_every_line_is_complete():
    lines = [l for l in (VIMDIR / "colors/tuxglass.vim").read_text().splitlines() if re.match(r"hi(ghlight)?!? (?!clear)", l)]
    assert len(lines) == 71, f"71 groups are expected, the file has {len(lines)}"
    for l in lines:
        for key in ("guifg=", "guibg=", "gui=", "ctermfg=", "ctermbg=", "cterm="):
            assert re.search(r"\s" + key + r"\S", l), f"{key} is missing in: {l}"


def test_loads_and_sets_colours(tmp_path):
    with VimScreen(tmp_path, "set termguicolors\nsyntax on\ncolorscheme tuxglass") as v:
        assert v.expr("g:colors_name") == "'tuxglass'"
        get = "synIDattr(hlID('%s'), '%s', 'gui')"
        assert v.expr(get % ("Normal", "bg#")) == "'#0b1216'"
        assert v.expr(get % ("HintKey", "fg#")) == "'#ffa62b'"
        assert v.expr("synIDattr(hlID('Comment'), 'italic', 'gui')") == "'1'"
        assert v.expr("synIDattr(hlID('Normal'), 'bg', 'cterm')") == "'233'"
