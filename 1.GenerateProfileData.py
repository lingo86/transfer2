"""
Profile Insights Generator
===========================
Generates per primary_profile (all in one subdirectory under BASE_OUTPUT_DIR):

  1. A.salary_by_seniority_city.csv
  2. B.company_class.txt
  3. C.industry_spread.txt

Uses ALL postings for each primary profile (no date filtering).

Requires:
  - MongoDB access via ingomongo
"""

import csv
import os
import statistics
from collections import defaultdict

from ingomongo.base import BaseColl


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BASE_OUTPUT_DIR = "1.Profile_Insights"


# ===========================================================================
# Shared Helpers
# ===========================================================================
def _write_csv(output_dir, filename, description, header, rows):
    """Write a CSV file with a description comment."""
    filepath = os.path.join(output_dir, filename)
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        f.write(f"# {description}\n")
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    print(f"  -> {filename} ({len(rows)} rows)")


def _write_text(output_dir, filename, description, text):
    """Write a text file with a description comment."""
    filepath = os.path.join(output_dir, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"# {description}\n\n")
        f.write(text)
    print(f"  -> {filename}")


def get_all_profiles(pm):
    """Get all distinct primary profiles from the database."""
    profiles = pm.distinct("primary_profile", {"validated_categories": {"$exists": True}})
    return [p for p in profiles if p]


# ===========================================================================
# Profile Insight Generators
# ===========================================================================

def generate_salary_by_seniority_city(postings, output_dir):
    """
    Generate salary statistics grouped by seniority level and city.
    
    Args:
        postings: List of job posting documents
        output_dir: Directory to write output file
    """
    salary_data = defaultdict(lambda: {"min_vals": [], "max_vals": [], "estimated_vals": []})

    for posting in postings:
        seniority = posting.get("seniority", "UNKNOWN")
        city = posting.get("job_location", "UNKNOWN")
        key = (seniority, city)

        min_sal = posting.get("min_salary")
        max_sal = posting.get("max_salary")
        est_sal = posting.get("estimated_salary")

        if min_sal is not None:
            salary_data[key]["min_vals"].append(min_sal)
        if max_sal is not None:
            salary_data[key]["max_vals"].append(max_sal)
        if est_sal is not None:
            salary_data[key]["estimated_vals"].append(est_sal)

    rows = []
    for (seniority, city), data in sorted(salary_data.items()):
        count = len(data["estimated_vals"])
        if count == 0:
            continue
        rows.append([
            seniority, city, count,
            round(min(data["min_vals"]), 1) if data["min_vals"] else "",
            round(max(data["max_vals"]), 1) if data["max_vals"] else "",
            round(statistics.median(data["estimated_vals"]), 1),
            round(statistics.mean(data["estimated_vals"]), 1),
        ])

    rows.sort(key=lambda x: (x[0], -x[2]))

    _write_csv(
        output_dir, "A.salary_by_seniority_city.csv",
        "Salary statistics (min, max, median, avg estimated) grouped by seniority level and city. Derived from job postings with disclosed or estimated compensation. Higher posting_count indicates more reliable aggregates.",
        ["seniority", "city", "posting_count", "min_salary", "max_salary",
         "median_estimated_salary", "avg_estimated_salary"],
        rows,
    )


def generate_company_class_by_seniority(postings, output_dir):
    """
    Generate company class distribution by seniority level.
    
    Args:
        postings: List of job posting documents
        output_dir: Directory to write output file
    """
    class_counts = defaultdict(lambda: defaultdict(int))
    seniority_totals = defaultdict(int)

    for posting in postings:
        seniority = posting.get("seniority", "UNKNOWN")
        classes = posting.get("company_class", [])
        seniority_totals[seniority] += 1
        seniority_totals["ALL_SENIORITY"] += 1
        if classes:
            for cls in classes:
                class_counts[seniority][cls] += 1
                class_counts["ALL_SENIORITY"][cls] += 1

    lines = []
    seniority_order = ["ALL_SENIORITY"] + sorted(k for k in class_counts if k != "ALL_SENIORITY")

    for seniority in seniority_order:
        total = seniority_totals[seniority]
        sorted_classes = sorted(class_counts[seniority].items(), key=lambda x: x[1], reverse=True)
        class_str = ", ".join(f"{cls} ({round(count * 100 / total, 1)}%)" for cls, count in sorted_classes)
        lines.append(f"## {seniority}\nCompany Class: {class_str}")

    _write_text(
        output_dir, "B.company_class.txt",
        "Distribution of company classifications (e.g. startup, enterprise, FAANG) per seniority level. Percentages show what fraction of postings at each seniority come from each company class. ALL_SENIORITY aggregates across levels.",
        "\n\n".join(lines),
    )


def generate_industry_spread(postings, output_dir):
    """
    Generate industry tag distribution across all postings.
    
    Args:
        postings: List of job posting documents
        output_dir: Directory to write output file
    """
    tag_counts = defaultdict(int)
    total = len(postings)

    for posting in postings:
        tags = posting.get("industry_tags", [])
        if tags:
            for tag in tags:
                tag_counts[tag] += 1

    sorted_tags = sorted(tag_counts.items(), key=lambda x: -x[1])
    tag_str = ", ".join(f"{tag} ({round(count * 100 / total, 1)}%)" for tag, count in sorted_tags)

    _write_text(
        output_dir, "C.industry_spread.txt",
        "Percentage breakdown of industry tags across all postings for this profile. Shows which industries are hiring most for this role type. A single posting can have multiple industry tags so percentages may exceed 100%.",
        f"Industries: {tag_str}",
    )


INSIGHT_GENERATORS = [
    generate_salary_by_seniority_city,
    generate_company_class_by_seniority,
    generate_industry_spread,
]


# ===========================================================================
# Main
# ===========================================================================
def main():
    """Main execution function."""
    os.makedirs(BASE_OUTPUT_DIR, exist_ok=True)
    pm = BaseColl(coll_name="postingmeta", db_name="astrid")

    profiles = get_all_profiles(pm)
    print(f"Found {len(profiles)} distinct primary profiles\n")

    for profile in profiles:
        print(f"{'='*60}")
        print(f"Processing: {profile}")
        print(f"{'='*60}")

        folder_name = profile.replace("/", "_").replace("\\", "_").strip()
        output_dir = os.path.join(BASE_OUTPUT_DIR, folder_name)
        os.makedirs(output_dir, exist_ok=True)

        # Fetch ALL postings for this profile (no date/company filtering)
        all_postings = list(pm.fetch_all(query={
            "validated_categories": {"$exists": True},
            "primary_profile": profile,
        }))
        print(f"  Total postings: {len(all_postings)}")

        if all_postings:
            # Generate all insight files
            for generator in INSIGHT_GENERATORS:
                generator(all_postings, output_dir)
        else:
            print("  No postings found, skipping")

        print()

    print("Done! All profile insights generated.")


if __name__ == "__main__":
    main()