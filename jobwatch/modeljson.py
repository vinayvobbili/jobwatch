"""Reading a model's JSON reply: found in the reply's text, then checked by a small pydantic model.

A model's reply is untrusted text. Each caller declares the shape it asked for as a pydantic model next to its own
code; `read` finds the JSON object in the reply (text around it, such as a code fence or a sentence before it, is let
through) and returns the model, or None when there is no JSON, it isn't an object, or it doesn't fit: the same as a
failed call. Unknown fields are ignored; wrong types in a field that is declared are refused.

`Kept(Item)` is for a list of items where one bad item shouldn't cost the others (a verdict per requirement): items
that don't fit are dropped, a value that isn't a list is refused.
"""
from __future__ import annotations

import json
from typing import Annotated, Any, TypeVar

from pydantic import BaseModel, BeforeValidator, TypeAdapter, ValidationError, WrapValidator

M = TypeVar("M", bound=BaseModel)


def _text(value: Any) -> str:
    if isinstance(value, (list, dict)):
        raise ValueError("text expected")
    return "" if value is None else str(value)


# A text field the model may leave out or null: None is "", a number is read as the text it prints as, a list or an
# object is refused.
Text = Annotated[str, BeforeValidator(_text)]


def Kept(item: Any) -> Any:
    """A list of `item`s (a type or a model) that keeps those that fit and drops the rest; not a list: refused."""
    adapter = TypeAdapter(item)

    def keep(value: Any, handler):
        if not isinstance(value, list):
            raise ValueError("not a list")
        good = []
        for each in value:
            try:
                good.append(adapter.validate_python(each))
            except ValidationError:
                continue
        return good

    return Annotated[list[Any], WrapValidator(keep)]


def span(reply: str, opener: str = "{", closer: str = "}") -> str | None:
    """The reply's text from its first `opener` to its last `closer`, or None."""
    text = reply or ""
    start, end = text.find(opener), text.rfind(closer)
    return text[start:end + 1] if 0 <= start < end else None


def read(reply: str, model: type[M], whole: bool = False) -> M | None:
    """The JSON object in a model's reply as `model`, or None (no JSON, not an object, or not the shape asked for).
    `whole`: the reply is the JSON and nothing else (a program's output, not a model's prose)."""
    found = (reply or "").strip() if whole else span(reply)
    if not found:
        return None
    try:
        return model.model_validate(json.loads(found))
    except ValueError:  # bad JSON, and pydantic's ValidationError, which is one
        return None


def read_list(reply: str, item: type[M]) -> list[M] | None:
    """The JSON array in a model's reply as a list of `item`s (those that don't fit are dropped), or None when
    there is no array."""
    found = span(reply, "[", "]")
    if found is None:
        return None
    try:
        raw = json.loads(found)
    except ValueError:
        return None
    if not isinstance(raw, list):
        return None
    return TypeAdapter(Kept(item)).validate_python(raw)
