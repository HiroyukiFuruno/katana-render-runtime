from __future__ import annotations

import math
from pathlib import Path
from html_evidence_pointer import _catalog_pointer_stream
from html_evidence_types import JsonObject
from html_evidence_values import _integer, _numeric, _object, _objects, _text, digest, require


def navigation_clicks(evidence: JsonObject, steps: list[JsonObject]) -> list[JsonObject]:
    require(evidence.get("delivery") == "session-load"
            and set(evidence) == {
                "schema", "kind", "status", "sourceSha256Before", "sourceSha256After",
                "preFrame", "postFrame", "target", "state", "steps", "delivery", "links",
            }
            and evidence.get("status") == "observed"
            and evidence.get("sourceSha256Before") == evidence.get("sourceSha256After"),
            "all-TOC operation evidence is not bound to one fresh fixture source")
    links = _objects(evidence.get("links"), "catalog TOC link")
    require(len(links) == 3 and [link.get("destination") for link in links] == ["#a", "#b", "#c"],
            "all-TOC evidence does not contain the exact ordered three links")
    traces = [_objects(link.get("pointerTrace"), "TOC pointer trace") for link in links]
    require(all(len(trace) == 3 for trace in traces),
            "TOC link is missing its nested actual pointer trace")
    flattened = [step for trace in traces for step in trace]
    require(steps == flattened, "all-TOC top-level steps differ from nested link traces")
    previous_hash: str | None = None
    capture_paths: set[str] = set()
    target_node_ids: set[int] = set()
    for link_index, (destination, link) in enumerate(zip(("#a", "#b", "#c"), links, strict=True)):
        require(set(link) == {
            "destination", "hash", "scrollY", "capturePath", "captureSha256",
            "targetVisible", "svgPath", "svgSha256", "hashBefore", "hashAfter",
            "frame", "pointerTrace", "sourceSha256",
        }, "all-TOC link evidence fields differ")
        hash_before = _text(link.get("hashBefore"), "TOC hash before")
        require(link.get("hash") == destination and link.get("hashAfter") == destination
                and hash_before != destination
                and (previous_hash is None or hash_before == previous_hash),
                "all-TOC actual hash transition differs")
        previous_hash = destination
        require(link.get("targetVisible") is True
                and link.get("sourceSha256") == evidence.get("sourceSha256Before"),
                "all-TOC target visibility or fixture source differs")
        capture_path = _text(link.get("capturePath"), "TOC capture path")
        require(Path(capture_path).is_absolute(), "all-TOC capture path must be absolute")
        capture_paths.add(capture_path)
        digest(link.get("captureSha256"))
        scroll_y = _numeric(link.get("scrollY"), "TOC captured scroll")
        frame = _object(link.get("frame"), "TOC captured frame")
        require(set(frame) == {"generation", "contentHeight", "scrollY"}
                and _integer(frame.get("generation"), "TOC frame generation") > 0
                and math.isfinite(_numeric(frame.get("contentHeight"), "TOC content height"))
                and _numeric(frame.get("contentHeight"), "TOC content height") > 0
                and math.isfinite(scroll_y) and scroll_y >= 0
                and _numeric(frame.get("scrollY"), "TOC frame scroll") == scroll_y,
                "all-TOC actual frame/scroll evidence differs")
        for metadata_path, metadata_sha in ((link.get("svgPath"), link.get("svgSha256")),):
            require(Path(_text(metadata_path, "TOC SVG path")).is_absolute(),
                    "all-TOC SVG path must be absolute")
            digest(metadata_sha)
        first_pointer = traces[link_index][0]
        target_node = _integer(first_pointer.get("targetNodeId"), "TOC target node")
        require(target_node not in target_node_ids, "TOC links reused an actual target node")
        target_node_ids.add(target_node)
        final_pointer = traces[link_index][2]
        final_frame = _object(final_pointer.get("postFrame"), "final TOC pointer frame")
        require(final_frame.get("generation") == frame.get("generation")
                and final_frame.get("scrollY") == frame.get("scrollY"),
                "TOC screenshot frame differs from the actual final pointer frame")
    require(len(capture_paths) == 3, "all-TOC links must have separate capture files")
    return _catalog_pointer_stream(steps)
