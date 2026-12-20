from __future__ import annotations

from html_evidence_types import JsonObject
from html_evidence_values import _object, _objects, _text, require


def _validate_epoch_projection_context(context: JsonObject, projection: JsonObject) -> None:
    """Bind an authenticated projection to the actual transported context."""
    from html_performance_epoch_reuse import _inventory_digest

    declared = _object(projection.get("declared"), "epoch declared inputs")
    require(declared.get("tool_context") == context.get("toolContext"),
            "epoch projection tool context differs")
    rows = _objects(context.get("inputs"), "epoch context inputs")
    indexed = {_text(row.get("path"), "epoch context path"): row for row in rows}
    require(len(indexed) == len(rows), "duplicate epoch context input")
    known: set[str] = set()
    for group in ("workers", "inputs", "resources", "fonts"):
        for pin_value in _object(declared.get(group), "epoch " + group).values():
            pin = _object(pin_value, "epoch input pin")
            path = _text(pin.get("path"), "epoch input path")
            row = indexed.get(path)
            require(row is not None and row.get("exists") is True
                    and row.get("sha256") == pin.get("sha256"),
                    "epoch projection input context differs")
            known.add(path)
    for value in _object(projection.get("operational_pins"), "epoch operational pins").values():
        pin = _object(value, "epoch operational pin")
        path = _text(pin.get("path"), "epoch operational path")
        row = indexed.get(path)
        require(row is None or row.get("exists") is True and row.get("sha256") == pin.get("sha256"),
                "epoch operational context differs")
        known.add(path)
    unknown = [row for row in rows if _text(row.get("path"), "epoch context path") not in known]
    unknown.sort(key=lambda row: _text(row.get("path"), "epoch context path"))
    require(projection.get("unclassified_context_digest") == _inventory_digest(unknown),
            "epoch projection unclassified context differs")


def fixed_source_pair(expected: JsonObject) -> JsonObject:
    pair = _object(expected.get("sourcePair"), "source pair")
    return (_object(pair.get("epochSourcePair"), "fixed epoch source pair")
            if pair.get("schema") == "krr-html-performance-source-epoch-v3" else pair)
