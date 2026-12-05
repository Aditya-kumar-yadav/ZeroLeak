# Add max_length to normalize_slug

Update `normalize_slug(text: str, max_length: int | None = None) -> str` in `src/toolkit/slugs.py`. Raise `ValueError` ('positive' if `max_length <= 0`, 'empty' if empty after slicing) and strip trailing `-`.
