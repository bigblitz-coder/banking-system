import json
from datetime import datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from uuid import UUID


def write_json(path: Path, data: object) -> None:
    text = json.dumps(data, default=serialize, ensure_ascii=False, indent=2)
    path.write_text(text + "\n", encoding="utf-8")


def serialize(value: object) -> str:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (UUID, Decimal)):
        return str(value)
    raise TypeError(f"Cannot serialize {type(value).__name__}")
