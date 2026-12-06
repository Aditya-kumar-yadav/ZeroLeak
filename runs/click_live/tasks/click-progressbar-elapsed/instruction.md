# Add elapsed-time display to progress bars

## Summary

Add an opt-in elapsed-time display to `click.progressbar` / `click._termui_impl.ProgressBar`. The elapsed time is measured with a monotonic clock starting when the progress bar object is created, and is only rendered when explicitly enabled. Existing default output must be byte-for-byte identical when the feature is disabled.

## Public API

### `click.progressbar(...)`

Add a new keyword argument:

```python
show_elapsed: bool = False
```

It must be forwarded unchanged to `_termui_impl.ProgressBar`.

### `click._termui_impl.ProgressBar.__init__(...)`

Add a matching keyword argument:

```python
show_elapsed: bool = False
```

The constructor must record a monotonic start reference (`time.monotonic()`) exactly once at construction time. The clock must be obtained through the module-level `time.monotonic` attribute of `click._termui_impl`, so that `click._termui_impl.time.monotonic` remains a patchable clock reference. Subsequent `update()`, `make_step()`, and `render_progress()` calls must never reset this reference (so update throttling via `update_min_steps` does not affect elapsed accounting).

Existing constructor keywords such as `file`, `iterable`, `bar_template`, `label`, `show_eta`, `show_percent`, `show_pos`, `item_show_func`, and `update_min_steps` remain accepted with their existing behavior.

### Existing rendering attributes

`ProgressBar.length` remains `None` for an iterable whose length cannot be determined and `0` for an empty iterable. `ProgressBar.is_hidden` remains a settable boolean indicating hidden/non-TTY rendering; setting it to `False` forces normal rendering even for a non-TTY file. These attributes must not change elapsed accounting.

### `ProgressBar.format_elapsed() -> str`

Return the elapsed time as a string based on the monotonic clock:

- Below one hour: `MM:SS` (e.g. `00:00`, `00:05`, `10:00`, `59:59`).
- At or above one hour: `H:MM:SS` (e.g. `1:00:00`, `2:02:05`, `10:00:00`).

Fractional seconds are truncated (e.g. 5.9s renders as `00:05`). The value is always a `str`.

## Rendering behavior

When `show_elapsed` is true, the elapsed string is appended to the info section, after position/percent/ETA bits and before any `item_show_func` output. The existing order of enabled info bits is unchanged: position (for example `0/10`), then percent (for example `0%`), then ETA, then elapsed, then `item_show_func` output. The elapsed string is added as a separate info bit using the existing two-space separator; no other characters in the line change. Enabling `show_elapsed` therefore adds exactly two spaces plus the elapsed token after the previously rendered info string. ETA, percent, and position formatting must not change.

The elapsed time must also be present on the final render produced when iteration completes.

When `show_elapsed` is false (the default), the rendered output must be identical to the previous behavior (no elapsed token appears anywhere).

Calls to `update()` must continue to render according to existing `update_min_steps` rules; any render they produce must show elapsed measured from construction.

## Edge cases

- Iterables whose length cannot be determined (`length is None`): elapsed still renders.
- Zero-length iterables (`length == 0`): rendering must not raise and must include the normal bar brackets and `00:00` when `show_elapsed` is true.
- Bars running longer than one hour: switch to `H:MM:SS`.
- Hidden / non-TTY bars: only the label (if any) is written; the bar, info section, and elapsed time are never rendered. If there is no label, no bar/info/elapsed content is emitted; a bare trailing newline is acceptable, so the stripped output is empty.
- `show_elapsed=False` preserves existing output.
- `update_min_steps` throttling must not reset the elapsed start.

## Non-goals

- Do not change the default bar template.
- Do not alter ETA or percent calculations.
- Do not add new dependencies.
