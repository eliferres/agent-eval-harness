"""Word wrap, one of two attempts at SPEC.md."""


def wrap(text: str, width: int) -> list[str]:
    """Greedy word wrap. See SPEC.md for the rules this implements."""
    if width < 1:
        raise ValueError("width must be positive")

    chunks: list[str] = []
    for word in text.split():
        chunks.extend(word[start : start + width] for start in range(0, len(word), width))

    lines: list[str] = []
    for chunk in chunks:
        if lines and len(lines[-1]) + 1 + len(chunk) <= width:
            lines[-1] += " " + chunk
        else:
            lines.append(chunk)
    return lines
