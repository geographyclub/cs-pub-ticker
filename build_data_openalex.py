import json
import math
import os
from collections import defaultdict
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


def extract_cs_topics(w: dict) -> list:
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
            "is_primary": len(out) == 0,
        })
    return out


def classify_preprint_signals(w: dict) -> tuple[bool, bool, str]:
    """
    Returns (is_preprint, has_preprint_copy, venue_type).
    In OpenAlex, posted-content / preprints often have type='article' with
    primary_location.version == 'submittedVersion' or source.type == 'repository'.
    """
    work_type = (w.get("type") or "article").lower()
    prim = w.get("primary_location") or {}
    prim_src = prim.get("source") or {}
    prim_ver = (prim.get("version") or "").lower()
    src_type = (prim_src.get("type") or "").lower()

    is_preprint = (
        work_type == "preprint"
        or prim_ver == "submittedversion"
        or src_type == "repository"
    )

    has_preprint_copy = is_preprint
    if not has_preprint_copy:
        for loc in w.get("locations") or []:
            loc_ver = (loc.get("version") or "").lower()
            loc_src_type = ((loc.get("source") or {}).get("type") or "").lower()
            if loc_ver == "submittedversion" or loc_src_type == "repository":
                has_preprint_copy = True
                break

    venue_type = "preprint" if is_preprint else (src_type or work_type)
    return is_preprint, has_preprint_copy, venue_type


def build_topic_forecasts(papers: list) -> dict:
    quarters = sorted({p["quarter"] for p in papers if p.get("quarter")})
    recent_qs = set(quarters[-2:]) if len(quarters) >= 2 else set(quarters)
    q_curr = quarters[-1] if quarters else ""
    q_prev = quarters[-2] if len(quarters) >= 2 else ""
    q_prev2 = quarters[-3] if len(quarters) >= 3 else ""

    q_totals = defaultdict(int)
    for p in papers:
        q_totals[p["quarter"]] += 1

    buckets = {}
    for p in papers:
        q = p["quarter"]
        is_recent = q in recent_qs
        is_pre = p["is_preprint"]
        fwci = p.get("fwci")

        for idx, t in enumerate(p.get("topics") or []):
            tid = t["topic_id"]
            b = buckets.setdefault(tid, {
                "topic_id": tid,
                "topic_name": t["topic_name"],
                "subfield_id": t["subfield_id"],
                "subfield_name": t["subfield_name"],
                "total_pubs": 0,
                "primary_pubs": 0,
                "secondary_pubs": 0,
                "recent_pubs": 0,
                "recent_preprints": 0,
                "base_pubs": 0,
                "base_preprints": 0,
                "q_counts": defaultdict(int),
                "recent_fwci": [],
                "base_fwci": [],
                "insts": set(),
            })
            b["total_pubs"] += 1
            if idx == 0:
                b["primary_pubs"] += 1
            else:
                b["secondary_pubs"] += 1

            b["q_counts"][q] += 1
            for inst in p.get("institutions") or []:
                b["insts"].add(inst)

            if is_recent:
                b["recent_pubs"] += 1
                if is_pre:
                    b["recent_preprints"] += 1
                if fwci is not None:
                    b["recent_fwci"].append(fwci)
            else:
                b["base_pubs"] += 1
                if is_pre:
                    b["base_preprints"] += 1
                if fwci is not None:
                    b["base_fwci"].append(fwci)

    topic_forecasts = {}
    for tid, b in buckets.items():
        recent_pre_rate = (b["recent_preprints"] / b["recent_pubs"]) if b["recent_pubs"] else 0.0
        base_pre_rate = (
            (b["base_preprints"] / b["base_pubs"])
            if b["base_pubs"]
            else recent_pre_rate
        )
        preprint_surge = round((recent_pre_rate - base_pre_rate) * 100, 1)

        s_curr = (b["q_counts"][q_curr] / q_totals[q_curr]) if q_totals[q_curr] else 0.0
        s_prev = (b["q_counts"][q_prev] / q_totals[q_prev]) if q_totals[q_prev] else 0.0
        s_prev2 = (b["q_counts"][q_prev2] / q_totals[q_prev2]) if q_totals[q_prev2] else s_prev

        vel_curr = s_curr - s_prev
        vel_prev = s_prev - s_prev2
        share_accel_bps = round((vel_curr - vel_prev) * 10000)

        diffusion_ratio = round(b["secondary_pubs"] / b["total_pubs"], 3) if b["total_pubs"] else 0.0

        rec_fwci = (sum(b["recent_fwci"]) / len(b["recent_fwci"])) if b["recent_fwci"] else 0.0
        bas_fwci = (sum(b["base_fwci"]) / len(b["base_fwci"])) if b["base_fwci"] else rec_fwci
        fwci_lift = round(rec_fwci - bas_fwci, 2)

        confidence = min(1.0, b["recent_pubs"] / 5.0)
        raw_signal = (
            (recent_pre_rate * 35.0)
            + (max(preprint_surge, -20.0) * 0.6)
            + (share_accel_bps * 0.25)
            + (diffusion_ratio * 20.0)
            + (fwci_lift * 10.0)
        )
        forecast_score = round(raw_signal * confidence, 1)

        topic_forecasts[tid] = {
            "recent_preprint_pct": round(recent_pre_rate * 100, 1),
            "preprint_surge_pct": preprint_surge,
            "share_accel_bps": share_accel_bps,
            "diffusion_ratio": diffusion_ratio,
            "fwci_recent": round(rec_fwci, 2),
            "fwci_lift": fwci_lift,
            "active_institutions": len(b["insts"]),
            "forecast_score": forecast_score,
        }

    return {
        "quarters": quarters,
        "recent_quarters": sorted(recent_qs),
        "forecasts": topic_forecasts,
    }


