from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel


SchemaT = TypeVar("SchemaT", bound=BaseModel)


class AIProvider(ABC):
    name: str
    model: str

    @abstractmethod
    def generate_structured(self, prompt: str, schema: type[SchemaT]) -> SchemaT:
        """Generate and validate one structured response."""
