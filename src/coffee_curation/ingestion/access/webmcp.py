"""Read-only, same-document WebMCP tool calls."""

import json
import re
from typing import TYPE_CHECKING

from pydantic import JsonValue

from ..models import Attempt, Payload, now
from ..repository import digest
from .http import Access, AccessError

if TYPE_CHECKING:
    from playwright.sync_api import Page

# Resolve the handle on every call. Registrations can change after navigation.
_TOOL = """async ({name, args, types, required}) => {
    const ctx = document.modelContext;
    if (!ctx?.getTools || !ctx.executeTool) return null;
    const tools = (await ctx.getTools()).filter(t =>
        t.origin === location.origin && (t.source ?? t.window ?? window) === window &&
        (t.name === name || t.name.startsWith(name+'__')) &&
        t.annotations?.readOnlyHint === true && !t.annotations?.consequentialHint &&
        Object.entries(types).every(([k, type]) => t.inputSchema?.properties?.[k]?.type === type) &&
        required.every(k => t.inputSchema?.required?.includes(k)));
    if (tools.length !== 1) return null;
    const tool=tools[0];
    const result=await ctx.executeTool(tool,args,{signal:AbortSignal.timeout(30000)});
    return {result, schema:JSON.stringify(tool.inputSchema)};
}"""


def invoke(
    page: "Page",
    access: Access,
    url: str,
    *,
    name: str,
    args: dict[str, JsonValue],
    types: dict[str, str],
    required: list[str],
) -> Payload:
    from playwright.sync_api import Error

    page.wait_for_function(
        """async name => !!document.modelContext?.getTools &&
        (await document.modelContext.getTools()).some(t => t.name === name || t.name.startsWith(name+'__'))""",
        arg=name,
    )
    attempts = []
    for n in (1, 2):
        try:
            with access.slot(url):
                if page.url != url:
                    raise AccessError("unexpected-page")
                started = now()
                result = page.evaluate(
                    _TOOL,
                    {"name": name, "args": args, "types": types, "required": required},
                )
        except Error as e:
            if n == 1 and re.search("stale|unregistered|not registered", str(e), re.I):
                attempts.append(Attempt(n=n, at=started, result="stale"))
                continue
            raise
        if not result or result["result"] is None or page.url != url:
            raise AccessError("tool-unavailable")
        value = result["result"]
        raw = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        attempts.append(Attempt(n=n, at=started, result="returned"))
        return Payload(
            raw.encode(),
            "application/json",
            {
                "url": url,
                "tool": name,
                "args": args,
                "schema_sha256": digest(result["schema"].encode()),
                "serialization": "string" if isinstance(value, str) else "json",
            },
            attempts,
            "tool-result",
            "webmcp",
        )
    raise AccessError("tool-unavailable")
