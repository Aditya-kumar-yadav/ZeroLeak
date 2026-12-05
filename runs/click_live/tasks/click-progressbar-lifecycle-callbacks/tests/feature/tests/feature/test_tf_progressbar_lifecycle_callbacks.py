import io

import pytest

import click
from click._termui_impl import ProgressBar


class _TTYStringIO(io.StringIO):
    """A text stream that reports itself as a terminal."""

    def isatty(self) -> bool:
        return True


class _NoLength:
    """An iterable with no ``__len__`` or ``__length_hint__``."""

    def __init__(self, items):
        self.items = list(items)

    def __iter__(self):
        return iter(self.items)


def test_manual_update_and_finish_callbacks():
    updates = []
    finishes = []

    with click.progressbar(
        length=4,
        file=_TTYStringIO(),
        on_update=lambda item, pct: updates.append((item, pct)),
        on_finish=lambda: finishes.append(1),
    ) as bar:
        bar.update(1)
        bar.update(1)
        bar.finish()

    assert len(updates) == 2
    assert all(item is None for item, _ in updates)
    assert updates[0][1] == pytest.approx(0.25)
    assert updates[1][1] == pytest.approx(0.5)
    assert finishes == [1]


def test_progress_bar_constructor_accepts_callbacks():
    updates = []
    finishes = []

    bar = ProgressBar(
        [1, 2, 3],
        file=_TTYStringIO(),
        on_update=lambda item, pct: updates.append((item, pct)),
        on_finish=lambda: finishes.append(1),
    )

    assert isinstance(bar, ProgressBar)

    with bar:
        for _ in bar:
            pass

    assert [item for item, _ in updates] == [1, 2, 3]
    assert finishes == [1]


def test_iterable_completion_calls_update_per_item_and_finish_once():
    updates = []
    finishes = []

    with click.progressbar(
        ["a", "b", "c"],
        file=_TTYStringIO(),
        on_update=lambda item, pct: updates.append((item, pct)),
        on_finish=lambda: finishes.append(1),
    ) as bar:
        for _ in bar:
            pass

    assert [item for item, _ in updates] == ["a", "b", "c"]
    assert updates[-1][1] == pytest.approx(1.0)
    assert finishes == [1]


def test_empty_iterable_calls_finish_once_and_never_calls_update():
    calls = []

    with click.progressbar(
        [],
        file=_TTYStringIO(),
        on_update=lambda item, pct: calls.append("update"),
        on_finish=lambda: calls.append("finish"),
    ) as bar:
        for _ in bar:
            pass

    assert calls == ["finish"]


def test_update_min_steps_skips_update_callbacks_below_threshold():
    updates = []

    with click.progressbar(
        length=10,
        update_min_steps=3,
        file=_TTYStringIO(),
        on_update=lambda item, pct: updates.append((item, pct)),
    ) as bar:
        bar.update(1)
        bar.update(1)
        assert updates == []

        bar.update(1)
        assert len(updates) == 1
        assert updates[0][1] == pytest.approx(0.3)

        bar.update(2)
        assert len(updates) == 1

        bar.update(1)
        assert len(updates) == 2
        assert updates[1][1] == pytest.approx(0.6)


def test_context_manager_exit_finishes_unfinished_bar_once():
    finishes = []

    with click.progressbar(
        length=5,
        file=_TTYStringIO(),
        on_finish=lambda: finishes.append(1),
    ) as bar:
        bar.update(2)

    assert finishes == [1]


def test_context_manager_exit_finishes_after_update_reaches_length():
    finishes = []

    bar = click.progressbar(
        length=3,
        file=_TTYStringIO(),
        on_finish=lambda: finishes.append(1),
    )

    with bar:
        bar.update(3)
        assert bar.finished is True
        assert finishes == []

    assert finishes == [1]


def test_context_manager_exit_still_finishes_on_body_exception():
    finishes = []

    with pytest.raises(RuntimeError):
        with click.progressbar(
            length=5,
            file=_TTYStringIO(),
            on_finish=lambda: finishes.append(1),
        ) as bar:
            raise RuntimeError("boom")

    assert finishes == [1]


def test_unknown_length_update_callback_receives_current_pct():
    updates = []

    bar = click.progressbar(
        _NoLength([1, 2, 3]),
        file=_TTYStringIO(),
        on_update=lambda item, pct: updates.append((item, pct)),
    )

    assert bar.length is None

    bar.update(1)

    assert len(updates) == 1
    assert updates[0][0] is None
    assert updates[0][1] == pytest.approx(bar.pct)


def test_on_update_exception_propagates_without_finishing_bar():
    finishes = []

    def boom(item, pct):
        raise RuntimeError("update failed")

    bar = click.progressbar(
        length=5,
        file=_TTYStringIO(),
        on_update=boom,
        on_finish=lambda: finishes.append(1),
    )

    with pytest.raises(RuntimeError):
        bar.update(1)

    assert bar.finished is False
    assert finishes == []


def test_on_finish_exception_propagates_and_prevents_second_call():
    calls = []

    def boom():
        calls.append(1)
        raise RuntimeError("finish failed")

    bar = click.progressbar(length=2, file=_TTYStringIO(), on_finish=boom)

    with pytest.raises(RuntimeError):
        bar.finish()

    assert bar.finished is True
    assert calls == [1]

    # A subsequent finish() must neither re-invoke on_finish nor re-raise.
    bar.finish()
    assert calls == [1]


def test_callbacks_run_when_output_is_not_a_tty():
    updates = []
    finishes = []

    out = io.StringIO()
    assert not out.isatty()

    with click.progressbar(
        length=4,
        file=out,
        on_update=lambda item, pct: updates.append((item, pct)),
        on_finish=lambda: finishes.append(1),
    ) as bar:
        bar.update(1)
        bar.update(1)

    assert len(updates) == 2
    assert [item for item, _ in updates] == [None, None]
    assert finishes == [1]
