"""A source declares its discovery boundary and optional collection features."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from .access import Access
from .models import Event, Scope


@dataclass(frozen=True)
class Source:
    collect: Callable[[Access, Scope], Iterator[Event]]
    allowed: Callable[[str], bool]
    extent: str
    features: tuple[str, ...] = ()
    version: str = "1.0"
    sampleable: bool = True
