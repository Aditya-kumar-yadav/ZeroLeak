# Add progress bar update and finish lifecycle callbacks

Add optional lifecycle callbacks to Click's progress bar so callers can observe progress updates and completion without depending on terminal rendering.

## Public API

`click.progressbar(...)` and `click._termui_impl.ProgressBar.__init__` gain two new keyword-only-style parameters (both default to `None`):

```python
on_update: t.Optional[t.Callable[[t.Optional[V], float], None]] = None
on_finish: t.Optional[t.Callable[[], None]] = None
```

- `on_update(current_item, pct)` is called after a progress update has advanced the bar and performed a render.
  - `current_item` is the current item (`None` for manual `bar.update(...)` calls that do not supply one).
  - `pct` is the current percentage as a float, i.e. the value of `bar.pct` at that moment (including when `length=None`).
- `on_finish()` is invoked exactly once by the finish lifecycle (whether via `finish()` or `__exit__`), including for an empty iterable.
- When iterating a progress bar, `on_update` receives the yielded item as `current_item` for each rendered progress update.

## Behavior requirements

- `on_update` is invoked only when an update actually crosses the `update_min_steps` threshold and a render happens. Updates skipped below the threshold must not invoke `on_update`.
- `on_finish` must never be invoked more than once. Repeated `finish()` calls are no-ops after the first successful or attempted finish.
- `ProgressBar.__exit__` must ensure the finish lifecycle occurs exactly once if `finish()` has not already been invoked, even if `bar.finished` became `True` because `update()` reached `length`. It must preserve existing context-manager behavior (including rendering the finish output), and must do this even when the `with` body raises. If `finish()` was already invoked, `__exit__` must not invoke `on_finish` again.
- Callbacks are logical lifecycle notifications and must run even when the output file is not a TTY.

## Edge cases

- Manual `bar.update()` without a `current_item` passes `None` to `on_update`.
- Iterables with unknown length (`length=None`) still call `on_update` with the current `pct` value; `bar.length` remains `None` for iterables without `__len__` or `__length_hint__`.
- If `on_update` raises, the exception propagates; the update path does not call `finish()` and does not mark the bar finished (beyond the existing `pos >= length` rule).
- If `on_finish` raises, the exception propagates but the bar is marked finished first, so a subsequent `finish()` neither re-invokes `on_finish` nor re-raises.
- An empty iterable calls `on_finish` exactly once and never calls `on_update`.
- `update()` reaching `length` may set the existing `bar.finished` attribute to `True`, but does not itself call `on_finish`; the callback is invoked by the finish lifecycle (`finish()` or `__exit__`) exactly once.
- `bar.finished` is the existing boolean attribute; a successful or attempted `finish()` marks it `True` before propagating an `on_finish` exception.

## Non-goals

- Do not change bar rendering, template substitution, terminal width calculation, or file handling.
- Do not replace `item_show_func` or alter `update_min_steps` rendering rules.
- Do not add async callbacks or change `ProgressBar` public iteration behavior.
