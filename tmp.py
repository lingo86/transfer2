"""
Generate pct_profile_skill_breakdowns.txt per primary profile.

Output structure (single .txt file per profile):
  - Core distribution per seniority + ALL
  - Auxiliary distribution per seniority + ALL
  - Auxiliary-by-core cross-tab per seniority + ALL
  - Core profile skill breakdowns (ALL levels only) with prevalence bands
  - Auxiliary profile skill breakdowns (ALL levels only) with prevalence bands
  - Primary additional categories (ALL levels only) with prevalence bands

Prevalence bands (per subcategory):
  > 50%: VERY HIGH | 25-50%: HIGH | 10-25%: MID | 2-10%: LOW | < 2%: VERY LOW

Skills listed in descending prevalence order, no raw percentages.

Requires:
  - filled_taxonomy.json
  - SECONDARY_PROFILES/ directory
  - MongoDB access via ingomongo
"""

import json
import os
from collections import defaultdict

from ingomongo.base import BaseColl


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
TAXONOMY_PATH = "filled_taxonomy.json"
PROFILES_DIR = "SECONDARY_PROFILES"
BASE_OUTPUT_DIR = "X.profile_insights"
MIN_PERCENTAGE = 0.1

PROFILE_FILE_MAP = {
    "AI & LLM Applications": "ai_llm_applications.json",
    "Backend Development": "backend_development.json",
    "Data Analytics & BI": "data_analytics_bi.json",
    "Data Engineering": "data_engineering.json",
    "Data Science & ML": "data_science_ml.json",
    "DevOps & Platform Engineering": "devops_platform_engineering.json",
    "Domain-Specific Development": "domain_specific_development.json",
    "Enterprise Platforms": "enterprise_platforms.json",
    "Frontend Development": "frontend_development.json",
    "Fullstack Development": "fullstack_development.json",
    "Generalist Software Engineer": "generalist_software_engineer.json",
    "Mobile Development": "mobile_development.json",
    "QA & Testing": "qa_testing.json",
    "Security Engineering": "security_engineering.json",
    "Systems & Embedded Engineering": "systems_embedded_engineering.json",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def pct(count, total):
    if total == 0:
        return 0.0
    return (count / total) * 100


def fmt_pct(count, total):
    return f"{pct(count, total):.1f}%"


def band(count, total):
    p = pct(count, total)
    if p > 50:
        return "VERY HIGH"
    elif p >= 25:
        return "HIGH"
    elif p >= 10:
        return "MID"
    elif p >= 2:
        return "LOW"
    else:
        return "VERY LOW"


def get_all_profiles(pm):
    profiles = pm.distinct("primary_profile", {"validated_categories": {"$exists": True}})
    return [p for p in profiles if p]


# ---------------------------------------------------------------------------
# Taxonomy
# ---------------------------------------------------------------------------
def load_taxonomy(filepath):
    with open(filepath, "r", encoding="utf-8") as f:
        taxonomy = json.load(f)

    skill_to_cat = {}
    category_structure = {}

    for category, subcategories in taxonomy.get("categories", {}).items():
        category_structure[category] = {}
        for subcategory, terms in subcategories.items():
            if subcategory == "_description":
                continue
            if not isinstance(terms, list):
                continue
            category_structure[category][subcategory] = terms
            for term in terms:
                skill_to_cat[term] = (category, subcategory)

    return skill_to_cat, category_structure


def load_profile_definition(filepath):
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Scope resolvers
# ---------------------------------------------------------------------------
def resolve_primary_additional_scope(primary_additional_categories, category_structure):
    cat_scope = {}
    knowledge_scope = {}

    for cat_name, subcat_list in primary_additional_categories.items():
        if cat_name not in category_structure:
            continue

        if cat_name == "Knowledge":
            for subcat in subcat_list:
                if subcat in category_structure["Knowledge"]:
                    knowledge_scope.setdefault(subcat, set(category_structure["Knowledge"][subcat]))
        else:
            cat_scope.setdefault(cat_name, {})
            for subcat in subcat_list:
                if subcat in category_structure[cat_name]:
                    cat_scope[cat_name].setdefault(subcat, set(category_structure[cat_name][subcat]))

    return cat_scope, knowledge_scope


def resolve_defining_scope(profile_node, category_structure):
    cat_scope = {}
    knowledge_scope = {}

    for cat_def in profile_node.get("defining_categories", []):
        cat_name = cat_def["category"]
        subcats_filter = cat_def.get("subcategories")

        if cat_name not in category_structure or cat_name == "Knowledge":
            continue

        cat_scope.setdefault(cat_name, {})

        if subcats_filter is None:
            for subcat, terms in category_structure[cat_name].items():
                cat_scope[cat_name].setdefault(subcat, set(terms))
        else:
            for subcat in subcats_filter:
                if subcat in category_structure[cat_name]:
                    cat_scope[cat_name].setdefault(subcat, set(category_structure[cat_name][subcat]))

    for knowledge_subcat in profile_node.get("defining_knowledge", []):
        terms = category_structure.get("Knowledge", {}).get(knowledge_subcat)
        if terms:
            knowledge_scope.setdefault(knowledge_subcat, set(terms))

    for cat_name, subcat_list in profile_node.get("additional_categories", {}).items():
        if cat_name not in category_structure:
            continue

        if cat_name == "Knowledge":
            for subcat in subcat_list:
                if subcat in category_structure["Knowledge"]:
                    knowledge_scope.setdefault(subcat, set(category_structure["Knowledge"][subcat]))
        else:
            cat_scope.setdefault(cat_name, {})
            for subcat in subcat_list:
                if subcat in category_structure[cat_name]:
                    cat_scope[cat_name].setdefault(subcat, set(category_structure[cat_name][subcat]))

    return cat_scope, knowledge_scope


# ---------------------------------------------------------------------------
# Skill aggregation
# ---------------------------------------------------------------------------
def aggregate_skills(postings, cat_scope, knowledge_scope):
    """Returns (cat_result, knowledge_result) with raw counts."""
    cat_posting_sets = {}
    subcat_posting_sets = {}
    skill_counts = {}

    for cat_name, subcats in cat_scope.items():
        cat_posting_sets[cat_name] = set()
        for subcat, terms in subcats.items():
            subcat_posting_sets[(cat_name, subcat)] = set()
            for term in terms:
                skill_counts[(cat_name, subcat, term)] = set()

    for idx, posting in enumerate(postings):
        terms_in_posting = set(posting.get("validated_taxonomy_terms", []))
        for cat_name, subcats in cat_scope.items():
            for subcat, scope_terms in subcats.items():
                for term in terms_in_posting & scope_terms:
                    skill_counts[(cat_name, subcat, term)].add(idx)
                    subcat_posting_sets[(cat_name, subcat)].add(idx)
                    cat_posting_sets[cat_name].add(idx)

    cat_result = {}
    for cat_name in cat_scope:
        cat_result[cat_name] = {"_count": len(cat_posting_sets[cat_name])}
        for subcat in cat_scope[cat_name]:
            subcat_count = len(subcat_posting_sets[(cat_name, subcat)])
            skills_list = []
            for term in cat_scope[cat_name][subcat]:
                tc = len(skill_counts[(cat_name, subcat, term)])
                if tc > 0:
                    skills_list.append((term, tc))
            skills_list.sort(key=lambda x: x[1], reverse=True)
            cat_result[cat_name][subcat] = {"_count": subcat_count, "skills": skills_list}

    # Knowledge
    know_subcat_sets = {}
    know_skill_counts = {}
    for subcat, terms in knowledge_scope.items():
        know_subcat_sets[subcat] = set()
        for term in terms:
            know_skill_counts[(subcat, term)] = set()

    for idx, posting in enumerate(postings):
        terms_in_posting = set(posting.get("validated_taxonomy_terms", []))
        for subcat, scope_terms in knowledge_scope.items():
            for term in terms_in_posting & scope_terms:
                know_skill_counts[(subcat, term)].add(idx)
                know_subcat_sets[subcat].add(idx)

    knowledge_result = {}
    for subcat in knowledge_scope:
        subcat_count = len(know_subcat_sets[subcat])
        skills_list = []
        for term in knowledge_scope[subcat]:
            tc = len(know_skill_counts[(subcat, term)])
            if tc > 0:
                skills_list.append((term, tc))
        skills_list.sort(key=lambda x: x[1], reverse=True)
        knowledge_result[subcat] = {"_count": subcat_count, "skills": skills_list}

    return cat_result, knowledge_result


# ---------------------------------------------------------------------------
# Format skill breakdown as ASCII lines with bands
# ---------------------------------------------------------------------------
def format_skill_lines(cat_result, knowledge_result, total, indent="  "):
    """
    Returns list of lines like:
      Category > Subcategory: BAND — skill1, skill2, skill3
    Sorted by subcategory count desc within each category (categories sorted by count desc).
    Excludes subcategories below MIN_PERCENTAGE.
    """
    lines = []

    # Non-knowledge categories
    sorted_cats = sorted(cat_result.keys(), key=lambda c: cat_result[c]["_count"], reverse=True)
    for cat_name in sorted_cats:
        cat_data = cat_result[cat_name]
        if pct(cat_data["_count"], total) < MIN_PERCENTAGE:
            continue

        subcats = {k: v for k, v in cat_data.items() if k != "_count"}
        for subcat in sorted(subcats, key=lambda s: subcats[s]["_count"], reverse=True):
            sd = subcats[subcat]
            subcat_pct = pct(sd["_count"], total)
            if subcat_pct < MIN_PERCENTAGE:
                continue

            b = band(sd["_count"], total)
            # Skills sorted desc by count, filtered by MIN_PERCENTAGE
            skill_names = [t for t, c in sd["skills"] if pct(c, total) >= MIN_PERCENTAGE]
            if not skill_names:
                continue

            skills_str = ", ".join(skill_names)
            lines.append(f"{indent}{cat_name} > {subcat}: {b} — {skills_str}")

    # Knowledge
    sorted_know = sorted(knowledge_result.keys(), key=lambda s: knowledge_result[s]["_count"], reverse=True)
    for subcat in sorted_know:
        kd = knowledge_result[subcat]
        if pct(kd["_count"], total) < MIN_PERCENTAGE:
            continue

        b = band(kd["_count"], total)
        skill_names = [t for t, c in kd["skills"] if pct(c, total) >= MIN_PERCENTAGE]
        if not skill_names:
            continue

        skills_str = ", ".join(skill_names)
        lines.append(f"{indent}Knowledge > {subcat}: {b} — {skills_str}")

    return lines


# ---------------------------------------------------------------------------
# Distribution formatter
# ---------------------------------------------------------------------------
def format_distribution_line(label, counts_dict, total):
    """Format: LABEL: id1 45.0%, id2 30.0%, ..."""
    sorted_items = sorted(counts_dict.items(), key=lambda x: x[1], reverse=True)
    parts = []
    for pid, count in sorted_items:
        p = pct(count, total)
        if p >= MIN_PERCENTAGE:
            parts.append(f"{pid} {p:.1f}%")
    return f"  {label}: {', '.join(parts)}" if parts else None


# ---------------------------------------------------------------------------
# Build seniority groups
# ---------------------------------------------------------------------------
def group_by_seniority(postings):
    """Returns dict: seniority -> [postings], plus 'ALL' key."""
    groups = defaultdict(list)
    for p in postings:
        sen = p.get("seniority", "UNKNOWN")
        groups[sen].append(p)
    groups["ALL"] = postings
    return groups


def seniority_order(groups):
    """ALL first, then sorted seniority levels."""
    keys = sorted(k for k in groups if k != "ALL")
    return ["ALL"] + keys


# ---------------------------------------------------------------------------
# Process one primary profile
# ---------------------------------------------------------------------------
def process_profile(primary_profile, profile_def, pm, category_structure):
    print(f"\nProcessing: {primary_profile}")

    all_postings = list(pm.fetch_all(query={
        "validated_categories": {"$exists": True},
        "primary_profile": primary_profile,
    }))
    total = len(all_postings)
    print(f"  Total postings: {total}")

    if not all_postings:
        return None

    sec_profiles = profile_def.get("secondary_profiles", {})
    core_nodes = sec_profiles.get("core", [])
    aux_nodes = sec_profiles.get("auxiliary", [])

    # Build lookup for descriptions
    core_desc = {n["id"]: n.get("description", "") for n in core_nodes}
    aux_desc = {n["id"]: n.get("description", "") for n in aux_nodes}

    sen_groups = group_by_seniority(all_postings)
    sen_keys = seniority_order(sen_groups)

    lines = []
    lines.append(f"# Skill breakdown for {primary_profile}. Lists core/auxiliary profile distributions per seniority, cross-tabulated auxiliary-by-core, and taxonomy skill prevalence bands (VERY HIGH/HIGH/MID/LOW/VERY LOW) with skills sorted by frequency.")
    lines.append("")

    # =====================================================================
    # CORE DISTRIBUTION per seniority
    # =====================================================================
    lines.append("=" * 60)
    lines.append("CORE DISTRIBUTION")
    lines.append("=" * 60)

    for sen in sen_keys:
        sen_postings = sen_groups[sen]
        sen_total = len(sen_postings)
        core_counts = {}
        for node in core_nodes:
            pid = node["id"]
            count = sum(1 for p in sen_postings if (p.get("secondary_profile") or {}).get("id") == pid)
            core_counts[pid] = count

        line = format_distribution_line(sen, core_counts, sen_total)
        if line:
            lines.append(line)

    lines.append("")

    # =====================================================================
    # AUXILIARY DISTRIBUTION per seniority
    # =====================================================================
    lines.append("=" * 60)
    lines.append("AUXILIARY DISTRIBUTION")
    lines.append("=" * 60)

    for sen in sen_keys:
        sen_postings = sen_groups[sen]
        sen_total = len(sen_postings)
        aux_counts = {}
        for node in aux_nodes:
            pid = node["id"]
            count = sum(1 for p in sen_postings if pid in (p.get("auxiliary_profiles") or []))
            aux_counts[pid] = count

        line = format_distribution_line(sen, aux_counts, sen_total)
        if line:
            lines.append(line)

    lines.append("")

    # =====================================================================
    # AUXILIARY BY CORE per seniority
    # =====================================================================
    lines.append("=" * 60)
    lines.append("AUXILIARY BY CORE")
    lines.append("=" * 60)

    for core_node in core_nodes:
        core_id = core_node["id"]
        lines.append(f"\n  {core_id}: {core_desc[core_id]}")

        for sen in sen_keys:
            sen_postings = sen_groups[sen]
            # Filter to this core profile
            core_postings = [p for p in sen_postings if (p.get("secondary_profile") or {}).get("id") == core_id]
            core_total = len(core_postings)
            if core_total == 0:
                continue

            aux_counts = {}
            for aux_node in aux_nodes:
                aux_id = aux_node["id"]
                count = sum(1 for p in core_postings if aux_id in (p.get("auxiliary_profiles") or []))
                aux_counts[aux_id] = count

            line = format_distribution_line(sen, aux_counts, core_total)
            if line:
                lines.append(f"  {line.strip()}")

    lines.append("")

    # =====================================================================
    # CORE PROFILES — skill breakdowns (ALL levels only)
    # =====================================================================
    for core_node in core_nodes:
        core_id = core_node["id"]
        lines.append("=" * 60)
        lines.append(f"CORE: {core_id}")
        lines.append("=" * 60)
        lines.append(f"  {core_desc[core_id]}")
        lines.append("")

        scoped = [p for p in all_postings if (p.get("secondary_profile") or {}).get("id") == core_id]
        scoped_count = len(scoped)
        print(f"  Core {core_id}: {scoped_count} postings")

        if scoped_count == 0:
            lines.append("  (no postings)")
            lines.append("")
            continue

        cat_scope, knowledge_scope = resolve_defining_scope(core_node, category_structure)
        cat_result, knowledge_result = aggregate_skills(scoped, cat_scope, knowledge_scope)
        skill_lines = format_skill_lines(cat_result, knowledge_result, scoped_count)

        if skill_lines:
            lines.extend(skill_lines)
        else:
            lines.append("  (no skills above threshold)")
        lines.append("")

    # =====================================================================
    # AUXILIARY PROFILES — skill breakdowns (ALL levels only)
    # =====================================================================
    for aux_node in aux_nodes:
        aux_id = aux_node["id"]
        lines.append("=" * 60)
        lines.append(f"AUXILIARY: {aux_id}")
        lines.append("=" * 60)
        lines.append(f"  {aux_desc[aux_id]}")
        lines.append("")

        scoped = [p for p in all_postings if aux_id in (p.get("auxiliary_profiles") or [])]
        scoped_count = len(scoped)
        print(f"  Auxiliary {aux_id}: {scoped_count} postings")

        if scoped_count == 0:
            lines.append("  (no postings)")
            lines.append("")
            continue

        cat_scope, knowledge_scope = resolve_defining_scope(aux_node, category_structure)
        cat_result, knowledge_result = aggregate_skills(scoped, cat_scope, knowledge_scope)
        skill_lines = format_skill_lines(cat_result, knowledge_result, scoped_count)

        if skill_lines:
            lines.extend(skill_lines)
        else:
            lines.append("  (no skills above threshold)")
        lines.append("")

    # =====================================================================
    # PRIMARY ADDITIONAL CATEGORIES (ALL levels only)
    # =====================================================================
    if "primary_profile_additional_categories" in profile_def:
        lines.append("=" * 60)
        lines.append("PRIMARY ADDITIONAL CATEGORIES")
        lines.append("=" * 60)
        lines.append("")

        primary_cat_scope, primary_knowledge_scope = resolve_primary_additional_scope(
            profile_def["primary_profile_additional_categories"], category_structure
        )
        cat_result, knowledge_result = aggregate_skills(
            all_postings, primary_cat_scope, primary_knowledge_scope
        )
        skill_lines = format_skill_lines(cat_result, knowledge_result, total)

        if skill_lines:
            lines.extend(skill_lines)
        else:
            lines.append("  (no skills above threshold)")
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    print(f"Loading taxonomy from {TAXONOMY_PATH}...")
    skill_to_cat, category_structure = load_taxonomy(TAXONOMY_PATH)
    print(f"  {len(skill_to_cat)} skill mappings, {len(category_structure)} categories\n")

    os.makedirs(BASE_OUTPUT_DIR, exist_ok=True)
    pm = BaseColl(coll_name="postingmeta", db_name="astrid")

    profiles = get_all_profiles(pm)
    print(f"Found {len(profiles)} distinct primary profiles\n")

    for profile in profiles:
        def_filename = PROFILE_FILE_MAP.get(profile)
        if not def_filename:
            print(f"Skipping {profile} — no profile definition mapped")
            continue

        def_path = os.path.join(PROFILES_DIR, def_filename)
        if not os.path.exists(def_path):
            print(f"WARNING: {def_path} not found, skipping {profile}")
            continue

        profile_def = load_profile_definition(def_path)

        folder_name = profile.replace("/", "_").replace("\\", "_").strip()
        output_dir = os.path.join(BASE_OUTPUT_DIR, folder_name)
        os.makedirs(output_dir, exist_ok=True)

        result_text = process_profile(profile, profile_def, pm, category_structure)

        if result_text:
            out_path = os.path.join(output_dir, "pct_profile_skill_breakdowns.txt")
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(result_text)
            print(f"  -> Written to {out_path}")

    print("\nDone!")


if __name__ == "__main__":
    main()