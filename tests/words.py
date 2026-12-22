"""The words a Text of the settings app shows, for tests that compare them."""


def said(item) -> str:
    """With plain spaces: Theme.tidy keeps the last two words of a paragraph on one line."""
    return (item.property("text") or "").replace("\u00a0", " ")
