"""
Generate one .txt file per job_location with:

  1. Industry tag distribution — per unique company
  2. Company class distribution — per unique company
  3. Company Class × Industry Tag overlap
  4. Company Class × Primary Profile distribution
  5. Industry Tag × Primary Profile distribution
  6. Week-by-week job distribution per industry tag
  7. Week-by-week job distribution per company class
  8. Primary profile distribution (per seniority + ALL, per posting)
  9. Salary ranges per seniority level
  10. Top companies — total postings, recent openings (7d), industry tags, company class

PLUS: One combined file for ALL CITIES

Requires: MongoDB access via ingomongo
"""

import os
import statistics
from collections import defaultdict
from datetime import datetime, timedelta

from ingomongo.base import BaseColl


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BASE_OUTPUT_DIR = "3.CityInsights"
RECENT_DAYS = 7


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def pct(count, total):
    if total == 0:
        return 0.0
    return (count / total) * 100


def fmt_pct(count, total):
    return f"{pct(count, total):.1f}%"


def distribution_lines(counter, total, indent="    "):
    sorted_items = sorted(counter.items(), key=lambda x: x[1], reverse=True)
    return [f"{indent}{label}: {fmt_pct(count, total)}" for label, count in sorted_items if count > 0]


def seniority_order(groups):
    keys = sorted(k for k in groups if k != "ALL")
    return ["ALL"] + keys


def group_by_seniority(postings):
    groups = defaultdict(list)
    for p in postings:
        sen = p.get("seniority", "UNKNOWN")
        groups[sen].append(p)
    groups["ALL"] = postings
    return groups


def iso_week_label(date_str):
    """Convert 'YYYY-MM-DD' to 'YYYY-WNN' ISO week label."""
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        iso_year, iso_week, _ = dt.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Extract unique companies from postings
# ---------------------------------------------------------------------------
def extract_companies(postings):
    cutoff = (datetime.now() - timedelta(days=RECENT_DAYS)).strftime("%Y-%m-%d")
    companies = {}

    for p in postings:
        cid = p.get("company_id", "UNKNOWN")
        if cid not in companies:
            companies[cid] = {
                "name": p.get("company_name", "UNKNOWN"),
                "industry_tags": set(),
                "company_class": set(),
                "total": 0,
                "recent": 0,
                "seniorities": set(),
                "profiles": defaultdict(int),
            }

        c = companies[cid]
        c["total"] += 1
        c["seniorities"].add(p.get("seniority", "UNKNOWN"))

        for tag in p.get("industry_tags") or []:
            c["industry_tags"].add(tag)
        for cls in p.get("company_class") or []:
            c["company_class"].add(cls)

        pp = p.get("primary_profile")
        if pp:
            c["profiles"][pp] += 1

        posted = p.get("job_posted_date", "")
        if posted >= cutoff:
            c["recent"] += 1

    return companies


# ---------------------------------------------------------------------------
# Build company lookup: company_id -> {industry_tags, company_class}
# ---------------------------------------------------------------------------
def build_company_lookup(companies):
    """Returns dict: company_id -> company data (for joining with postings)."""
    return companies


# ---------------------------------------------------------------------------
# Section: Industry tags per unique company
# ---------------------------------------------------------------------------
def build_industry_section(companies):
    total_companies = len(companies)
    tag_counts = defaultdict(int)
    for c in companies.values():
        for tag in c["industry_tags"]:
            tag_counts[tag] += 1

    lines = []
    lines.append("=" * 60)
    lines.append(f"INDUSTRY TAG DISTRIBUTION (per unique company, {total_companies} companies)")
    lines.append("=" * 60)
    lines.extend(distribution_lines(tag_counts, total_companies))
    lines.append("")
    return lines


# ---------------------------------------------------------------------------
# Section: Company class per unique company
# ---------------------------------------------------------------------------
def build_company_class_section(companies):
    total_companies = len(companies)
    class_counts = defaultdict(int)
    for c in companies.values():
        for cls in c["company_class"]:
            class_counts[cls] += 1

    lines = []
    lines.append("=" * 60)
    lines.append(f"COMPANY CLASS DISTRIBUTION (per unique company, {total_companies} companies)")
    lines.append("=" * 60)
    lines.extend(distribution_lines(class_counts, total_companies))
    lines.append("")
    return lines


