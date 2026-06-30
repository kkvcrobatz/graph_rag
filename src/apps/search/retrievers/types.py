from dataclasses import dataclass, field
from typing import Any


@dataclass
class RetrievalResult:
    source_id: str
    source_type: str
    score: float
    content: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