def process_openalex():
    os.makedirs(os.path.dirname(OPENALEX_OUTPUT_FILE), exist_ok=True)
    print("Fetching Canadian primary-CS OpenAlex works via cursor pagination...", flush=True)
    url = "https://api.openalex.org/works"
    api_key = os.getenv("OPENALEX_API_KEY", "").strip()
    headers = {"User-Agent": "VarsityTicker/0.5"}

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
            "select": (
                "id,doi,title,publication_year,publication_date,type,"
                "primary_location,locations,authorships,primary_topic,topics,"
                "cited_by_count,fwci,referenced_works_count"
            ),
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

            topics = extract_cs_topics(w)
            if not topics:
                continue

            pub_year = w.get("publication_year", 2026)
            pub_date = w.get("publication_date", "")
            is_preprint, has_preprint_copy, venue_type = classify_preprint_signals(w)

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
                "doi": w.get("doi") or "",
                "title": w.get("title") or "",
                "year": pub_year,
                "date": pub_date,
                "quarter": date_to_quarter(pub_date, pub_year),
                "type": "preprint" if is_preprint else (w.get("type") or "article"),
                "venue_type": venue_type,
                "is_preprint": is_preprint,
                "has_preprint_copy": has_preprint_copy,
                "cited_by_count": int(w.get("cited_by_count") or 0),
                "fwci": round(float(w["fwci"]), 3) if w.get("fwci") is not None else None,
                "ref_count": int(w.get("referenced_works_count") or 0),
                "institutions": ca_insts[:3],
                "authors": authors,
                "topics": topics,
            })

        if len(papers) % 1000 < 100:
            print(f"  Fetched {len(papers)} primary-CS papers so far...", flush=True)

    output = {
        "meta": build_topic_forecasts(papers),
        "papers": papers,
    }

    with open(OPENALEX_OUTPUT_FILE, "w", encoding="utf-8") as out:
        json.dump(output, out, indent=2, ensure_ascii=False)
    print(
        f"Saved {len(papers)} papers and {len(output['meta']['forecasts'])} topic forecasts "
        f"to {OPENALEX_OUTPUT_FILE}",
        flush=True,
    )


if __name__ == "__main__":
    process_openalex()