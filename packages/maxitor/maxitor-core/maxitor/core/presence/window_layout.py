"""Data-only window layout shared by existing and new same-origin panels."""

import re
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Coordinate = Annotated[float, Field(ge=-1_000_000, le=1_000_000, allow_inf_nan=False)]
Index = Annotated[int, Field(ge=0, lt=192)]
PaintValue = Annotated[str, Field(min_length=1, max_length=200)]

# Match the longhands in @maxitor/panel/windows. No CSS resource or selector grammar.
_LENGTHS = r"(?:normal|auto|(?:-?\d{1,5}(?:\.\d+)?(?:px|%)? ?){1,4})"
_COLOR = r"rgba?\([\d., ]{1,64}\)"
_LINE = rf"\d{{1,3}}(?:\.\d+)?px (?:solid|dotted|dashed|double) {_COLOR}"
_OVERFLOW = r"hidden|auto|scroll|visible|clip"
_PAINT = {
    "color": _COLOR, "backgroundColor": _COLOR,
    "outline": rf"{_COLOR} (?:auto|solid|dotted|dashed|double) \d{{1,3}}(?:\.\d+)?px",
    "appearance": r"none|auto",
    "borderTop": _LINE, "borderRight": _LINE, "borderBottom": _LINE, "borderLeft": _LINE,
    "borderRadius": _LENGTHS, "padding": _LENGTHS, "lineHeight": _LENGTHS, "letterSpacing": _LENGTHS,
    "fontSize": _LENGTHS, "outlineOffset": _LENGTHS, "fontWeight": r"\d{1,4}",
    "fontStyle": r"normal|italic|oblique", "fontFamily": r"""[\w, '"-]{1,200}""",
    "textAlign": r"start|end|left|center|right|justify", "whiteSpace": r"normal|pre|pre-wrap|pre-line|nowrap|break-spaces",
    "overflowWrap": r"normal|break-word|anywhere", "overflowX": _OVERFLOW, "overflowY": _OVERFLOW,
    "textTransform": r"uppercase|lowercase|capitalize|none", "opacity": r"0(?:\.\d+)?|1",
    "boxShadow": r"(?:rgba?\([\d., ]+\)(?: -?[\d.]+px){2,4}(?: inset)?(?:, |$)){1,4}",
    "resize": r"none|both|horizontal|vertical",
}


class WindowBox(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    rect: list[Coordinate] = Field(min_length=4, max_length=4)
    scroll: list[Coordinate] | None = Field(default=None, min_length=2, max_length=2)
    parent: Index | None = None
    paint: Index | None = None
    field: Index | None = None
    placeholder: str | None = Field(default=None, max_length=160)
    kind: Literal["dialog", "menu", "editor", "native", "box", "field", "button"]
    title: str | None = Field(default=None, max_length=160)
    text: str | None = Field(default=None, max_length=512)
    disabled: bool | None = None
    scrim: bool | None = None
    centered: bool | None = None
    viewport: int | None = Field(default=None, ge=1, le=32768)
    extent: float | None = Field(default=None, ge=0, le=32768, allow_inf_nan=False)


class WindowLayout(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1]
    boxes: list[WindowBox] = Field(min_length=1, max_length=192)
    paints: list[dict[str, PaintValue]] = Field(max_length=64)

    def _validate_paints(self) -> None:
        for paint in self.paints:
            for key, value in paint.items():
                if key not in _PAINT or not re.fullmatch(_PAINT[key], value, re.ASCII):
                    raise ValueError("Unsupported appearance")

    @model_validator(mode="after")
    def bounded_tree(self) -> Self:
        self._validate_paints()
        roots = 0
        depths: list[int] = []
        for box in self.boxes:
            if not all(0 <= length <= 32768 for length in box.rect[2:]):
                raise ValueError("Invalid dimensions")
            if box.paint is not None and box.paint >= len(self.paints):
                raise ValueError("Unknown appearance")
            if (box.field is not None) != (box.kind == "field") or (box.kind == "field" and box.text is not None):
                raise ValueError("Invalid field reference")
            root = box.kind in ("dialog", "menu", "editor", "native")
            if root != (box.parent is None):
                raise ValueError("Invalid window root")
            if box.parent is None:
                roots += 1
                if roots > 12:
                    raise ValueError("Too many windows")
                depths.append(1)
            else:
                if box.parent >= len(depths) or depths[box.parent] >= 24:
                    raise ValueError("Invalid window hierarchy")
                if self.boxes[box.parent].kind in ("field", "native"):
                    raise ValueError("Invalid container")
                depths.append(depths[box.parent] + 1)
        return self
