"""Opt-in private API for hosts that already validate business-specific targets."""
from targets import valid_token, SEGMENT, normalize_region
from report_ai import CONTEXT_MAX, units
import json

def trusted_target(obj):
    t = obj.get("target")
    if not isinstance(t, dict) or set(t) != {"componentId", "instanceId", "viewId", "revision", "selection", "metadata"}:
        raise ValueError("Invalid host target")
    component, instance, view, revision = (t[k] for k in ("componentId", "instanceId", "viewId", "revision"))
    if not all(map(valid_token, (component, instance, view, revision))):
        raise ValueError("Invalid host identity")
    selection = t["selection"]
    scope = None
    if selection is not None:
        if not isinstance(selection, dict) or set(selection) not in ({"scope", "viewId", "selector"}, {"scope", "viewId", "selector", "region"}):
            raise ValueError("Invalid host selection")
        scope, sv, path = (selection[k] for k in ("scope", "viewId", "selector"))
        if not valid_token(scope) or not valid_token(sv) or not isinstance(path, str) or not 1 <= len(path) <= 800:
            raise ValueError("Invalid selection")
        if path != "self" and (len(path.split(" > ")) > 32 or not all(SEGMENT.fullmatch(p) for p in path.split(" > "))):
            raise ValueError("Invalid locator")
        region = normalize_region(selection["region"]) if "region" in selection else None
        selection = (sv, path, component, region)
    metadata = t["metadata"]
    if not isinstance(metadata, dict) or set(metadata) - {"mode", "stage"}:
        raise ValueError("Invalid host metadata")
    if "mode" in metadata and not valid_token(metadata["mode"]):
        raise ValueError("Invalid mode")
    if "stage" in metadata and (type(metadata["stage"]) is not int or not 0 <= metadata["stage"] <= 999):
        raise ValueError("Invalid stage")
    envelope = json.dumps({"scope": scope, **metadata}, sort_keys=True, separators=(",", ":"))
    return component, instance, view, revision, selection, envelope

def trusted_context(obj):
    value = obj.get("componentContext", "")
    if not isinstance(value, str) or units(value) > CONTEXT_MAX:
        return None
    return value

def list_reports(conn, after=""):
    """Bounded private export; callers never receive identity tokens or raw audio."""
    rows=conn.execute("""SELECT r.id,r.component_id,r.body,r.created_at,r.revision,
      EXISTS(SELECT 1 FROM report_images i WHERE i.id=r.id) AS has_image,
      t.selection_view,t.selector,g.region,h.metadata
      FROM reports r JOIN report_host_context h ON h.id=r.id
      LEFT JOIN report_targets t ON t.id=r.id LEFT JOIN report_regions g ON g.id=r.id
      WHERE r.id>? ORDER BY r.id LIMIT 100""",(after,)).fetchall()
    result=[]
    for r in rows:
        d=dict(r);m=json.loads(d.pop("metadata"));region=d.pop("region")
        result.append({"report_id":d["id"],"card":d["component_id"],"body":d["body"],"at":d["created_at"],"revision":d["revision"],"has_image":d["has_image"],"mode":m.get("mode"),"stage":m.get("stage"),"selection_scope":m.get("scope"),"selection_view":d["selection_view"],"selection_locator":d["selector"],"selection_region":json.loads(region) if region else None})
    return {"reports":result,"next":result[-1]["report_id"] if len(result)==100 else None}
