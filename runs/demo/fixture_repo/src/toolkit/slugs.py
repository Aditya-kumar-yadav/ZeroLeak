import re


def normalize_slug(text: str) -> str:
    cleaned = re.sub(r'[^a-z0-9]+', '-', text.strip().lower()).strip('-')
    if not cleaned:
        raise ValueError('empty slug')
    return cleaned
