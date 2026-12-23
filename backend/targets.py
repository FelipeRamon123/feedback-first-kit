"""Validated, inert selection metadata; never execute or evaluate CSS selectors."""
import hashlib, json, os, re
from pathlib import Path

TOKEN = re.compile(r"[A-Za-z0-9_.:-]{1,100}")
SEGMENT = re.compile(r"[a-z][a-z0-9-]{0,49}:nth-of-type\([1-9][0-9]{0,5}\)")

def valid_token(value):
    return isinstance(value, str) and bool(TOKEN.fullmatch(value))

def load_targets(default):
    file = os.environ.get("FEEDBACK_TARGETS_FILE")
    if not file:
        return dict(default)
    data = json.loads(Path(file).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Target registry must be a JSON object")
    result = {}
    for key, item in data.items():
        if not valid_token(key) or not isinstance(item, dict) or not valid_token(item.get("viewId")) or not valid_token(item.get("instanceId")):
            raise ValueError("Invalid target registry entry")
        description = item.get("description", "")
        if not isinstance(description, str) or len(description) > 300:
            raise ValueError("Invalid target description")
        result[key] = (item["viewId"], item["instanceId"], description)
    return result

def selected_id(view, selector):
    return "visual:" + hashlib.sha256((view+"\n"+selector).encode()).hexdigest()[:32]

REGION_FIELDS = {"x", "y", "width", "height", "viewportWidth", "viewportHeight", "scrollX", "scrollY"}

def normalize_region(region):
    """Serialize bounded viewport coordinates. Coordinates are inert, never page content."""
    if not isinstance(region, dict) or set(region) != REGION_FIELDS or any(type(v) is not int for v in region.values()):
        raise ValueError("Invalid region")
    x, y, w, h = (region[k] for k in ("x", "y", "width", "height"))
    vw, vh = region["viewportWidth"], region["viewportHeight"]
    if not (1 <= vw <= 32768 and 1 <= vh <= 32768 and 0 <= x < vw and 0 <= y < vh
            and 1 <= w <= vw-x and 1 <= h <= vh-y
            and abs(region["scrollX"]) <= 10000000 and abs(region["scrollY"]) <= 10000000):
        raise ValueError("Invalid region bounds")
    return json.dumps(region, sort_keys=True, separators=(",", ":"))

def resolve(obj, registry, visual, revision):
    if not isinstance(obj, dict):
        raise ValueError("Invalid report")
    component = obj.get("componentId")
    if not valid_token(component):
        raise ValueError("Invalid component")
    sel = obj.get("selection")
    if sel is None:
        if component not in registry:
            raise ValueError("Unknown registered component")
        view, instance, desc = registry[component]
        return component, instance, view, revision, None, desc
    if not visual or not isinstance(sel, dict) or set(sel) not in ({"viewId", "selector", "anchor"}, {"viewId", "selector", "anchor", "region"}):
        raise ValueError("Invalid visual selection")
    view, selector, anchor = sel["viewId"], sel["selector"], sel["anchor"]
    region = normalize_region(sel["region"]) if "region" in sel else None
    if not valid_token(view) or not isinstance(selector, str) or not 1 <= len(selector) <= 800:
        raise ValueError("Invalid selector")
    segments = selector.split(" > ")
    if not 1 <= len(segments) <= 32 or not all(SEGMENT.fullmatch(s) for s in segments):
        raise ValueError("Invalid structural path")
    if anchor is not None and not valid_token(anchor):
        raise ValueError("Invalid semantic anchor")
    expected = anchor or selected_id(view, selector)
    if component != expected:
        raise ValueError("Mismatched component")
    if component in registry:
        declared_view, instance, desc = registry[component]
        return component, instance, declared_view, revision, (view, selector, anchor, region), desc
    return component, component, view, revision, (view, selector, anchor, region), "Selected UI area (no page content collected)" if region else "Selected UI element (no page content collected)"
