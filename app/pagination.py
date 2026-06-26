from __future__ import annotations

from typing import Annotated

from fastapi import Query


PageLimit = Annotated[int, Query(ge=1, le=100)]
PageOffset = Annotated[int, Query(ge=0, le=100000)]
SearchText = Annotated[str | None, Query(max_length=100)]


def validated_sort(value: str, allowed: set[str], default: str) -> str:
    return value if value in allowed else default
