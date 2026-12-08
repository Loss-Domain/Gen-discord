"""File-based storage for Orange Gen.

data/servers/<guild_id>/
    config.json
    vouches/vouches.json
    categories/<category>/
        meta.json                      (name, channel_id, role_id)
        items/<item>/
            meta.json                  (name, generated)
            stock.txt                  (one account/code per line)
"""
from __future__ import annotations

import copy
import json
import re
import shutil
import threading
import time
from pathlib import Path

from config import DATA_DIR

_lock = threading.RLock()

DEFAULT_GUILD_CONFIG = {
    "genlog_channel": None,
    "vanity_log_channel": None,
    "vouch_channel": None,
    "vanities": [],          # [{"vanity": "dsc.gg/x", "role_id": 123}, ...]
    "bypass_users": [],
}


class StorageError(Exception):
    pass


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", name.strip().lower()).strip("-")[:50]


def _read_json(path: Path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    tmp.replace(path)


def _read_lines(path: Path) -> list[str]:
    try:
        return [l.strip() for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    except FileNotFoundError:
        return []


def _write_lines(path: Path, lines: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def guild_dir(gid: int) -> Path:
    p = DATA_DIR / "servers" / str(gid)
    (p / "categories").mkdir(parents=True, exist_ok=True)
    (p / "vouches").mkdir(parents=True, exist_ok=True)
    return p


# ---------------- guild config ----------------
def get_config(gid: int) -> dict:
    with _lock:
        cfg = _read_json(guild_dir(gid) / "config.json", {})
    return {**copy.deepcopy(DEFAULT_GUILD_CONFIG), **cfg}


def set_config(gid: int, **kw):
    with _lock:
        cfg = get_config(gid)
        cfg.update(kw)
        _write_json(guild_dir(gid) / "config.json", cfg)


# ---------------- vanities (unlimited per server) ----------------
def get_vanities(gid: int) -> list[dict]:
    return get_config(gid)["vanities"]


def add_vanity(gid: int, vanity: str, role_id: int) -> bool:
    """Add or update a vanity. Returns True if new, False if it updated an existing one."""
    v = vanity.lower().strip()
    with _lock:
        items = get_vanities(gid)
        for it in items:
            if it["vanity"] == v:
                it["role_id"] = role_id
                set_config(gid, vanities=items)
                return False
        items.append({"vanity": v, "role_id": role_id})
        set_config(gid, vanities=items)
        return True


def remove_vanity(gid: int, vanity: str) -> bool:
    v = vanity.lower().strip()
    with _lock:
        items = get_vanities(gid)
        new = [i for i in items if i["vanity"] != v]
        if len(new) == len(items):
            return False
        set_config(gid, vanities=new)
        return True


# ---------------- gen bypass ----------------
def is_bypassed(gid: int, user_id: int) -> bool:
    return user_id in get_config(gid)["bypass_users"]


def set_bypass(gid: int, user_id: int, enabled: bool) -> bool:
    """Returns True if something changed."""
    with _lock:
        users = get_config(gid)["bypass_users"]
        if enabled and user_id not in users:
            users.append(user_id)
        elif not enabled and user_id in users:
            users.remove(user_id)
        else:
            return False
        set_config(gid, bypass_users=users)
        return True


# ---------------- categories ----------------
def _cat_dir(gid: int, cat_slug: str) -> Path:
    return guild_dir(gid) / "categories" / cat_slug


def add_category(gid: int, name: str):
    s = slug(name)
    if not s:
        raise StorageError("Invalid category name.")
    d = _cat_dir(gid, s)
    with _lock:
        if d.exists():
            raise StorageError(f"Category **{name}** already exists.")
        (d / "items").mkdir(parents=True)
        _write_json(d / "meta.json", {"name": name.strip(), "channel_id": None, "role_id": None})


def get_category(gid: int, name: str) -> dict | None:
    s = slug(name or "")
    if not s:
        return None
    meta = _read_json(_cat_dir(gid, s) / "meta.json", None)
    if not meta:
        return None
    meta["slug"] = s
    return meta


def list_categories(gid: int) -> list[dict]:
    out = []
    base = guild_dir(gid) / "categories"
    for d in sorted(base.iterdir()):
        meta = _read_json(d / "meta.json", None) if d.is_dir() else None
        if meta:
            meta["slug"] = d.name
            out.append(meta)
    return out


def update_category(gid: int, cat_slug: str, **kw):
    with _lock:
        p = _cat_dir(gid, cat_slug) / "meta.json"
        meta = _read_json(p, {})
        meta.update(kw)
        _write_json(p, meta)


def delete_category(gid: int, cat_slug: str):
    with _lock:
        shutil.rmtree(_cat_dir(gid, cat_slug), ignore_errors=True)


# ---------------- items & stock ----------------
def _item_dir(gid: int, cat_slug: str, item_slug: str) -> Path:
    return _cat_dir(gid, cat_slug) / "items" / item_slug


def add_item(gid: int, cat_slug: str, name: str):
    s = slug(name)
    if not s:
        raise StorageError("Invalid item name.")
    d = _item_dir(gid, cat_slug, s)
    with _lock:
        if d.exists():
            raise StorageError(f"Item **{name}** already exists in this category.")
        d.mkdir(parents=True)
        _write_json(d / "meta.json", {"name": name.strip(), "generated": 0})
        (d / "stock.txt").touch()


def get_item(gid: int, cat_slug: str, name: str) -> dict | None:
    s = slug(name or "")
    if not s:
        return None
    meta = _read_json(_item_dir(gid, cat_slug, s) / "meta.json", None)
    if not meta:
        return None
    meta["slug"] = s
    meta["category_slug"] = cat_slug
    return meta


def list_items(gid: int, cat_slug: str) -> list[dict]:
    out = []
    base = _cat_dir(gid, cat_slug) / "items"
    if not base.exists():
        return out
    for d in sorted(base.iterdir()):
        meta = _read_json(d / "meta.json", None) if d.is_dir() else None
        if meta:
            meta["slug"] = d.name
            meta["category_slug"] = cat_slug
            out.append(meta)
    return out


def delete_item(gid: int, cat_slug: str, item_slug: str):
    with _lock:
        shutil.rmtree(_item_dir(gid, cat_slug, item_slug), ignore_errors=True)


def stock_count(gid: int, cat_slug: str, item_slug: str) -> int:
    return len(_read_lines(_item_dir(gid, cat_slug, item_slug) / "stock.txt"))


def add_stock(gid: int, cat_slug: str, item_slug: str, lines: list[str]) -> int:
    with _lock:
        p = _item_dir(gid, cat_slug, item_slug) / "stock.txt"
        cur = _read_lines(p)
        new = [l.strip() for l in lines if l.strip()]
        _write_lines(p, cur + new)
        return len(new)


def pop_stock(gid: int, cat_slug: str, item_slug: str) -> str | None:
    with _lock:
        d = _item_dir(gid, cat_slug, item_slug)
        lines = _read_lines(d / "stock.txt")
        if not lines:
            return None
        line = lines.pop(0)
        _write_lines(d / "stock.txt", lines)
        meta = _read_json(d / "meta.json", {})
        meta["generated"] = meta.get("generated", 0) + 1
        _write_json(d / "meta.json", meta)
        return line


def push_front(gid: int, cat_slug: str, item_slug: str, line: str):
    """Put a line back at the top of stock (used when a DM fails)."""
    with _lock:
        d = _item_dir(gid, cat_slug, item_slug)
        _write_lines(d / "stock.txt", [line] + _read_lines(d / "stock.txt"))
        meta = _read_json(d / "meta.json", {})
        meta["generated"] = max(0, meta.get("generated", 1) - 1)
        _write_json(d / "meta.json", meta)


# ---------------- vouches ----------------
def _vouch_path(gid: int) -> Path:
    return guild_dir(gid) / "vouches" / "vouches.json"


def add_vouch(gid: int, from_id: int, to_id: int, rating: int, message: str | None):
    with _lock:
        data = _read_json(_vouch_path(gid), {"entries": []})
        data["entries"].append({"from": from_id, "to": to_id, "rating": rating,
                                "message": message, "ts": int(time.time())})
        _write_json(_vouch_path(gid), data)


def last_vouch_ts(gid: int, from_id: int, to_id: int) -> int:
    data = _read_json(_vouch_path(gid), {"entries": []})
    ts = [e["ts"] for e in data["entries"] if e["from"] == from_id and e["to"] == to_id]
    return max(ts) if ts else 0


def leaderboard(gid: int, limit: int = 10) -> list[dict]:
    data = _read_json(_vouch_path(gid), {"entries": []})
    agg: dict[int, list[int]] = {}
    for e in data["entries"]:
        agg.setdefault(e["to"], []).append(e["rating"])
    rows = [{"user_id": u, "count": len(r), "avg": sum(r) / len(r)} for u, r in agg.items()]
    rows.sort(key=lambda x: (x["count"], x["avg"]), reverse=True)
    return rows[:limit]