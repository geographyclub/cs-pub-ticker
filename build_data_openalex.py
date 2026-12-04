import json
import math
import os
from datetime import date
import requests
from dotenv import load_dotenv

load_dotenv()

OPENALEX_OUTPUT_FILE = "data/openalex.json"
OPENALEX_COUNTRY = "CA"     # Canadian institutions
OPENALEX_FIELD_ID = "17"    # Computer Science


def four_full_quarters_start(ref_date: date | None = None) -> tuple[str, list[str]]:
    today = ref_date or date.today()
    curr_q_start_month = ((today.month - 1) // 3) * 3 + 1
    start_date = date(today.year - 1, curr_q_start_month, 1)

    quarters = []
    y, m = start_date.year, start_date.month
    for _ in range(4):
        quarters.append(f"{y}-Q{math.ceil(m / 3)}")
        m += 3
        if m > 12:
            m -= 12
            y += 1

    return start_date.isoformat(), quarters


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


def extract_cs_topics(w: dict) -> list[dict]:
    raw_topics = w.get("topics") or []
    if not raw_topics and w.get("primary_topic"):
        raw_topics = [w["primary_topic"]]

    out = []
    seen = set()
    for t in raw_topics:
        if not t:
            continue
        tid = short_id(t.get("id", ""))
        sub = t.get("subfield") or {}
        fld = t.get("field") or {}

        if not tid or tid in seen or short_id(fld.get("id", "")) != OPENALEX_FIELD_ID:
            continue

        seen.add(tid)
        out.append({
            "topic_id": tid,
            "topic_name": t.get("display_name", tid),
            "subfield_id": short_id(sub.get("id", "")),
            "subfield_name": sub.get("display_name", "Unknown Subfield"),
            "field_id": OPENALEX_FIELD_ID,
            "field_name": fld.get("display_name", "Computer Science"),
            "score": round(float(t.get("score") or 0), 4),
        })
        if len(out) == 3:
            break
    return out


def process_openalex() -> None:
    os.makedirs(os.path.dirname(OPENALEX_OUTPUT_FILE), exist_ok=True)
    from_date, complete_quarters = four_full_quarters_start()
    print(
        f"Fetching Canadian university CS OpenAlex works from {from_date} to present "
        f"(complete QoQ window: {complete_quarters[0]}..{complete_quarters[-1]})...",
        flush=True,
    )

    url = "https://api.openalex.org/works"
    api_key = os.getenv("OPENALEX_API_KEY", "").strip()
    headers = {"User-Agent": "VarsityTicker/0.6"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    seen_ids = set()
    papers = []
    cursor = "*"

    while cursor:
        params = {
            "filter": (
                f"authorships.countries:{OPENALEX_COUNTRY},"
                f"institutions.type:education,"
                f"primary_topic.field.id:{OPENALEX_FIELD_ID},"
                f"type:article|conference-paper|preprint,"
                f"from_publication_date:{from_date}"
            ),
            "select": (
                "id,doi,title,publication_year,publication_date,type,"
                "authorships,primary_topic,topics,cited_by_count"
            ),
            "sort": "publication_date:desc",
            "per_page": 100,
            "cursor": cursor,
        }

        resp = requests.get(url, params=params, headers=headers, timeout=30)
        if not resp.ok:
            raise RuntimeError(f"OpenAlex API {resp.status_code}: {resp.text}")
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

            topics = extract_cs_topics(w)
            if not topics:
                continue

            authors = []
            ca_insts = []
            for a in w.get("authorships") or []:
                name = (a.get("author") or {}).get("display_name")
                if name and len(authors) < 4:
                    authors.append(name)
                for inst in a.get("institutions") or []:
                    if (
                        inst.get("country_code") == OPENALEX_COUNTRY
                        and inst.get("type") == "education"
                        and inst.get("display_name")
                    ):
                        if inst["display_name"] not in ca_insts:
                            ca_insts.append(inst["display_name"])

            if not ca_insts:
                continue

            pub_year = w.get("publication_year", 2026)
            pub_date = w.get("publication_date", "")

            papers.append({
                "id": work_id,
                "doi": w.get("doi") or "",
                "title": w.get("title") or "",
                "date": pub_date,
                "quarter": date_to_quarter(pub_date, pub_year),
                "type": w.get("type") or "",
                "cited_by_count": int(w.get("cited_by_count") or 0),
                "institutions": ca_insts[:3],
                "authors": authors,
                "topics": topics,
            })

        if len(papers) % 1000 < 100:
            print(f"  Fetched {len(papers)} university CS papers so far...", flush=True)

    with open(OPENALEX_OUTPUT_FILE, "w", encoding="utf-8") as out:
        json.dump(papers, out, separators=(",", ":"), ensure_ascii=False)
    print(f"Saved {len(papers)} university CS papers to {OPENALEX_OUTPUT_FILE}", flush=True)


if __name__ == "__main__":
    process_openalex()