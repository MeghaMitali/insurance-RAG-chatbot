import re
from collections.abc import Collection


_BRACKETED_TEXT = re.compile(r"\[([^\[\]]*)\]")
_CITATION_ID = re.compile(r"S[1-9]\d*")


def citations_are_valid(
    answer: str,
    source_ids: Collection[str],
    *,
    require_citation: bool,
) -> bool:
    allowed_ids = set(source_ids)
    found_ids: set[str] = set()

    for match in _BRACKETED_TEXT.finditer(answer):
        citation = match.group(1).strip()
        if citation[:1].casefold() != "s":
            continue
        if _CITATION_ID.fullmatch(citation) is None or citation not in allowed_ids:
            return False
        found_ids.add(citation)

    return not require_citation or bool(found_ids)
