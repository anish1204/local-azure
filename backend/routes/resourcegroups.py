"""Resource Groups: CRUD, resource assignment, move and bulk discovery."""
import json, time
from fastapi import APIRouter, Body
from db.database import M
from backend.services import resources as rs

router = APIRouter(prefix="/api/rg", tags=["resource-groups"])


def _tags(value):
    if value is None:
        return {}
    if isinstance(value, dict):
        return {str(k): str(v) for k, v in value.items()}
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return {str(k): str(v) for k, v in parsed.items()}
        except ValueError:
            pass
    raise ValueError("tags must be an object")


@router.get("")
def list_groups():
    return rs.all_groups()


@router.post("")
def create_group(body: dict = Body(...)):
    name = str(body.get("name", "")).strip()
    if not name or "/" in name or "\\" in name:
        raise ValueError("group name is required and cannot contain slashes")
    if rs.group_exists(name):
        raise ValueError("resource group already exists")
    M("insert into resource_groups(name,location,description,tags,created_at) values(?,?,?,?,?)",
      (name, str(body.get("location") or "local"), str(body.get("description") or ""),
       json.dumps(_tags(body.get("tags"))), time.time()))
    return rs.describe_group(rs.group_row(name))


@router.get("/{name}")
def get_group(name: str):
    return rs.describe_group(rs.group_row(name))


@router.put("/{name}")
def update_group(name: str, body: dict = Body(...)):
    row = rs.group_row(name)
    location = str(body.get("location", row[1]))
    description = str(body.get("description", row[2]))
    tags = json.dumps(_tags(body["tags"])) if "tags" in body else row[3]
    locked = 1 if bool(body.get("locked", row[5])) else 0
    M("update resource_groups set location=?,description=?,tags=?,locked=? where name=?",
      (location, description, tags, locked, name))
    return rs.describe_group(rs.group_row(name))


@router.post("/{name}/lock")
def set_lock(name: str, body: dict = Body(default={})):
    row = rs.group_row(name)
    locked = 1 if bool(body.get("locked", True)) else 0
    M("update resource_groups set locked=? where name=?", (locked, name))
    return rs.describe_group(rs.group_row(name))


@router.get("/{name}/template")
def template(name: str):
    g = rs.describe_group(rs.group_row(name))
    return {
        "contentVersion": "1.0.0.0",
        "generatedBy": "LocalAzure",
        "resourceGroup": {"name": g["name"], "location": g["location"],
                          "tags": g["tags"], "locked": g["locked"]},
        "resources": [{"type": "LocalAzure/" + r["kind"], "name": r["name"]}
                      for r in g["resources"]],
    }


@router.delete("/{name}")
def delete_group(name: str, cascade: bool = False):
    rs.require_unlocked(name)
    members = M("select kind,name from resources where rg=?", (name,))
    if cascade:
        for kind, member in members:
            try:
                rs.delete(kind, member)
            except Exception:
                pass
    else:
        rs.unassign_group(name)
    M("delete from resource_groups where name=?", (name,))
    return {"ok": True, "cascade": cascade, "resources_affected": len(members)}


@router.post("/{name}/resources")
def add_resource(name: str, body: dict = Body(...)):
    rs.require_unlocked(name)
    return rs.assign(name, str(body.get("kind", "")), str(body.get("name", "")))


@router.delete("/{name}/resources/{kind}/{resource_name:path}")
def remove_resource(name: str, kind: str, resource_name: str):
    rs.require_unlocked(name)
    row = M("select rg from resources where kind=? and name=?", (kind, resource_name))
    if not row or row[0][0] != name:
        raise LookupError("resource is not in this group")
    rs.unassign(kind, resource_name)
    return {"ok": True}


@router.post("/{name}/discover")
def discover(name: str, body: dict = Body(default={})):
    rs.require_unlocked(name)
    return rs.discover(name, body.get("kinds"))
