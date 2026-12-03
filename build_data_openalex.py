import json
import math
import os
import requests
from dotenv import load_dotenv

load_dotenv()

OPENALEX_OUTPUT_FILE = "data/openalex.json"
OPENALEX_COUNTRY = "CA"     # All Canadian authors/institutions
OPENALEX_FIELD_ID = "17"    # Computer Science
OPENALEX_YEARS = "2025|2026"


def short_id(uri: str) -> str:
    return (uri or "").rstrip("/").split("/")[-1]


def date_to_quarter(date_str: str, fallback_year: int) -> str:
    if date_str and len(date_str) >= 7:
        try:
            year = int(date_str[:4])
            month = int(date_str[5:7])
            return f"{year}-Q{math.ceil(month / 3)}"
        except ValueError:
            pass
    return f"{fallback_year}-Q2"


def extract_primary_topic(t: dict) -> list:
    if not t:
        return []
    tid = short_id(t.get("id", ""))
    sub = t.get("subfield") or {}
    fld = t.get("field") or {}
    if not tid or short_id(fld.get("id", "")) != OPENALEX_FIELD_ID:
        return []
    return [{
        "topic_id": tid,
        "topic_name": t.get("display_name", tid),
        "subfield_id": short_id(sub.get("id", "")),
        "subfield_name": sub.get("display_name", "Unknown Subfield"),
        "field_id": OPENALEX_FIELD_ID,
        "field_name": fld.get("display_name", "Computer Science"),
        "score": round(float(t.get("score") or 0), 4),
    }]


def process_openalex():
    os.makedirs(os.path.dirname(OPENALEX_OUTPUT_FILE), exist_ok=True)
    print("Fetching Canadian primary-CS OpenAlex works via cursor pagination...", flush=True)
    url = "https://api.openalex.org/works"
    headers = {"User-Agent": "VarsityTicker/0.4 (mailto:research@example.com)"}
    api_key = os.getenv("OPENALEX_API_KEY", "").strip()

    seen_ids = set()
    papers = []
    cursor = "*"

    while cursor:
        params = {
            "filter": (
                f"authorships.countries:{OPENALEX_COUNTRY},"
                f"primary_topic.field.id:{OPENALEX_FIELD_ID},"
                f"publication_year:{OPENALEX_YEARS}"
            ),
            "select": "id,title,publication_year,publication_date,type,authorships,primary_topic",
            "sort": "publication_date:desc",
            "per_page": 100,
            "cursor": cursor,
        }
        if api_key:
            params["api_key"] = api_key

        resp = requests.get(url, params=params, headers=headers, timeout=30)
        resp.raise_for_status()
        payload = resp.json()
        batch = payload.get("results", [])
        cursor = (payload.get("meta") or {}).get("next_cursor")

        if not batch:
            break

        for w in batch:
            work_id = short_id(w.get("id", ""))
            if not work_id or work_id in seen_ids:
                continue
            seen_ids.add(work_id)

            topics = extract_primary_topic(w.get("primary_topic"))
            if not topics:
                continue

            pub_year = w.get("publication_year", 2026)
            pub_date = w.get("publication_date", "")
            authors = []
            ca_insts = []
            for a in w.get("authorships") or []:
                name = (a.get("author") or {}).get("display_name")
                if name and len(authors) < 4:
                    authors.append(name)
                for inst in a.get("institutions") or []:
                    if inst.get("country_code") == OPENALEX_COUNTRY and inst.get("display_name"):
                        if inst["display_name"] not in ca_insts:
                            ca_insts.append(inst["display_name"])

            papers.append({
                "id": work_id,
                "title": w.get("title") or "",
                "year": pub_year,
                "quarter": date_to_quarter(pub_date, pub_year),
                "type": w.get("type") or "article",
                "institutions": ca_insts[:3],
                "authors": authors,
                "topics": topics,
            })

        if len(papers) % 1000 < 100:
            print(f"  Fetched {len(papers)} primary-CS papers so far...", flush=True)

    with open(OPENALEX_OUTPUT_FILE, "w", encoding="utf-8") as out:
        json.dump(papers, out, indent=2, ensure_ascii=False)
    print(f"Saved {len(papers)} Canadian primary-CS papers to {OPENALEX_OUTPUT_FILE}", flush=True)


if __name__ == "__main__":
    process_openalex()