import re
from io import StringIO

import pytest

from click._termui_impl import ProgressBar


DEFAULT_TEMPLATE = "%(label)s  [%(bar)s]  %(info)s"


class _Clock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    c = _Clock()
    monkeypatch.setattr("click._termui_impl.time.monotonic", c)
    return c


def make_bar(**kwargs):
    f = StringIO()
    kwargs.setdefault("bar_template", DEFAULT_TEMPLATE)
    kwargs.setdefault("iterable", range(10))
    bar = ProgressBar(file=f, **kwargs)
    # Force the rendering path even though StringIO is not a TTY.
    bar.is_hidden = False
    return bar, f


@pytest.mark.parametrize(
    "seconds,expected",
    [
        (0, "00:00"),
        (5, "00:05"),
        (59, "00:59"),
        (60, "01:00"),
        (600, "10:00"),
        (3599, "59:59"),
    ],
)
def test_format_elapsed_below_one_hour(clock, seconds, expected):
    bar, _ = make_bar(show_elapsed=True)
    clock.advance(seconds)
    assert bar.format_elapsed() == expected


@pytest.mark.parametrize(
    "seconds,expected",
    [
        (3600, "1:00:00"),
        (3661, "1:01:01"),
        (7325, "2:02:05"),
        (36000, "10:00:00"),
    ],
)
def test_format_elapsed_one_hour_and_above(clock, seconds, expected):
    bar, _ = make_bar(show_elapsed=True)
    clock.advance(seconds)
    assert bar.format_elapsed() == expected


def test_format_elapsed_truncates_fractions(clock):
    bar, _ = make_bar(show_elapsed=True)
    clock.advance(5.9)
    assert bar.format_elapsed() == "00:05"


def test_format_elapsed_is_a_string(clock):
    bar, _ = make_bar(show_elapsed=True)
    clock.advance(12)
    assert isinstance(bar.format_elapsed(), str)


def test_elapsed_rendered_in_info_section(clock):
    bar, f = make_bar(
        show_elapsed=True, show_eta=False, show_percent=False, show_pos=False
    )
    clock.advance(9)
    bar.render_progress()
    out = f.getvalue()
    assert "00:09" in out
    assert "[" in out


def test_elapsed_comes_after_position_and_percent(clock):
    bar, f = make_bar(
        show_elapsed=True, show_eta=False, show_percent=True, show_pos=True
    )
    clock.advance(9)
    bar.render_progress()
    out = f.getvalue()
    assert out.index("0/10") < out.index("0%")
    assert out.index("0%") < out.index("00:09")


def test_elapsed_comes_before_item_show_func(clock):
    bar, f = make_bar(
        show_elapsed=True,
        show_eta=False,
        show_percent=False,
        show_pos=False,
        item_show_func=lambda item: "item-value",
    )
    clock.advance(9)
    bar.render_progress()
    out = f.getvalue()
    assert "00:09" in out
    assert "item-value" in out
    assert out.index("00:09") < out.index("item-value")


def test_final_render_contains_elapsed(clock):
    bar, f = make_bar(show_elapsed=True, show_eta=False)
    clock.advance(42)
    with bar:
        for _ in bar:
            pass
    out = f.getvalue()
    assert "00:42" in out


def test_show_elapsed_only_adds_elapsed_token(clock):
    bar_off, f_off = make_bar(
        show_elapsed=False, show_eta=False, show_percent=True, show_pos=True
    )
    bar_on, f_on = make_bar(
        show_elapsed=True, show_eta=False, show_percent=True, show_pos=True
    )
    bar_off.render_progress()
    bar_on.render_progress()
    line_off = f_off.getvalue()
    line_on = f_on.getvalue()
    assert line_off != line_on
    # The only difference is the appended elapsed token.
    assert line_on == line_off + "  00:00"


def test_no_elapsed_text_when_disabled(clock):
    bar, f = make_bar(show_eta=False)
    clock.advance(30)
    bar.render_progress()
    out = f.getvalue()
    assert re.search(r"\d{1,2}:\d{2}", out) is None


def test_length_none_iterable(clock):
    f = StringIO()

    def gen():
        yield 1
        yield 2

    bar = ProgressBar(
        iterable=gen(),
        file=f,
        show_elapsed=True,
        show_eta=False,
        bar_template=DEFAULT_TEMPLATE,
    )
    bar.is_hidden = False
    assert bar.length is None
    clock.advance(9)
    bar.render_progress()
    out = f.getvalue()
    assert "00:09" in out


def test_zero_length_iterable(clock):
    f = StringIO()
    bar = ProgressBar(
        iterable=[],
        file=f,
        show_elapsed=True,
        show_eta=False,
        bar_template=DEFAULT_TEMPLATE,
    )
    bar.is_hidden = False
    assert bar.length == 0
    bar.render_progress()
    out = f.getvalue()
    assert "[" in out
    assert "00:00" in out


def test_hidden_bar_only_writes_label(clock):
    f = StringIO()
    bar = ProgressBar(iterable=range(3), file=f, label="loading", show_elapsed=True)
    assert bar.is_hidden
    with bar:
        for _ in bar:
            pass
    out = f.getvalue()
    assert "loading" in out
    assert "[" not in out
    assert "00:" not in out


def test_hidden_bar_without_label_renders_no_bar(clock):
    f = StringIO()
    bar = ProgressBar(iterable=range(3), file=f, show_elapsed=True)
    assert bar.is_hidden
    with bar:
        for _ in bar:
            pass
    out = f.getvalue()
    assert "[" not in out
    assert "00:" not in out
    # No bar/info content is emitted; at most a bare newline for the label.
    assert out.strip() == ""


def test_update_min_steps_does_not_reset_elapsed(clock):
    bar, f = make_bar(show_elapsed=True, show_eta=False, update_min_steps=5)
    clock.advance(30)
    bar.update(2)
    clock.advance(30)
    bar.update(4)
    out = f.getvalue()
    # Elapsed is measured from construction (60s), not reset by updates.
    assert "01:00" in out


def test_elapsed_survives_multiple_renders(clock):
    bar, f = make_bar(
        show_elapsed=True, show_eta=False, show_percent=False, show_pos=False
    )
    clock.advance(5)
    bar.render_progress()
    clock.advance(10)
    bar.render_progress()
    out = f.getvalue()
    assert "00:05" in out
    assert "00:15" in out