# ---------------------------------------------------------------------------
# Section: Company Class × Industry Tag overlap
# ---------------------------------------------------------------------------
def build_class_industry_overlap(companies):
    total_companies = len(companies)

    class_to_companies = defaultdict(list)
    for cid, c in companies.items():
        for cls in c["company_class"]:
            class_to_companies[cls].append(c)

    sorted_classes = sorted(class_to_companies.items(), key=lambda x: len(x[1]), reverse=True)

    lines = []
    lines.append("=" * 60)
    lines.append("COMPANY CLASS × INDUSTRY TAG OVERLAP")
    lines.append("=" * 60)
    lines.append("")

    for cls, cls_companies in sorted_classes:
        cls_total = len(cls_companies)
        tag_counts = defaultdict(int)
        for c in cls_companies:
            for tag in c["industry_tags"]:
                tag_counts[tag] += 1

        sorted_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)
        tag_str = ", ".join(f"{tag} {fmt_pct(cnt, cls_total)}" for tag, cnt in sorted_tags if cnt > 0)

        lines.append(f"  {cls} ({cls_total} companies, {fmt_pct(cls_total, total_companies)} of city):")
        lines.append(f"    {tag_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section: Company Class × Primary Profile distribution
# ---------------------------------------------------------------------------
def build_class_profile_overlap(companies, total_postings):
    class_to_postings = defaultdict(lambda: defaultdict(int))
    class_totals = defaultdict(int)

    for c in companies.values():
        for cls in c["company_class"]:
            for profile, count in c["profiles"].items():
                class_to_postings[cls][profile] += count
                class_totals[cls] += count

    sorted_classes = sorted(class_totals.items(), key=lambda x: x[1], reverse=True)

    lines = []
    lines.append("=" * 60)
    lines.append("COMPANY CLASS × PRIMARY PROFILE DISTRIBUTION")
    lines.append("=" * 60)
    lines.append("")

    for cls, cls_total in sorted_classes:
        profile_counts = class_to_postings[cls]
        sorted_profiles = sorted(profile_counts.items(), key=lambda x: x[1], reverse=True)
        prof_str = ", ".join(f"{p} {fmt_pct(cnt, cls_total)}" for p, cnt in sorted_profiles if cnt > 0)

        lines.append(f"  {cls} ({cls_total} postings, {fmt_pct(cls_total, total_postings)} of city):")
        lines.append(f"    {prof_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section: Industry Tag × Primary Profile distribution
# ---------------------------------------------------------------------------
def build_industry_profile_overlap(companies, total_postings):
    tag_to_postings = defaultdict(lambda: defaultdict(int))
    tag_totals = defaultdict(int)

    for c in companies.values():
        for tag in c["industry_tags"]:
            for profile, count in c["profiles"].items():
                tag_to_postings[tag][profile] += count
                tag_totals[tag] += count

    sorted_tags = sorted(tag_totals.items(), key=lambda x: x[1], reverse=True)

    lines = []
    lines.append("=" * 60)
    lines.append("INDUSTRY TAG × PRIMARY PROFILE DISTRIBUTION")
    lines.append("=" * 60)
    lines.append("")

    for tag, tag_total in sorted_tags:
        profile_counts = tag_to_postings[tag]
        sorted_profiles = sorted(profile_counts.items(), key=lambda x: x[1], reverse=True)
        prof_str = ", ".join(f"{p} {fmt_pct(cnt, tag_total)}" for p, cnt in sorted_profiles if cnt > 0)

        lines.append(f"  {tag} ({tag_total} postings, {fmt_pct(tag_total, total_postings)} of city):")
        lines.append(f"    {prof_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section: Week-by-week distribution per industry tag
# ---------------------------------------------------------------------------
def build_weekly_industry_section(postings, companies):
    """For each week, show distribution of postings across industry tags."""
    # Build posting -> industry tags via company_id
    week_tag_counts = defaultdict(lambda: defaultdict(int))
    week_totals = defaultdict(int)

    for p in postings:
        week = iso_week_label(p.get("job_posted_date"))
        if not week:
            continue
        cid = p.get("company_id", "UNKNOWN")
        c = companies.get(cid)
        tags = c["industry_tags"] if c else set()
        week_totals[week] += 1
        for tag in tags:
            week_tag_counts[week][tag] += 1

    sorted_weeks = sorted(week_totals.keys())

    lines = []
    lines.append("=" * 60)
    lines.append("WEEK-BY-WEEK DISTRIBUTION: INDUSTRY TAGS")
    lines.append("=" * 60)
    lines.append("")

    for week in sorted_weeks:
        wt = week_totals[week]
        tag_counts = week_tag_counts[week]
        sorted_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)
        tag_str = ", ".join(f"{tag} {fmt_pct(cnt, wt)}" for tag, cnt in sorted_tags if cnt > 0)

        lines.append(f"  {week} ({wt} postings):")
        lines.append(f"    {tag_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section: Week-by-week distribution per company class
# ---------------------------------------------------------------------------
def build_weekly_class_section(postings, companies):
    """For each week, show distribution of postings across company classes."""
    week_class_counts = defaultdict(lambda: defaultdict(int))
    week_totals = defaultdict(int)

    for p in postings:
        week = iso_week_label(p.get("job_posted_date"))
        if not week:
            continue
        cid = p.get("company_id", "UNKNOWN")
        c = companies.get(cid)
        classes = c["company_class"] if c else set()
        week_totals[week] += 1
        for cls in classes:
            week_class_counts[week][cls] += 1

    sorted_weeks = sorted(week_totals.keys())

    lines = []
    lines.append("=" * 60)
    lines.append("WEEK-BY-WEEK DISTRIBUTION: COMPANY CLASS")
    lines.append("=" * 60)
    lines.append("")

    for week in sorted_weeks:
        wt = week_totals[week]
        class_counts = week_class_counts[week]
        sorted_classes = sorted(class_counts.items(), key=lambda x: x[1], reverse=True)
        cls_str = ", ".join(f"{cls} {fmt_pct(cnt, wt)}" for cls, cnt in sorted_classes if cnt > 0)

        lines.append(f"  {week} ({wt} postings):")
        lines.append(f"    {cls_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section: Week-by-week distribution per primary profile
# ---------------------------------------------------------------------------
def build_weekly_profile_section(postings):
    week_profile_counts = defaultdict(lambda: defaultdict(int))
    week_totals = defaultdict(int)

    for p in postings:
        week = iso_week_label(p.get("job_posted_date"))
        if not week:
            continue
        pp = p.get("primary_profile")
        if pp:
            week_profile_counts[week][pp] += 1
        week_totals[week] += 1

    sorted_weeks = sorted(week_totals.keys())

    lines = []
    lines.append("=" * 60)
    lines.append("WEEK-BY-WEEK DISTRIBUTION: PRIMARY PROFILE")
    lines.append("=" * 60)
    lines.append("")

    for week in sorted_weeks:
        wt = week_totals[week]
        profile_counts = week_profile_counts[week]
        sorted_profiles = sorted(profile_counts.items(), key=lambda x: x[1], reverse=True)
        prof_str = ", ".join(f"{p} {fmt_pct(cnt, wt)}" for p, cnt in sorted_profiles if cnt > 0)

        lines.append(f"  {week} ({wt} postings):")
        lines.append(f"    {prof_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section: Primary profile distribution (per posting, per seniority)
# ---------------------------------------------------------------------------
def build_primary_profile_section(sen_groups, sen_keys):
    lines = []
    lines.append("=" * 60)
    lines.append("PRIMARY PROFILE DISTRIBUTION")
    lines.append("=" * 60)

    for sen in sen_keys:
        postings = sen_groups[sen]
        total = len(postings)
        profile_counts = defaultdict(int)
        for p in postings:
            pp = p.get("primary_profile")
            if pp:
                profile_counts[pp] += 1

        lines.append(f"  [{sen}] ({total} postings)")
        lines.extend(distribution_lines(profile_counts, total))
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section: Salary ranges per seniority
# ---------------------------------------------------------------------------
def build_salary_section(sen_groups, sen_keys):
    lines = []
    lines.append("=" * 60)
    lines.append("SALARY RANGES BY SENIORITY")
    lines.append("=" * 60)

    for sen in sen_keys:
        postings = sen_groups[sen]
        est_vals = [p["estimated_salary"] for p in postings if p.get("estimated_salary") is not None]
        min_vals = [p["min_salary"] for p in postings if p.get("min_salary") is not None]
        max_vals = [p["max_salary"] for p in postings if p.get("max_salary") is not None]

        if not est_vals:
            continue

        lines.append(f"  [{sen}] ({len(est_vals)} postings with salary data)")
        if min_vals:
            lines.append(f"    Min salary range: {min(min_vals):.1f} - {max(min_vals):.1f}")
        if max_vals:
            lines.append(f"    Max salary range: {min(max_vals):.1f} - {max(max_vals):.1f}")
        lines.append(f"    Estimated salary — median: {statistics.median(est_vals):.1f}, avg: {statistics.mean(est_vals):.1f}, min: {min(est_vals):.1f}, max: {max(est_vals):.1f}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section: Top companies
# ---------------------------------------------------------------------------
def build_top_companies_section(companies, total_postings):
    return []
    sorted_companies = sorted(companies.values(), key=lambda x: x["total"], reverse=True)

    lines = []
    lines.append("=" * 60)
    lines.append("TOP COMPANIES")
    lines.append("=" * 60)

    for data in sorted_companies:
        name = data["name"]
        t = data["total"]
        r = data["recent"]
        seniorities = ", ".join(sorted(data["seniorities"]))
        tags = ", ".join(sorted(data["industry_tags"])) if data["industry_tags"] else "—"
        classes = ", ".join(sorted(data["company_class"])) if data["company_class"] else "—"

        recent_str = f", {r} recent (last {RECENT_DAYS}d)" if r > 0 else ""
        lines.append(f"  {name}: {t} postings ({fmt_pct(t, total_postings)} of city){recent_str}")
        lines.append(f"    Class: {classes}")
        lines.append(f"    Industry: {tags}")
        lines.append(f"    Seniorities: {seniorities}")

        prof_parts = sorted(data["profiles"].items(), key=lambda x: x[1], reverse=True)
        prof_str = ", ".join(f"{pname} {fmt_pct(cnt, t)}" for pname, cnt in prof_parts)
        lines.append(f"    Profiles: {prof_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Generate report for a location
# ---------------------------------------------------------------------------
def generate_report(location_label, postings):
    """Generate all report sections for given postings."""
    total = len(postings)
    companies = extract_companies(postings)
    sen_groups = group_by_seniority(postings)
    sen_keys = seniority_order(sen_groups)

    lines = []
    lines.append(f"# City-level job market snapshot for {location_label}. Industry tags and company classes counted per unique company. Cross-tabulations show class vs industry, class vs profile, and industry vs profile overlap. Weekly trends show posting volume shifts by industry and company class. Includes salary distributions per seniority and top companies with classifications and recent openings.")
    lines.append("")
    lines.append(f"Total postings: {total}")
    lines.append(f"Unique companies: {len(companies)}")
    lines.append("")

    lines.extend(build_industry_section(companies))
    lines.extend(build_company_class_section(companies))
    lines.extend(build_class_industry_overlap(companies))
    lines.extend(build_class_profile_overlap(companies, total))
    lines.extend(build_industry_profile_overlap(companies, total))
    lines.extend(build_weekly_industry_section(postings, companies))
    lines.extend(build_weekly_class_section(postings, companies))
    lines.extend(build_weekly_profile_section(postings))
    lines.extend(build_primary_profile_section(sen_groups, sen_keys))
    lines.extend(build_salary_section(sen_groups, sen_keys))
    lines.extend(build_top_companies_section(companies, total))

    return lines


# ---------------------------------------------------------------------------
# Process one city
# ---------------------------------------------------------------------------
def process_city(city, postings, output_dir):
    city_label = city if city else "Unknown_Location"
    total = len(postings)
    print(f"  {city_label}: {total} postings")

    lines = generate_report(city_label, postings)

    filename = f"{city_label.replace(' ', '_').replace('/', '_')}.txt"
    filepath = os.path.join(output_dir, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"    -> {filepath}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    os.makedirs(BASE_OUTPUT_DIR, exist_ok=True)
    pm = BaseColl(coll_name="postingmeta", db_name="astrid")

    print("Fetching all validated postings...")
    all_postings = list(pm.fetch_all(query={
        "validated_categories": {"$exists": True},
    }))
    print(f"Total: {len(all_postings)} postings\n")

    city_groups = defaultdict(list)
    for p in all_postings:
        city = p.get("job_location") or "Unknown_Location"
        city_groups[city].append(p)

    print(f"Found {len(city_groups)} distinct cities\n")

    # Process individual cities
    print("Processing individual cities:")
    for city in sorted(city_groups.keys()):
        process_city(city, city_groups[city], BASE_OUTPUT_DIR)

    # Process ALL CITIES combined
    print("\nProcessing ALL CITIES combined:")
    lines = generate_report("ALL_CITIES", all_postings)
    filepath = os.path.join(BASE_OUTPUT_DIR, "ALL_CITIES.txt")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"  ALL_CITIES: {len(all_postings)} postings")
    print(f"    -> {filepath}")

    print("\nDone!")


if __name__ == "__main__":
    main()