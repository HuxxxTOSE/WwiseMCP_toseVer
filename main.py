"""Wwise MCP Server — exposes WAAPI operations as MCP tools."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _configure_logging() -> None:
    """File logging (ported from Wwise-MCP-1.0). Writes next to the exe when
    frozen, otherwise beside this file. Never logs to stdout — that channel is
    reserved for the MCP stdio transport."""
    log_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) \
        else Path(__file__).resolve().parent
    handler = RotatingFileHandler(
        log_dir / "WwiseMCP.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8"
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s [%(filename)s:%(lineno)d] %(message)s",
        handlers=[handler],
    )


_configure_logging()

from server import mcp

import tools.WaapiLib
import tools.UserDefineLib

if getattr(sys, "frozen", False):
    RESOURCES_DIR = Path(sys._MEIPASS) / "resources"
else:
    RESOURCES_DIR = Path(__file__).parent / "resources"

_RESOURCE_FILES: tuple[tuple[str, str, str], ...] = (
    (
        "wwise://references/object-nodeType",
        "object_nodeType.json",
        "`<nodeType>` tags in object paths and type names when creating objects",
    ),
    (
        "wwise://references/object-properties-and-references",
        "object_type_basicPropertiesAndReferences.json",
        "Common property and reference expressions for WAQL and return_options",
    ),
    (
        "wwise://references/waql-query-expressions",
        "waql_grammar.json",
        "WAQL grammar and query expressions",
    ),
    (
        "wwise://references/object-set-examples",
        "object_set_examples.json",
        "set_objects `objects` payload shape and nested examples",
    ),
    (
        "wwise://references/object-stateProperties",
        "object_stateProperties.json",
        "Property names usable as state columns on the States tab",
    ),
)

###########################################################
# Globals
###########################################################


@mcp.prompt(
    name="wwise_object_workflow",
    title="Wwise object ops: read reference resources first",
    description="Before get_objects, create_object, set_objects, import_audio_files, etc., fetch wwise://references/* via MCP.",
)
def wwise_object_workflow() -> str:
    lines = [
        "For **object hierarchy, properties, batch set, audio import, and WAQL** with this Wwise MCP server, prepare context in this order:",
        "",
        "## 1. Required MCP resources (URIs)",
        "",
        "Before calling object-related tools, read these URIs with the client MCP resource APIs, or run the "
        "`wwise_reference_full_context` prompt on this server to inject full JSON in one shot:",
        "",
    ]
    for uri, _fn, hint in _RESOURCE_FILES:
        lines.append(f"- `{uri}` — {hint}")
    lines.extend(
        [
            "",
            "## 2. Type-specific property names",
            "",
            "Resources cover common fields only. For a concrete Wwise object type, call "
            "`wwise_object` with action `get_object_property_and_reference_names` (pass `classId` or a sample `object` path/GUID).",
            "For override switches and property metadata, use `wwise_object` action `get_object_property_info`.",
            "",
            "## 3. Suggested tool order",
            "",
            "1. `wwise_misc` action `ping_waapi` — confirm Wwise is running and External Control is enabled.",
            "2. `get_objects` with WAQL to resolve GUIDs (use `take n` on large sets; there is no `limit`).",
            "3. Before edits, align on `@` accessors and references (see object-set-examples and object-properties-and-references).",
            "4. Prefer `set_objects` for batch updates.",
            "",
            "## 4. WAQL notes",
            "",
            "Pagination uses `take` / `skip`, not `limit`. Unbounded queries (e.g. all Events) can be huge—always limit columns and row count.",
        ]
    )
    return "\n".join(lines)


@mcp.prompt(
    name="wwise_before_set_objects",
    title="Before set_objects: examples and node types",
    description="Before set_objects, load object-set-examples and object-nodeType (and property-name tools as needed).",
)
def wwise_before_set_objects() -> str:
    return "\n".join(
        [
            "Before calling **set_objects**, read:",
            "",
            "1. `wwise://references/object-set-examples` — canonical `objects` list shape, `@Property` / `@Reference` / nested `children`.",
            "2. `wwise://references/object-nodeType` — how to write tags such as `<Random Container>` in import paths or create hierarchies.",
            "3. If States columns matter: `wwise://references/object-stateProperties`.",
            "",
            "If fields for a type are still unclear, call `wwise_object` action `get_object_property_and_reference_names`; for override-style properties, also "
            "`wwise_object` action `get_object_property_info`.",
        ]
    )


@mcp.prompt(
    name="wwise_before_waql",
    title="Before WAQL / get_objects: grammar and return fields",
    description="Before building WAQL or return_options, read waql-query-expressions and object-properties-and-references.",
)
def wwise_before_waql() -> str:
    return "\n".join(
        [
            "Before writing **WAQL** or **get_objects** `return_options`, read:",
            "",
            "1. `wwise://references/waql-query-expressions` — grammar and expressions.",
            "2. `wwise://references/object-properties-and-references` — property/reference paths usable in queries and return lists.",
            "",
            "Practice: GUIDs are safer than long paths; use `take`/`skip` on large results; avoid unconstrained full-table queries like bare `$ from type Event`.",
        ]
    )


@mcp.prompt(
    name="wwise_reference_full_context",
    title="Inject all Wwise reference JSON",
    description="Embeds all five built-in reference JSON files as conversation context (large; use when skipping per-URI fetches).",
)
def wwise_reference_full_context() -> list[dict[str, str | dict]]:
    out: list[dict[str, str | dict]] = []
    for uri, filename, hint in _RESOURCE_FILES:
        path = RESOURCES_DIR / filename
        text = path.read_text(encoding="utf-8")
        body = f"## {hint}\n**URI:** `{uri}`\n**File:** `{filename}`\n\n```json\n{text}\n```"
        out.append({"role": "user", "content": body})
    return out


@mcp.resource("wwise://references/object-nodeType", mime_type="application/json")
def object_nodeType_reference() -> str:
    """Format of each wwise object type for creating object in path params."""
    return (RESOURCES_DIR / "object_nodeType.json").read_text(encoding="utf-8")


@mcp.resource("wwise://references/object-properties-and-references", mime_type="application/json")
def object_basicPropertiesAndReferences_reference() -> str:
    """Common properties and references available on Wwise objects, including references to other objects, and properties of the object itself.
    These are accessors usable in WAQL queries and WAAPI return options. The expression can be the following examples:
        - <reference> e.g. parent
        - <reference>.<reference> e.g. parent.parent
        - <reference>.<reference>......
        - <property> e.g. name
        - <property(dict)>.<key> e.g. duration.min
        - <reference>.<property> e.g. descendants.audioSourceTrimValues, randomizer("volume").min
        - <reference>.<reference>......<property>
    For type-specific properties list, use get_object_property_and_reference_names tool."""
    return (RESOURCES_DIR / "object_type_basicPropertiesAndReferences.json").read_text(encoding="utf-8")


@mcp.resource("wwise://references/waql-query-expressions", mime_type="application/json")
def waql_queryExpressions_reference() -> str:
    """WAQL query expressions reference doc.
    See resource wwise://references/object-properties-and-references for available references and properties in query.
    """
    return (RESOURCES_DIR / "waql_grammar.json").read_text(encoding="utf-8")


@mcp.resource("wwise://references/object-set-examples", mime_type="application/json")
def object_set_examples_reference() -> str:
    """Examples of objects dict for set_objects tool."""
    return (RESOURCES_DIR / "object_set_examples.json").read_text(encoding="utf-8")


@mcp.resource("wwise://references/object-stateProperties", mime_type="application/json")
def object_state_properties_reference() -> str:
    """Properties that can be used for object's states (visible columns selected in the object's States tab)."""
    return (RESOURCES_DIR / "object_stateProperties.json").read_text(encoding="utf-8")


if __name__ == "__main__":
    mcp.run(transport="stdio")
