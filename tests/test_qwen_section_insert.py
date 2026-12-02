"""qwen-section --insert before|after: the model writes only a NEW block next to the section."""
from test_qwen_section_cli import box, run  # noqa: F401  (box is a fixture)

HTML = (
    "<div>\n"                                   # 1
    "    <section>\n"                           # 2
    "      <p>old</p>\n"                        # 3
    "    </section>\n"                          # 4
    "\n"                                        # 5
    "    <footer class=\"f\">\n"                # 6
    "      Footer text.\n"                      # 7
    "    </footer>\n"                           # 8
    "</div>\n"                                  # 9
)
NEW = "<section>\n  <p>new</p>\n</section>\n"
FOOT = ["-s", "<footer", "-e", "</footer>"]

PY = (
    "import os\n"
    "\n"
    "\n"
    "def tail():\n"
    "    return 2\n"
)


def html(b):
    return (b / "page.html").read_text()


def setup(b):
    (b / "page.html").write_text(HTML)
    return b


def test_insert_before(box):
    setup(box)
    r = run(box, "--insert", "before", *FOOT, "spec.txt", "page.html", body=NEW)
    assert r.returncode == 0, r.stdout + r.stderr
    assert html(box) == HTML.replace(
        "    <footer", "    <section>\n      <p>new</p>\n    </section>\n\n    <footer"), html(box)
    assert "inserted 3 lines before line 6" in r.stdout


def test_insert_after(box):
    setup(box)
    r = run(box, "--insert", "after", *FOOT, "spec.txt", "page.html", body=NEW)
    assert r.returncode == 0, r.stdout + r.stderr
    assert html(box) == HTML.replace(
        "    </footer>\n", "    </footer>\n\n    <section>\n      <p>new</p>\n    </section>\n"), html(box)
    assert "inserted 3 lines after line 8" in r.stdout


def test_model_starts_from_an_empty_part_and_sees_the_anchor(box):
    setup(box)
    run(box, "--insert", "before", *FOOT, "spec.txt", "page.html", body=NEW)
    assert (box / "rec.part").read_text() == "", "the model writes only the new block: the part starts empty"
    spec = (box / "rec.spec").read_text()
    assert "Make alpha return 5." in spec
    assert "BEFORE" in spec and "Footer text." in spec, "the note shows the anchor lines for context"
    assert "do not repeat" in spec.lower()
    assert "page.html" not in spec


def test_part_ext_is_the_targets(box):
    setup(box)
    run(box, "--insert", "before", *FOOT, "spec.txt", "page.html", body=NEW)
    args = (box / "rec.args").read_text().split("\n")
    assert args[-1].endswith("qwen-section-part.html")


def test_repeating_the_anchor_is_rejected(box):
    setup(box)
    body = NEW + "\n<footer class=\"f\">\n  Footer text.\n</footer>\n"
    r = run(box, "--insert", "before", *FOOT, "spec.txt", "page.html", body=body, FAKE_MODE_7B="write", FAKE_MODE_14B="write")
    assert r.returncode == 3, r.stdout
    assert html(box) == HTML
    assert "only the new block" in r.stdout.lower()


def test_repeat_then_fix_in_the_loop(box):
    setup(box)
    body = NEW + "<footer class=\"f\">\n  Footer text.\n</footer>\n"
    r = run(box, "--insert", "before", *FOOT, "spec.txt", "page.html", mode="loop", body=body, FAKE_BODY2=NEW)
    assert r.returncode == 0, r.stdout
    assert html(box).count("<footer") == 1 and "<p>new</p>" in html(box)


def test_unpaired_tag_is_rejected(box):
    setup(box)
    r = run(box, "--insert", "before", *FOOT, "spec.txt", "page.html", body="<section>\n  <p>new</p>\n")
    assert r.returncode == 3
    assert html(box) == HTML
    assert "tags" in r.stdout.lower()


def test_bad_inline_script_is_rejected(box):
    setup(box)
    r = run(box, "--insert", "before", *FOOT, "spec.txt", "page.html",
            body="<script>\n  function x( { }\n</script>\n")
    assert r.returncode == 3
    assert html(box) == HTML
    assert "javascript" in r.stdout.lower()


def test_good_inline_script_is_accepted(box):
    setup(box)
    r = run(box, "--insert", "before", *FOOT, "spec.txt", "page.html",
            body="<script>\n  function x() { return 1; }\n</script>\n")
    assert r.returncode == 0, r.stdout


def test_empty_reply_is_rejected(box):
    setup(box)
    r = run(box, "--insert", "before", *FOOT, "spec.txt", "page.html", mode="empty")
    assert r.returncode == 3
    assert html(box) == HTML


def test_tests_run_with_the_block_in_place(box):
    setup(box)
    r = run(box, "--insert", "after", *FOOT, "-T", "grep -q '<p>new</p>' page.html", "spec.txt", "page.html", body=NEW)
    assert r.returncode == 0, r.stdout
    r = run(box, "--insert", "after", *FOOT, "-T", "grep -q '<p>missing</p>' page.html", "spec.txt", "page.html", body=NEW,
            FAKE_MODE_14B="write")
    assert r.returncode == 4, r.stdout


def test_insert_after_python_def_uses_two_blank_lines(box):
    (box / "mod.py").write_text(PY)
    r = run(box, "--insert", "after", "-d", "tail", "spec.txt", "mod.py", body="def extra():\n    return 3\n")
    assert r.returncode == 0, r.stdout
    assert (box / "mod.py").read_text() == PY + "\n\ndef extra():\n    return 3\n"


def test_python_syntax_error_is_rejected(box):
    (box / "mod.py").write_text(PY)
    r = run(box, "--insert", "before", "-d", "tail", "spec.txt", "mod.py", body="def extra(:\n    return 3\n")
    assert r.returncode == 3
    assert (box / "mod.py").read_text() == PY


def test_dry_run_shows_the_anchor(box):
    setup(box)
    r = run(box, "-n", "--insert", "before", *FOOT, "spec.txt", "page.html")
    assert r.returncode == 0 and "Footer text." in r.stdout and "insert before" in r.stdout


def test_lines_selector_works_with_insert(box):
    setup(box)
    r = run(box, "--insert", "before", "-l", "6-8", "spec.txt", "page.html", body=NEW)
    assert r.returncode == 0, r.stdout
    assert "<p>new</p>" in html(box)


def test_block_with_its_own_indent_is_reindented_like_the_anchor(box):
    setup(box)
    r = run(box, "--insert", "before", *FOOT, "spec.txt", "page.html",
            body="    <section>\n      <p>new</p>\n    </section>\n")
    assert r.returncode == 0, r.stdout
    assert "    <section>\n      <p>new</p>\n    </section>\n\n    <footer" in html(box), \
        "a block that arrives indented must get the anchor's indent, not the anchor's plus its own"
