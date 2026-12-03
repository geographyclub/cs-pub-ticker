import csv
import glob
import json
import os
from typing import Dict, List
from dotenv import load_dotenv
from google import genai

load_dotenv()

NSERC_INPUT_PATTERN = "data/NSERC_FY*_Expenditures.csv"
NSERC_OUTPUT_FILE = "data/nserc.json"
TAXONOMY_FILE = "data/taxonomy.json"
GEMINI_MODEL = "gemini-3.5-flash-lite"
BATCH_SIZE = 25

client = genai.Client()


def get_col(row: dict, *candidates: str, default: str = "") -> str:
    for key in candidates:
        if key in row and row[key] is not None:
            return str(row[key]).strip()
    return default


def classify_grants(records: List[dict], taxonomy: Dict[str, dict]) -> None:
    valid_ids = sorted(taxonomy.keys())
    by_subfield: Dict[str, List[str]] = {}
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
            {"idx": i, "title": r["title"], "abstract": r["_context"][:600]}
            for i, r in enumerate(chunk)
        ]
        prompt = (
            "Map each Canadian Computer Science NSERC grant to 1 (or at most 2) "
            "exact OpenAlex Topic IDs from the catalog below. Return an entry for every idx.\n\n"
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
                item["idx"]: [tid for tid in item.get("topic_ids", []) if tid in taxonomy][:2]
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
                        "score": round(1.0 / len(chosen), 3),
                    }
                    for tid in chosen
                ]
        except Exception as e:
            print(f"  Batch error ({start + 1}–{start + len(chunk)}): {e}", flush=True)
            for rec in chunk:
                rec["topics"] = []

    for rec in records:
        rec.pop("_context", None)


def process_nserc():
    if not os.path.exists(TAXONOMY_FILE):
        print(f"Missing {TAXONOMY_FILE}. Run 'python build_taxonomy.py' first.")
        return

    with open(TAXONOMY_FILE, encoding="utf-8") as f:
        taxonomy = json.load(f)

    os.makedirs(os.path.dirname(NSERC_OUTPUT_FILE), exist_ok=True)
    grants = []
    csv_files = sorted(glob.glob(NSERC_INPUT_PATTERN))

    if not csv_files:
        print(f"No NSERC CSVs found matching '{NSERC_INPUT_PATTERN}'.")
        return

    for path in csv_files:
        print(f"Scanning {path}...", flush=True)
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            reader = csv.DictReader(f)
            for row in reader:
                inst = get_col(row, "Institution-Établissement", default="Unknown")
                dept = get_col(row, "Department-Département")
                committee_code = get_col(row, "CommitteeCode")
                committee_name = get_col(row, "CommitteeNameEN")
                subj_code = get_col(row, "ResearchSubjectCode")
                subj_group = get_col(row, "ResearchSubjectGroupEN", "ResearchSubjectEN")
                for_codes = get_col(row, "FieldOfResearchListCodes")

                is_cs = (
                    committee_code == "1507"
                    or "1507" in committee_name
                    or "Computer" in dept
                    or "Computer" in committee_name
                    or "Computer" in subj_group
                    or "Information and computing" in subj_group
                    or subj_code.startswith("27")
                    or any(c.strip().startswith("46") for c in for_codes.split(";") if c.strip())
                )
                if not is_cs:
                    continue

                title = get_col(row, "ApplicationTitle")
                summary = get_col(row, "ApplicationSummary")
                keywords = get_col(row, "Keywords")
                amount_raw = get_col(row, "AwardAmount", default="0").replace("$", "").replace(",", "")
                amount = float(amount_raw) if amount_raw else 0.0
                fy_raw = get_col(row, "FiscalYear-Exercice financier", default="2025")
                fy = int(fy_raw[:4]) if fy_raw else 2025
                pi = get_col(row, "Name-Nom", default="Unknown")
                grant_id = get_col(row, "ApplicationID", default=f"G-{fy}-{len(grants)}")

                grants.append({
                    "id": grant_id,
                    "title": title,
                    "amount": amount,
                    "pi": pi,
                    "institution": inst,
                    "quarter": f"{fy}-Q2",
                    "_context": f"{summary}\nKeywords: {keywords}".strip(),
                })

    print(f"Found {len(grants)} Canadian CS grant rows. Mapping to OpenAlex Topics...", flush=True)
    classify_grants(grants, taxonomy)

    with open(NSERC_OUTPUT_FILE, "w", encoding="utf-8") as out:
        json.dump(grants, out, indent=2, ensure_ascii=False)
    print(f"Saved {len(grants)} Canadian CS grants to {NSERC_OUTPUT_FILE}", flush=True)


if __name__ == "__main__":
    process_nserc()