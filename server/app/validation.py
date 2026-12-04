from __future__ import annotations

import json
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urldefrag, urljoin
from urllib.request import urlopen

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012


def _iter_refs(value):
    if isinstance(value, dict):
        ref = value.get("$ref")
        if isinstance(ref, str):
            yield ref
        for item in value.values():
            yield from _iter_refs(item)
    elif isinstance(value, list):
        for item in value:
            yield from _iter_refs(item)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _cache_path(cache_root: Path, uri: str) -> Path:
    safe = uri.replace("https://", "https_").replace("http://", "http_").replace("/", "__")
    return cache_root / f"{safe}.json"


def build_registry(repo_root: Path) -> Registry:
    schema_root = repo_root / "source" / "schemas"
    service_root = repo_root / "source" / "services" / "print"
    cache_root = repo_root / "server" / "tests" / "fixtures" / "ucp_schemas"
    cache_root.mkdir(parents=True, exist_ok=True)

    local_store: dict[str, dict] = {}
    for path in schema_root.rglob("*.json"):
        doc = _read_json(path)
        local_store[path.as_uri()] = doc
        schema_id = doc.get("$id")
        if isinstance(schema_id, str):
            local_store[schema_id] = doc

    for path in service_root.glob("*.json"):
        local_store[path.as_uri()] = _read_json(path)

    for cached_file in cache_root.glob("*.json"):
        doc = _read_json(cached_file)
        schema_id = doc.get("$id")
        if isinstance(schema_id, str):
            local_store[schema_id] = doc


    seed_uris = [
        "https://ucp.dev/2026-08-25/schemas/profile.json",
    ]
    for seed_uri in seed_uris:
        if seed_uri in local_store:
            continue
        cached_path = _cache_path(cache_root, seed_uri)
        if cached_path.exists():
            local_store[seed_uri] = _read_json(cached_path)
            continue
        try:
            with urlopen(seed_uri, timeout=30) as response:
                fetched = json.loads(response.read().decode("utf-8"))
        except URLError as exc:
            raise RuntimeError(f"Unable to resolve remote schema: {seed_uri}") from exc
        cached_path.write_text(json.dumps(fetched, indent=2), encoding="utf-8")
        local_store[seed_uri] = fetched

    queue = list(local_store.items())
    seen: set[str] = set()
    while queue:
        base_uri, document = queue.pop(0)
        marker = f"{base_uri}::{id(document)}"
        if marker in seen:
            continue
        seen.add(marker)

        for ref in _iter_refs(document):
            resolved_uri = urldefrag(urljoin(base_uri, ref))[0]
            if resolved_uri in local_store or not resolved_uri.startswith("https://ucp.dev/2026-08-25/"):
                continue

            cached_path = _cache_path(cache_root, resolved_uri)
            if cached_path.exists():
                fetched = _read_json(cached_path)
            else:
                try:
                    with urlopen(resolved_uri, timeout=30) as response:
                        fetched = json.loads(response.read().decode("utf-8"))
                except URLError as exc:
                    raise RuntimeError(f"Unable to resolve remote schema: {resolved_uri}") from exc
                cached_path.write_text(json.dumps(fetched, indent=2), encoding="utf-8")

            local_store[resolved_uri] = fetched
            fetched_id = fetched.get("$id")
            if isinstance(fetched_id, str):
                local_store[fetched_id] = fetched
            queue.append((resolved_uri, fetched))

    registry = Registry()
    for uri, schema in local_store.items():
        registry = registry.with_resource(uri, Resource.from_contents(schema, default_specification=DRAFT202012))
    return registry


def validate_instance(schema: dict, instance: dict, registry: Registry) -> list[str]:
    errors = sorted(Draft202012Validator(schema, registry=registry).iter_errors(instance), key=lambda e: e.json_path)
    return [error.message for error in errors]