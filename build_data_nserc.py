import csv
import json
import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

NSERC_INPUT_FILE = "data/NSERC_FY2025_Expenditures.csv"
NSERC_OUTPUT_FILE = "data/nserc.json"
TAXONOMY_FILE = "data/taxonomy.json"
GEMINI_MODEL = "gemini-3.5-flash-lite"
BATCH_SIZE = 25
WEIGHTS_BY_LEN = {1: [1.0], 2: [0.7, 0.3], 3: [0.6, 0.25, 0.15]}

client = genai.Client()


def get_col(row: dict, *candidates: str, default: str = "") -> str:
    for key in candidates:
        if row.get(key) is not None:
            return str(row[key]).strip()
    return default


def is_strict_nserc_cs(row: dict) -> bool:
    committee_code = get_col(row, "CommitteeCode")
    subj_code = get_col(row, "ResearchSubjectCode")
    for_codes = [c.strip() for c in get_col(row, "FieldOfResearchListCodes").split(";") if c.strip()]

    return (
        committee_code in {"1507", "198"}
        or subj_code[:2] in {"26", "27", "28"}
        or any(c.startswith(("46", "RDF102")) for c in for_codes)
    )


def classify_grants(records: list[dict], taxonomy: dict[str, dict]) -> None:
    valid_ids = sorted(taxonomy.keys())
    by_subfield: dict[str, list[str]] = {}
    for tid, info in taxonomy.items():
        header = f"{info['subfield_id']} ({info['subfield_name']})"
        by_subfield.setdefault(header, []).append(f"{tid}: {info['topic_name']}")

    catalog_text = "\n".join(
        f"[{sub}]\n" + "; ".join(sorted(items))
        for sub, items in sorted(by_subfield.items())
    )

    batch_schema = {
        "type": "object",
        "properties": {
            "results": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "idx": {"type": "integer"},
                        "topic_ids": {
                            "type": "array",
                            "items": {"type": "string", "enum": valid_ids},
                        },
                    },
                    "required": ["idx", "topic_ids"],
                },
            }
        },
        "required": ["results"],
    }

    total = len(records)
    for start in range(0, total, BATCH_SIZE):
        chunk = records[start : start + BATCH_SIZE]
        payload = [
            {
                "idx": i,
                "title": r["title"],
                "abstract": f"{r.pop('_summary', '')}\nKeywords: {', '.join(r['keywords'])}"[:600],
            }
            for i, r in enumerate(chunk)
        ]
        prompt = (
            "Map each Canadian Computer Science NSERC grant to 1 to 3 ranked "
            "exact OpenAlex Topic IDs from the catalog below (primary topic first, followed by up to 2 secondary topics). "
            "Return an entry for every idx.\n\n"
            f"OPENALEX CS TOPIC CATALOG:\n{catalog_text}\n\n"
            f"GRANTS TO CLASSIFY:\n{json.dumps(payload, ensure_ascii=False)}"
        )
        print(f"  Mapping NSERC grants {start + 1}–{min(start + BATCH_SIZE, total)} of {total}...", flush=True)
        try:
            resp = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_json_schema": batch_schema,
                },
            )
            parsed = json.loads(resp.text).get("results", [])
            by_idx = {
                item["idx"]: [tid for tid in dict.fromkeys(item.get("topic_ids", [])) if tid in taxonomy][:3]
                for item in parsed
                if isinstance(item, dict) and "idx" in item
            }
            for i, rec in enumerate(chunk):
                chosen = by_idx.get(i) or [valid_ids[0]]
                rec["topics"] = [
                    {
                        "topic_id": tid,
                        "topic_name": taxonomy[tid]["topic_name"],
                        "subfield_id": taxonomy[tid]["subfield_id"],
                        "subfield_name": taxonomy[tid]["subfield_name"],
                        "field_id": taxonomy[tid]["field_id"],
                        "field_name": taxonomy[tid]["field_name"],
                        "score": w,
                    }
                    for tid, w in zip(chosen, WEIGHTS_BY_LEN[len(chosen)])
                ]
        except Exception as e:
            print(f"  Batch error ({start + 1}–{start + len(chunk)}): {e}", flush=True)
            for rec in chunk:
                rec["topics"] = []


def process_nserc() -> None:
    if not os.path.exists(TAXONOMY_FILE):
        print(f"Missing {TAXONOMY_FILE}. Run 'python build_taxonomy.py' first.")
        return

    if not os.path.exists(NSERC_INPUT_FILE):
        print(f"Missing {NSERC_INPUT_FILE}.")
        return

    with open(TAXONOMY_FILE, encoding="utf-8") as f:
        taxonomy = json.load(f)

    grants = []
    print(f"Scanning {NSERC_INPUT_FILE}...", flush=True)
    with open(NSERC_INPUT_FILE, encoding="utf-8-sig", errors="replace") as f:
        for row in csv.DictReader(f):
            if not is_strict_nserc_cs(row):
                continue

            amount_raw = get_col(row, "AwardAmount", default="0").replace("$", "").replace(",", "")
            fy_raw = get_col(row, "FiscalYear-Exercice financier", default="2025")
            fy = int(fy_raw[:4]) if fy_raw[:4].isdigit() else 2025
            comp_raw = get_col(row, "CompetitionYear-Année de concours")
            comp_year = int(comp_raw[:4]) if comp_raw[:4].isdigit() else fy

            grants.append({
                "id": get_col(row, "ApplicationID", default=f"G-{fy}-{len(grants)}"),
                "fy": fy,
                "comp_year": comp_year,
                "amount": float(amount_raw) if amount_raw else 0.0,
                "pi": get_col(row, "Name-Nom", default="Unknown"),
                "institution": get_col(row, "Institution-Établissement", default="Unknown"),
                "program": get_col(row, "ProgramNameEN"),
                "title": get_col(row, "ApplicationTitle"),
                "keywords": [k.strip() for k in get_col(row, "Keywords").split(";") if k.strip()],
                "_summary": get_col(row, "ApplicationSummary"),
            })

    print(f"Found {len(grants)} strict FY2025 NSERC CS grants. Mapping to OpenAlex Topics...", flush=True)
    classify_grants(grants, taxonomy)

    os.makedirs(os.path.dirname(NSERC_OUTPUT_FILE), exist_ok=True)
    with open(NSERC_OUTPUT_FILE, "w", encoding="utf-8") as out:
        json.dump(grants, out, separators=(",", ":"), ensure_ascii=False)
    print(f"Saved {len(grants)} grants to {NSERC_OUTPUT_FILE}", flush=True)


if __name__ == "__main__":
    process_nserc()