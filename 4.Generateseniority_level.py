"""
Generate one .txt file per seniority level with:

  1. Primary Profile distribution (per posting)
  2. City × Salary distribution (per posting, with salary stats per city)
  3. Industry Tag distribution (per posting)
  4. Company Class distribution (per posting)
  5. Company Class × Primary Profile (per posting)
  6. Industry Tag × Primary Profile (per posting)
  7. Top companies — total postings at this seniority, recent openings, tags, class
  8. Week-by-week job distribution per industry tag
  9. Week-by-week job distribution per company class
  10. Week-by-week job distribution per primary profile

PLUS: One combined file for ALL SENIORITY LEVELS

All counts are per job posting (not per unique company).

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
BASE_OUTPUT_DIR = "4.SeniorityInsights"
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
    return [f"{indent}{label}: {count} ({fmt_pct(count, total)})" for label, count in sorted_items if count > 0]


# ---------------------------------------------------------------------------
# Section 1: Primary Profile Distribution (per posting)
# ---------------------------------------------------------------------------
def build_profile_section(postings):
    total = len(postings)
    profile_counts = defaultdict(int)
    for p in postings:
        pp = p.get("primary_profile")
        if pp:
            profile_counts[pp] += 1

    no_profile = total - sum(profile_counts.values())

    lines = []
    lines.append("=" * 60)
    lines.append(f"PRIMARY PROFILE DISTRIBUTION ({total} postings)")
    lines.append("=" * 60)
    lines.extend(distribution_lines(profile_counts, total))
    if no_profile > 0:
        lines.append(f"    (no profile): {no_profile} ({fmt_pct(no_profile, total)})")
    lines.append("")
    return lines


# ---------------------------------------------------------------------------
# Section 2: City × Salary Distribution (per posting)
# ---------------------------------------------------------------------------
def build_city_salary_section(postings):
    total = len(postings)

    city_data = defaultdict(lambda: {
        "count": 0,
        "estimated": [],
        "min_vals": [],
        "max_vals": [],
    })

    for p in postings:
        city = p.get("job_location") or "Unknown_Location"
        cd = city_data[city]
        cd["count"] += 1

        est = p.get("estimated_salary")
        if est is not None:
            cd["estimated"].append(est)
        mn = p.get("min_salary")
        if mn is not None:
            cd["min_vals"].append(mn)
        mx = p.get("max_salary")
        if mx is not None:
            cd["max_vals"].append(mx)

    sorted_cities = sorted(city_data.items(), key=lambda x: x[1]["count"], reverse=True)

    lines = []
    lines.append("=" * 60)
    lines.append(f"CITY × SALARY DISTRIBUTION ({total} postings)")
    lines.append("=" * 60)
    lines.append("")

    for city, cd in sorted_cities:
        count = cd["count"]
        lines.append(f"  {city}: {count} postings ({fmt_pct(count, total)})")

        est = cd["estimated"]
        if est:
            lines.append(f"    Salary data available: {len(est)} postings")
            if cd["min_vals"]:
                lines.append(f"    Min salary range: {min(cd['min_vals']):.1f} - {max(cd['min_vals']):.1f} LPA")
            if cd["max_vals"]:
                lines.append(f"    Max salary range: {min(cd['max_vals']):.1f} - {max(cd['max_vals']):.1f} LPA")
            lines.append(f"    Estimated salary — median: {statistics.median(est):.1f}, avg: {statistics.mean(est):.1f}, min: {min(est):.1f}, max: {max(est):.1f} LPA")
        else:
            lines.append(f"    No salary data")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section 3: Industry Tag Distribution (per posting)
# ---------------------------------------------------------------------------
def build_industry_section(postings):
    total = len(postings)
    tag_counts = defaultdict(int)
    for p in postings:
        for tag in p.get("industry_tags") or []:
            tag_counts[tag] += 1

    lines = []
    lines.append("=" * 60)
    lines.append(f"INDUSTRY TAG DISTRIBUTION ({total} postings)")
    lines.append("=" * 60)
    lines.extend(distribution_lines(tag_counts, total))
    lines.append("")
    return lines


# ---------------------------------------------------------------------------
# Section 4: Company Class Distribution (per posting)
# ---------------------------------------------------------------------------
def build_company_class_section(postings):
    total = len(postings)
    class_counts = defaultdict(int)
    for p in postings:
        for cls in p.get("company_class") or []:
            class_counts[cls] += 1

    lines = []
    lines.append("=" * 60)
    lines.append(f"COMPANY CLASS DISTRIBUTION ({total} postings)")
    lines.append("=" * 60)
    lines.extend(distribution_lines(class_counts, total))
    lines.append("")
    return lines


# ---------------------------------------------------------------------------
# Section 5: Company Class × Primary Profile (per posting)
# ---------------------------------------------------------------------------
def build_class_profile_section(postings):
    total = len(postings)
    class_profile = defaultdict(lambda: defaultdict(int))
    class_totals = defaultdict(int)

    for p in postings:
        pp = p.get("primary_profile")
        if not pp:
            continue
        for cls in p.get("company_class") or []:
            class_profile[cls][pp] += 1
            class_totals[cls] += 1

    sorted_classes = sorted(class_totals.items(), key=lambda x: x[1], reverse=True)

    lines = []
    lines.append("=" * 60)
    lines.append("COMPANY CLASS × PRIMARY PROFILE")
    lines.append("=" * 60)
    lines.append("")

    for cls, cls_total in sorted_classes:
        profiles = class_profile[cls]
        sorted_profiles = sorted(profiles.items(), key=lambda x: x[1], reverse=True)
        prof_str = ", ".join(f"{p} {fmt_pct(cnt, cls_total)}" for p, cnt in sorted_profiles if cnt > 0)

        lines.append(f"  {cls} ({cls_total} postings, {fmt_pct(cls_total, total)} of seniority):")
        lines.append(f"    {prof_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section 6: Industry Tag × Primary Profile (per posting)
# ---------------------------------------------------------------------------
def build_industry_profile_section(postings):
    total = len(postings)
    tag_profile = defaultdict(lambda: defaultdict(int))
    tag_totals = defaultdict(int)

    for p in postings:
        pp = p.get("primary_profile")
        if not pp:
            continue
        for tag in p.get("industry_tags") or []:
            tag_profile[tag][pp] += 1
            tag_totals[tag] += 1

    sorted_tags = sorted(tag_totals.items(), key=lambda x: x[1], reverse=True)

    lines = []
    lines.append("=" * 60)
    lines.append("INDUSTRY TAG × PRIMARY PROFILE")
    lines.append("=" * 60)
    lines.append("")

    for tag, tag_total in sorted_tags:
        profiles = tag_profile[tag]
        sorted_profiles = sorted(profiles.items(), key=lambda x: x[1], reverse=True)
        prof_str = ", ".join(f"{p} {fmt_pct(cnt, tag_total)}" for p, cnt in sorted_profiles if cnt > 0)

        lines.append(f"  {tag} ({tag_total} postings, {fmt_pct(tag_total, total)} of seniority):")
        lines.append(f"    {prof_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section 7: Top Companies
# ---------------------------------------------------------------------------
def build_top_companies_section(postings):
    return []
    total = len(postings)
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
                "profiles": defaultdict(int),
            }

        c = companies[cid]
        c["total"] += 1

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

    sorted_companies = sorted(companies.values(), key=lambda x: x["total"], reverse=True)

    lines = []
    lines.append("=" * 60)
    lines.append("TOP COMPANIES")
    lines.append("=" * 60)
    lines.append("")

    for data in sorted_companies:
        name = data["name"]
        t = data["total"]
        r = data["recent"]
        tags = ", ".join(sorted(data["industry_tags"])) if data["industry_tags"] else "—"
        classes = ", ".join(sorted(data["company_class"])) if data["company_class"] else "—"

        recent_str = f", {r} recent (last {RECENT_DAYS}d)" if r > 0 else ""
        lines.append(f"  {name}: {t} postings ({fmt_pct(t, total)} of seniority){recent_str}")
        lines.append(f"    Class: {classes}")
        lines.append(f"    Industry: {tags}")

        prof_parts = sorted(data["profiles"].items(), key=lambda x: x[1], reverse=True)
        prof_str = ", ".join(f"{pname} {fmt_pct(cnt, t)}" for pname, cnt in prof_parts)
        lines.append(f"    Profiles: {prof_str}")
        lines.append("")

    return lines


def iso_week_label(date_str):
    """Convert 'YYYY-MM-DD' to 'YYYY-WNN' ISO week label."""
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        iso_year, iso_week, _ = dt.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Section 8: Week-by-week distribution per industry tag
# ---------------------------------------------------------------------------
def build_weekly_industry_section(postings):
    week_tag_counts = defaultdict(lambda: defaultdict(int))
    week_totals = defaultdict(int)

    for p in postings:
        week = iso_week_label(p.get("job_posted_date"))
        if not week:
            continue
        week_totals[week] += 1
        for tag in p.get("industry_tags") or []:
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
# Section 9: Week-by-week distribution per company class
# ---------------------------------------------------------------------------
def build_weekly_class_section(postings):
    week_class_counts = defaultdict(lambda: defaultdict(int))
    week_totals = defaultdict(int)

    for p in postings:
        week = iso_week_label(p.get("job_posted_date"))
        if not week:
            continue
        week_totals[week] += 1
        for cls in p.get("company_class") or []:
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
# Section 10: Week-by-week distribution per primary profile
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
# Generate report for a seniority level
# ---------------------------------------------------------------------------
def generate_report(seniority_label, postings):
    """Generate all report sections for given postings."""
    total = len(postings)

    lines = []
    lines.append(f"# Seniority-level job market snapshot for {seniority_label}. All counts are per job posting. Industry tags and company classes are counted per posting (a posting with multiple tags counts in each). Cross-tabulations show class vs profile and industry vs profile overlap. Includes city-wise salary distributions and top companies at this seniority level.")
    lines.append("")
    lines.append(f"Total postings: {total}")
    lines.append("")

    lines.extend(build_profile_section(postings))
    lines.extend(build_city_salary_section(postings))
    lines.extend(build_industry_section(postings))
    lines.extend(build_company_class_section(postings))
    lines.extend(build_class_profile_section(postings))
    lines.extend(build_industry_profile_section(postings))
    lines.extend(build_weekly_industry_section(postings))
    lines.extend(build_weekly_class_section(postings))
    lines.extend(build_weekly_profile_section(postings))
    lines.extend(build_top_companies_section(postings))

    return lines


# ---------------------------------------------------------------------------
# Process one seniority level
# ---------------------------------------------------------------------------
def process_seniority(seniority, postings, output_dir):
    label = seniority if seniority else "UNKNOWN"
    total = len(postings)
    print(f"  {label}: {total} postings")

    lines = generate_report(label, postings)

    filename = f"{label.replace(' ', '_').replace('/', '_')}.txt"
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

    seniority_groups = defaultdict(list)
    for p in all_postings:
        sen = p.get("seniority") or "UNKNOWN"
        seniority_groups[sen].append(p)

    print(f"Found {len(seniority_groups)} distinct seniority levels\n")

    # Process individual seniority levels
    print("Processing individual seniority levels:")
    for sen in sorted(seniority_groups.keys()):
        process_seniority(sen, seniority_groups[sen], BASE_OUTPUT_DIR)

    # Process ALL SENIORITY LEVELS combined
    print("\nProcessing ALL SENIORITY LEVELS combined:")
    lines = generate_report("ALL_SENIORITY_LEVELS", all_postings)
    filepath = os.path.join(BASE_OUTPUT_DIR, "ALL_SENIORITY_LEVELS.txt")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"  ALL_SENIORITY_LEVELS: {len(all_postings)} postings")
    print(f"    -> {filepath}")

    print("\nDone!")


if __name__ == "__main__":
    main()