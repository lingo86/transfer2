"""
Generate one .txt file per industry_tag with:

  1. Primary Profile distribution (per posting)
  2. Seniority distribution (per posting)
  3. City × Salary distribution (per posting, with salary stats per city)
  4. Company Class distribution (per posting)
  5. Seniority × Primary Profile (per posting)
  6. Company Class × Primary Profile (per posting)
  7. Week-by-week distribution per company class
  8. Week-by-week distribution per primary profile
  9. Week-by-week distribution per seniority
  10. Top companies — total postings, recent openings, class, profiles

PLUS: One combined file for ALL INDUSTRY TAGS

All counts are per job posting (not per unique company).
A posting with multiple industry_tags counts in each tag file.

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
BASE_OUTPUT_DIR = "6.IndustryTagInsights"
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


def iso_week_label(date_str):
    """Convert 'YYYY-MM-DD' to 'YYYY-WNN' ISO week label."""
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        iso_year, iso_week, _ = dt.isocalendar()
        return f"{iso_year}-W{iso_week:02d}"
    except (ValueError, TypeError):
        return None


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
# Section 2: Seniority Distribution (per posting)
# ---------------------------------------------------------------------------
def build_seniority_section(postings):
    total = len(postings)
    sen_counts = defaultdict(int)
    for p in postings:
        sen = p.get("seniority") or "UNKNOWN"
        sen_counts[sen] += 1

    lines = []
    lines.append("=" * 60)
    lines.append(f"SENIORITY DISTRIBUTION ({total} postings)")
    lines.append("=" * 60)
    lines.extend(distribution_lines(sen_counts, total))
    lines.append("")
    return lines


# ---------------------------------------------------------------------------
# Section 3: City × Salary Distribution (per posting)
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
# Section 5: Seniority × Primary Profile (per posting)
# ---------------------------------------------------------------------------
def build_seniority_profile_section(postings):
    total = len(postings)
    sen_profile = defaultdict(lambda: defaultdict(int))
    sen_totals = defaultdict(int)

    for p in postings:
        pp = p.get("primary_profile")
        if not pp:
            continue
        sen = p.get("seniority") or "UNKNOWN"
        sen_profile[sen][pp] += 1
        sen_totals[sen] += 1

    sorted_sens = sorted(sen_totals.items(), key=lambda x: x[1], reverse=True)

    lines = []
    lines.append("=" * 60)
    lines.append("SENIORITY × PRIMARY PROFILE")
    lines.append("=" * 60)
    lines.append("")

    for sen, sen_total in sorted_sens:
        profiles = sen_profile[sen]
        sorted_profiles = sorted(profiles.items(), key=lambda x: x[1], reverse=True)
        prof_str = ", ".join(f"{p} {fmt_pct(cnt, sen_total)}" for p, cnt in sorted_profiles if cnt > 0)

        lines.append(f"  {sen} ({sen_total} postings, {fmt_pct(sen_total, total)} of industry):")
        lines.append(f"    {prof_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section 6: Company Class × Primary Profile (per posting)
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

        lines.append(f"  {cls} ({cls_total} postings, {fmt_pct(cls_total, total)} of industry):")
        lines.append(f"    {prof_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section 7: Week-by-week distribution per company class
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
# Section 8: Week-by-week distribution per primary profile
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
# Section 9: Week-by-week distribution per seniority
# ---------------------------------------------------------------------------
def build_weekly_seniority_section(postings):
    week_sen_counts = defaultdict(lambda: defaultdict(int))
    week_totals = defaultdict(int)

    for p in postings:
        week = iso_week_label(p.get("job_posted_date"))
        if not week:
            continue
        sen = p.get("seniority") or "UNKNOWN"
        week_sen_counts[week][sen] += 1
        week_totals[week] += 1

    sorted_weeks = sorted(week_totals.keys())

    lines = []
    lines.append("=" * 60)
    lines.append("WEEK-BY-WEEK DISTRIBUTION: SENIORITY")
    lines.append("=" * 60)
    lines.append("")

    for week in sorted_weeks:
        wt = week_totals[week]
        sen_counts = week_sen_counts[week]
        sorted_sens = sorted(sen_counts.items(), key=lambda x: x[1], reverse=True)
        sen_str = ", ".join(f"{s} {fmt_pct(cnt, wt)}" for s, cnt in sorted_sens if cnt > 0)

        lines.append(f"  {week} ({wt} postings):")
        lines.append(f"    {sen_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Section 10: Top Companies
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
                "company_class": set(),
                "total": 0,
                "recent": 0,
                "seniorities": set(),
                "profiles": defaultdict(int),
            }

        c = companies[cid]
        c["total"] += 1
        c["seniorities"].add(p.get("seniority") or "UNKNOWN")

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
        classes = ", ".join(sorted(data["company_class"])) if data["company_class"] else "—"
        seniorities = ", ".join(sorted(data["seniorities"]))

        recent_str = f", {r} recent (last {RECENT_DAYS}d)" if r > 0 else ""
        lines.append(f"  {name}: {t} postings ({fmt_pct(t, total)} of industry){recent_str}")
        lines.append(f"    Class: {classes}")
        lines.append(f"    Seniorities: {seniorities}")

        prof_parts = sorted(data["profiles"].items(), key=lambda x: x[1], reverse=True)
        prof_str = ", ".join(f"{pname} {fmt_pct(cnt, t)}" for pname, cnt in prof_parts)
        lines.append(f"    Profiles: {prof_str}")
        lines.append("")

    return lines


# ---------------------------------------------------------------------------
# Generate report for an industry tag
# ---------------------------------------------------------------------------
def generate_report(industry_label, postings):
    """Generate all report sections for given postings."""
    total = len(postings)

    lines = []
    lines.append(f"# Industry-tag-level job market snapshot for {industry_label}. All counts are per job posting. A posting with multiple industry tags counts in each tag file. Cross-tabulations show seniority vs profile and company class vs profile overlap. Includes city-wise salary distributions, weekly trends, and top companies in this industry.")
    lines.append("")
    lines.append(f"Total postings: {total}")
    lines.append("")

    lines.extend(build_profile_section(postings))
    lines.extend(build_seniority_section(postings))
    lines.extend(build_city_salary_section(postings))
    lines.extend(build_company_class_section(postings))
    lines.extend(build_seniority_profile_section(postings))
    lines.extend(build_class_profile_section(postings))
    lines.extend(build_weekly_class_section(postings))
    lines.extend(build_weekly_profile_section(postings))
    lines.extend(build_weekly_seniority_section(postings))
    lines.extend(build_top_companies_section(postings))

    return lines


# ---------------------------------------------------------------------------
# Process one industry tag
# ---------------------------------------------------------------------------
def process_industry(tag_name, postings, output_dir):
    label = tag_name if tag_name else "UNKNOWN"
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

    tag_groups = defaultdict(list)
    for p in all_postings:
        tags = p.get("industry_tags") or []
        if not tags:
            tag_groups["UNKNOWN"].append(p)
        else:
            for tag in tags:
                tag_groups[tag].append(p)

    print(f"Found {len(tag_groups)} distinct industry tags\n")

    # Process individual industry tags
    print("Processing individual industry tags:")
    for tag in sorted(tag_groups.keys()):
        process_industry(tag, tag_groups[tag], BASE_OUTPUT_DIR)

    # Process ALL INDUSTRY TAGS combined
    print("\nProcessing ALL INDUSTRY TAGS combined:")
    lines = generate_report("ALL_INDUSTRY_TAGS", all_postings)
    filepath = os.path.join(BASE_OUTPUT_DIR, "ALL_INDUSTRY_TAGS.txt")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"  ALL_INDUSTRY_TAGS: {len(all_postings)} postings")
    print(f"    -> {filepath}")

    print("\nDone!")


if __name__ == "__main__":
    main()