import json
import os
import requests
from dotenv import load_dotenv

load_dotenv()

TAXONOMY_FILE = "data/taxonomy.json"
OPENALEX_FIELD_ID = "17"  # Computer Science


def short_id(uri: str) -> str:
    return (uri or "").rstrip("/").split("/")[-1]


def extract_keywords(raw_keywords: list) -> list[str]:
    out = []
    for k in raw_keywords or []:
        if isinstance(k, dict):
            name = (k.get("display_name") or k.get("keyword") or "").strip()
        elif isinstance(k, str):
            name = k.strip()
        else:
            name = ""
        if name:
            out.append(name)
    return out


def sync_taxonomy():
    os.makedirs(os.path.dirname(TAXONOMY_FILE), exist_ok=True)
    print("Fetching OpenAlex Computer Science taxonomy (Field 17)...", flush=True)
    url = "https://api.openalex.org/topics"
    api_key = os.getenv("OPENALEX_API_KEY", "").strip()
    taxonomy = {}
    cursor = "*"

    while cursor:
        params = {
            "filter": f"field.id:{OPENALEX_FIELD_ID}",
            "per_page": 200,
            "cursor": cursor,
        }
        if api_key:
            params["api_key"] = api_key

        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        payload = resp.json()
        batch = payload.get("results", [])
        cursor = (payload.get("meta") or {}).get("next_cursor")
        if not batch:
            break

        for t in batch:
            tid = short_id(t.get("id", ""))
            sub = t.get("subfield") or {}
            fld = t.get("field") or {}
            if not tid:
                continue
            taxonomy[tid] = {
                "topic_id": tid,
                "topic_name": t.get("display_name", tid),
                "description": (t.get("description") or "").strip(),
                "keywords": extract_keywords(t.get("keywords") or []),
                "subfield_id": short_id(sub.get("id", "")),
                "subfield_name": sub.get("display_name", "General CS"),
                "field_id": short_id(fld.get("id", OPENALEX_FIELD_ID)),
                "field_name": fld.get("display_name", "Computer Science"),
            }

    with open(TAXONOMY_FILE, "w", encoding="utf-8") as out:
        json.dump(taxonomy, out, indent=2, ensure_ascii=False)
    print(f"Saved {len(taxonomy)} OpenAlex CS topics to {TAXONOMY_FILE}", flush=True)


if __name__ == "__main__":
    sync_taxonomy()