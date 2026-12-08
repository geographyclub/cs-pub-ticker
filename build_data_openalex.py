import json
import math
import os
from datetime import date
import requests
from dotenv import load_dotenv

load_dotenv()

OPENALEX_OUTPUT_FILE = "data/openalex/openalex.json"
OPENALEX_COUNTRY = "CA"     # Canadian institutions
OPENALEX_FIELD_ID = "17"    # Computer Science
MAX_PAPERS_PER_TICKER = 100


def five_full_quarters_start(ref_date: date | None = None) -> tuple[str, list[str]]:
    today = ref_date or date.today()
    curr_q_start_month = ((today.month - 1) // 3) * 3 + 1

    # Step back 5 full quarters (15 months) before the current quarter start
    total_months = today.year * 12 + (curr_q_start_month - 1) - 15
    start_year, start_month = total_months // 12, (total_months % 12) + 1
    start_date = date(start_year, start_month, 1)

    quarters = []
    y, m = start_date.year, start_date.month
    for _ in range(5):
        quarters.append(f"{y}-Q{math.ceil(m / 3)}")
        m += 3
        if m > 12:
            m -= 12
            y += 1

    return start_date.isoformat(), quarters


def short_id(uri: str) -> str:
    return (uri or "").rstrip("/").split("/")[-1]


def date_to_quarter(date_str: str) -> str | None:
    if not date_str or len(date_str) < 7:
        return None
    try:
        year = int(date_str[:4])
        month = int(date_str[5:7])
        if not (1 <= month <= 12):
            return None
        return f"{year}-Q{math.ceil(month / 3)}"
    except ValueError:
        return None


def extract_topics(w: dict) -> tuple[dict | None, list[str]]:
    primary = None
    others = []
    for t in w.get("topics") or []:
        if not t:
            continue
        tid = short_id(t.get("id", ""))
        name = (t.get("display_name") or "").strip()
        if not tid or not name:
            continue

        if primary is None and short_id((t.get("field") or {}).get("id", "")) == OPENALEX_FIELD_ID:
            sub = t.get("subfield") or {}
            primary = {
                "topic_id": tid,
                "topic_name": name,
                "subfield_name": sub.get("display_name") or "Computer Science",
            }
        elif name not in others:
            others.append(name)
    return primary, others


def extract_keywords(w: dict, limit: int = 6) -> str:
    kws = []
    for kw in w.get("keywords") or []:
        name = (kw or {}).get("display_name", "").strip()
        if name and name not in kws:
            kws.append(name)
        if len(kws) >= limit:
            break
    return ", ".join(kws)


def extract_venue(w: dict) -> str:
    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    return (src.get("display_name") or "").strip()


def extract_funders(w: dict) -> list[str]:
    funders = []
    for f in w.get("funders") or []:
        name = (f or {}).get("display_name", "").strip()
        if name and name not in funders:
            funders.append(name)
    return funders


def extract_awards(w: dict) -> list[str]:
    awards = []
    for a in w.get("awards") or []:
        aid = ((a or {}).get("funder_award_id") or "").strip()
        if aid and aid not in awards:
            awards.append(aid)
    return awards


def process_openalex() -> None:
    os.makedirs(os.path.dirname(OPENALEX_OUTPUT_FILE), exist_ok=True)
    from_date, complete_quarters = five_full_quarters_start()
    valid_quarters = set(complete_quarters)
    ttm_quarters = set(complete_quarters[1:])
    latest_q = complete_quarters[-1]

    print(
        f"Fetching Canadian university CS OpenAlex works from {from_date} "
        f"(complete 5Q YoY/QoQ window: {complete_quarters[0]}..{latest_q})...",
        flush=True,
    )

    url = "https://api.openalex.org/works"
    api_key = os.getenv("OPENALEX_API_KEY", "").strip()
    headers = {"User-Agent": "CS-Pub-Ticker/0.9"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    seen_ids: set[str] = set()
    sectors: dict[str, dict] = {}
    fetched_count = 0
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
                "id,doi,title,publication_date,type,"
                "authorships,topics,cited_by_count,keywords,primary_location,"
                "funders,awards"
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

            pub_date = (w.get("publication_date") or "").strip()
            quarter = date_to_quarter(pub_date)
            if not quarter or quarter not in valid_quarters:
                continue

            topic, other_topics = extract_topics(w)
            if not topic:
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

            tid = topic["topic_id"]
            if tid not in sectors:
                sectors[tid] = {
                    "id": tid,
                    "sector": topic["topic_name"],
                    "subfield": topic["subfield_name"],
                    "byQuarter": {
                        q: {"count": 0, "citations": 0} for q in complete_quarters
                    },
                    "papers": [],
                }

            citations = int(w.get("cited_by_count") or 0)
            q_bucket = sectors[tid]["byQuarter"][quarter]
            q_bucket["count"] += 1
            q_bucket["citations"] += citations

            if quarter in ttm_quarters:
                sectors[tid]["papers"].append({
                    "id": work_id,
                    "doi": w.get("doi") or "",
                    "title": w.get("title") or "Untitled Work",
                    "date": pub_date,
                    "quarter": quarter,
                    "type": w.get("type") or "",
                    "venue": extract_venue(w),
                    "citations": citations,
                    "institutions": ca_insts[:3],
                    "authors": authors,
                    "topics": other_topics,
                    "keywords": extract_keywords(w),
                    "funders": extract_funders(w),
                    "awards": extract_awards(w),
                })

            fetched_count += 1
            if fetched_count % 1000 == 0:
                print(f"  Processed {fetched_count} university CS papers...", flush=True)

    tickers = list(sectors.values())
    for t in tickers:
        t["papers"].sort(
            key=lambda p: p["citations"],
            reverse=True,
        )
        t["papers"] = t["papers"][:MAX_PAPERS_PER_TICKER]

    tickers.sort(
        key=lambda x: (
            x["byQuarter"][latest_q]["count"],
            x["byQuarter"][latest_q]["citations"],
        ),
        reverse=True,
    )

    with open(OPENALEX_OUTPUT_FILE, "w", encoding="utf-8") as out:
        json.dump(tickers, out, separators=(",", ":"), ensure_ascii=False)
    print(
        f"Saved {len(tickers)} CS topic tickers ({fetched_count} papers) "
        f"sorted by {latest_q} volume to {OPENALEX_OUTPUT_FILE}",
        flush=True,
    )


if __name__ == "__main__":
    process_openalex()