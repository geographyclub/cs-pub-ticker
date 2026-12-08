import csv
import glob
import json
import os
import re

NSERC_INPUT_PATTERN = "data/nserc/NSERC_FY*_Expenditures.csv"
NSERC_OUTPUT_FILE = "data/nserc/nserc.json"
MAX_GRANTS_PER_TICKER = 100
INVALID_CODES = {"", "0", "10000", "9999", "99999", "UNSPEC", "NA", "N/A"}


def get_col(row: dict, *candidates: str, default: str = "") -> str:
    for key in candidates:
        if row.get(key) is not None and str(row[key]).strip():
            return str(row[key]).strip()
    return default


def build_nserc_index() -> None:
    files = sorted(glob.glob(NSERC_INPUT_PATTERN), reverse=True)
    if not files:
        print(f"No files matched {NSERC_INPUT_PATTERN}")
        return

    years_set: set[int] = set()
    deduped_grants: dict[tuple[int, str, str], dict] = {}
    sectors: dict[str, dict] = {}

    for filepath in files:
        m = re.search(r"20\d{2}", os.path.basename(filepath))
        file_fy = int(m.group(0)) if m else 0

        with open(filepath, encoding="utf-8-sig", errors="replace") as f:
            for row_idx, row in enumerate(csv.DictReader(f)):
                fy_raw = get_col(
                    row,
                    "FiscalYear-Exercice financier",
                    "FiscalYear",
                    "FY",
                    "CompetitionYear-Année de concours",
                    "CompetitionYear",
                )
                fy = int(fy_raw) if fy_raw.isdigit() else file_fy
                if not fy:
                    continue

                code = get_col(row, "ResearchSubjectCode")
                if not code or code.upper() in INVALID_CODES or not code.isdigit():
                    continue

                amount_raw = (
                    get_col(row, "AwardAmount", "AwardAmount-Montant", default="0")
                    .replace("$", "")
                    .replace(",", "")
                )
                try:
                    amount = round(float(amount_raw), 2) if amount_raw else 0.0
                except ValueError:
                    continue
                if amount <= 0:
                    continue

                years_set.add(fy)
                label = get_col(row, "ResearchSubjectEN", default=code)

                if code not in sectors:
                    sectors[code] = {
                        "id": code,
                        "sector": label,
                        "byYear": {},
                        "grants": [],
                    }
                elif sectors[code]["sector"] == code and label != code:
                    sectors[code]["sector"] = label

                app_id = get_col(row, "ApplicationID", default=f"{filepath}-{row_idx}")
                key = (fy, app_id, code)
                if key in deduped_grants:
                    deduped_grants[key]["amount"] = round(
                        deduped_grants[key]["amount"] + amount, 2
                    )
                else:
                    grant_obj = {
                        "fy": fy,
                        "amount": amount,
                        "pi": get_col(row, "Name-Nom", default="Unknown"),
                        "institution": get_col(
                            row, "Institution-Établissement", default="Unknown"
                        ),
                        "program": get_col(row, "ProgramNameEN"),
                        "title": get_col(row, "ApplicationTitle", "Title-Titre"),
                        "keywords": get_col(row, "ApplicationKeywords"),
                    }
                    deduped_grants[key] = grant_obj
                    sectors[code]["grants"].append(grant_obj)

    if not years_set:
        print("No valid NSERC grant records found.")
        return

    years = sorted(years_set)
    latest_yr = str(years[-1])

    for (fy, _, code), g in deduped_grants.items():
        yr_bucket = sectors[code]["byYear"].setdefault(str(fy), {"cap": 0.0, "count": 0})
        yr_bucket["cap"] = round(yr_bucket["cap"] + g["amount"], 2)
        yr_bucket["count"] += 1

    tickers = list(sectors.values())
    for t in tickers:
        t["byYear"] = {
            str(y): t["byYear"].get(str(y), {"cap": 0.0, "count": 0})
            for y in years
        }
        t["grants"].sort(key=lambda g: (g["fy"], g["amount"]), reverse=True)
        t["grants"] = t["grants"][:MAX_GRANTS_PER_TICKER]

    tickers.sort(key=lambda x: x["byYear"][latest_yr]["cap"], reverse=True)

    out_dir = os.path.dirname(NSERC_OUTPUT_FILE)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(NSERC_OUTPUT_FILE, "w", encoding="utf-8") as out:
        json.dump(tickers, out, separators=(",", ":"), ensure_ascii=False)

    print(f"Saved {len(tickers)} tickers sorted by FY{latest_yr} cap to {NSERC_OUTPUT_FILE}")


if __name__ == "__main__":
    build_nserc_index()