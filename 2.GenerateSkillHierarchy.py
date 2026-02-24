"""
Consolidated Profile Report Generator
======================================
Generates three files per primary job profile:
  1. pct_profile_skill_breakdowns.json - Percentage-based category/subcategory demand (NO skill arrays)
  2. knowledge_categories.txt - Knowledge domains by seniority with prevalence labels
  3. skill_categories.txt - Technical skills by seniority with prevalence labels

Uses ALL job postings from MongoDB (not just recent ones).

Requirements:
  - filled_taxonomy.json in current directory
  - SECONDARY_PROFILES/ directory with profile definition JSONs
  - MongoDB access via ingomongo
"""

import json
import os
from collections import defaultdict
from ingomongo.base import BaseColl


# ===========================================================================
# CONFIGURATION - Modify these parameters as needed
# ===========================================================================

# Input files and directories
TAXONOMY_PATH = "filled_taxonomy.json"
PROFILES_DIR = "SECONDARY_PROFILES"

# Output configuration
OUTPUT_BASE_DIR = "2.SkillHierarchy"
PROFILE_DIST_FILENAME = "A1.profile_dist.json"
SKILL_DIST_FILENAME = "A2.skill_dist.json"
KNOWLEDGE_FILENAME = "B.knowledge_categories.txt"
SKILLS_FILENAME = "C.skill_categories.txt"

# Thresholds
MIN_PERCENTAGE = 0.1              # Minimum % for inclusion in JSON file
CATEGORY_THRESHOLD = 10.0         # Minimum category prevalence (%) for text files
MAX_SKILLS_PER_SUBCATEGORY = 15   # Max skills shown per subcategory in text files

# MongoDB configuration
DB_NAME = "astrid"
COLLECTION_NAME = "postingmeta"

# Profile to file mapping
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


# ===========================================================================
# UTILITY FUNCTIONS
# ===========================================================================

def fmt_pct(count, total):
    """Format count as percentage of total."""
    if total == 0:
        return "0.0%"
    return f"{(count / total) * 100:.1f}%"


def pct_value(count, total):
    """Calculate percentage value."""
    if total == 0:
        return 0.0
    return (count / total) * 100


def prevalence_label(pct):
    """Return a prevalence indicator string based on subcategory percentage."""
    if pct > 50:
        return "VERY HIGH"
    elif pct >= 25:
        return "HIGH"
    elif pct >= 10:
        return "MID"
    elif pct >= 2:
        return "LOW"
    else:
        return "VERY LOW"


def get_all_profiles(pm):
    """Get all distinct primary profiles from the database."""
    profiles = pm.distinct("primary_profile", {"validated_categories": {"$exists": True}})
    return [p for p in profiles if p]


# ===========================================================================
# TAXONOMY LOADING
# ===========================================================================

def load_taxonomy(filepath):
    """
    Load taxonomy and build mappings.
    
    Returns:
        tuple: (skill_to_cat, category_structure, taxonomy_map)
    """
    with open(filepath, "r", encoding="utf-8") as f:
        taxonomy = json.load(f)

    skill_to_cat = {}
    category_structure = {}
    taxonomy_map = {}
    categories = taxonomy.get("categories", {})

    for category, subcategories in categories.items():
        category_structure[category] = {}
        for subcategory, terms in subcategories.items():
            if subcategory == "_description":
                continue
            if not isinstance(terms, list):
                continue
            category_structure[category][subcategory] = terms
            for term in terms:
                skill_to_cat[term] = (category, subcategory)
                taxonomy_map[term] = (category, subcategory)

    return skill_to_cat, category_structure, taxonomy_map


def load_profile_definition(filepath):
    """Load a profile definition JSON file."""
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


# ===========================================================================
# JSON GENERATION (Percentages Only - No Skill Arrays)
# ===========================================================================

def resolve_primary_additional_scope(primary_additional_categories, category_structure):
    """
    Resolve primary profile additional categories into skill sets.
    
    Args:
        primary_additional_categories: Dict mapping category names to subcategory lists
        category_structure: Full taxonomy structure
        
    Returns:
        tuple: (cat_scope, knowledge_scope)
    """
    cat_scope = {}
    knowledge_scope = {}

    for cat_name, subcat_list in primary_additional_categories.items():
        if cat_name not in category_structure:
            print(f"    WARNING: primary additional category '{cat_name}' not found in taxonomy")
            continue

        if cat_name == "Knowledge":
            for subcat in subcat_list:
                if subcat in category_structure["Knowledge"]:
                    if subcat not in knowledge_scope:
                        knowledge_scope[subcat] = set(category_structure["Knowledge"][subcat])
                else:
                    print(f"    WARNING: primary additional knowledge subcategory '{subcat}' not found")
        else:
            if cat_name not in cat_scope:
                cat_scope[cat_name] = {}
            for subcat in subcat_list:
                if subcat in category_structure[cat_name]:
                    if subcat not in cat_scope[cat_name]:
                        cat_scope[cat_name][subcat] = set(category_structure[cat_name][subcat])
                else:
                    print(f"    WARNING: primary additional subcategory '{subcat}' not found in '{cat_name}'")

    return cat_scope, knowledge_scope


def resolve_defining_scope(profile_node, category_structure):
    """
    Resolve defining categories and knowledge from a secondary profile node.
    
    Args:
        profile_node: Secondary profile definition
        category_structure: Full taxonomy structure
        
    Returns:
        tuple: (cat_scope, knowledge_scope)
    """
    cat_scope = {}
    knowledge_scope = {}

    # Process defining_categories
    for cat_def in profile_node.get("defining_categories", []):
        cat_name = cat_def["category"]
        subcats_filter = cat_def.get("subcategories")

        if cat_name not in category_structure:
            print(f"    WARNING: category '{cat_name}' not found in taxonomy")
            continue
        if cat_name == "Knowledge":
            continue

        if cat_name not in cat_scope:
            cat_scope[cat_name] = {}

        if subcats_filter is None:
            # Include all subcategories
            for subcat, terms in category_structure[cat_name].items():
                if subcat not in cat_scope[cat_name]:
                    cat_scope[cat_name][subcat] = set(terms)
        else:
            # Include only specified subcategories
            for subcat in subcats_filter:
                if subcat in category_structure[cat_name]:
                    if subcat not in cat_scope[cat_name]:
                        cat_scope[cat_name][subcat] = set(category_structure[cat_name][subcat])
                else:
                    print(f"    WARNING: subcategory '{subcat}' not found in '{cat_name}'")

    # Process defining_knowledge
    for knowledge_subcat in profile_node.get("defining_knowledge", []):
        knowledge_terms = category_structure.get("Knowledge", {}).get(knowledge_subcat)
        if knowledge_terms:
            if knowledge_subcat not in knowledge_scope:
                knowledge_scope[knowledge_subcat] = set(knowledge_terms)
        else:
            print(f"    WARNING: knowledge subcategory '{knowledge_subcat}' not found")

    # Process additional_categories
    for cat_name, subcat_list in profile_node.get("additional_categories", {}).items():
        if cat_name not in category_structure:
            print(f"    WARNING: additional category '{cat_name}' not found in taxonomy")
            continue

        if cat_name == "Knowledge":
            for subcat in subcat_list:
                if subcat in category_structure["Knowledge"]:
                    if subcat not in knowledge_scope:
                        knowledge_scope[subcat] = set(category_structure["Knowledge"][subcat])
                else:
                    print(f"    WARNING: additional knowledge subcategory '{subcat}' not found")
        else:
            if cat_name not in cat_scope:
                cat_scope[cat_name] = {}
            for subcat in subcat_list:
                if subcat in category_structure[cat_name]:
                    if subcat not in cat_scope[cat_name]:
                        cat_scope[cat_name][subcat] = set(category_structure[cat_name][subcat])
                else:
                    print(f"    WARNING: additional subcategory '{subcat}' not found in '{cat_name}'")

    return cat_scope, knowledge_scope


def aggregate_categories_only(postings, cat_scope, knowledge_scope):
    """
    Aggregate category and subcategory counts only (NO individual skills).
    
    Args:
        postings: List of job posting documents
        cat_scope: Category/subcategory/skills scope
        knowledge_scope: Knowledge subcategory/skills scope
        
    Returns:
        tuple: (cat_result, knowledge_result) with counts
    """
    # Initialize tracking structures
    cat_posting_sets = {}
    subcat_posting_sets = {}

    for cat_name, subcats in cat_scope.items():
        cat_posting_sets[cat_name] = set()
        for subcat in subcats:
            subcat_posting_sets[(cat_name, subcat)] = set()

    # Count occurrences
    for idx, posting in enumerate(postings):
        terms_in_posting = set(posting.get("validated_taxonomy_terms", []))
        for cat_name, subcats in cat_scope.items():
            for subcat, scope_terms in subcats.items():
                if terms_in_posting & scope_terms:  # Any skill from this subcategory
                    subcat_posting_sets[(cat_name, subcat)].add(idx)
                    cat_posting_sets[cat_name].add(idx)

    # Build category results (percentages only)
    cat_result = {}
    for cat_name in cat_scope:
        cat_count = len(cat_posting_sets[cat_name])
        cat_result[cat_name] = {"_count": cat_count}
        for subcat in cat_scope[cat_name]:
            subcat_count = len(subcat_posting_sets[(cat_name, subcat)])
            cat_result[cat_name][subcat] = {"_count": subcat_count}

    # Process knowledge scope
    know_subcat_sets = {}
    for subcat in knowledge_scope:
        know_subcat_sets[subcat] = set()

    for idx, posting in enumerate(postings):
        terms_in_posting = set(posting.get("validated_taxonomy_terms", []))
        for subcat, scope_terms in knowledge_scope.items():
            if terms_in_posting & scope_terms:
                know_subcat_sets[subcat].add(idx)

    # Build knowledge results (percentages only)
    knowledge_result = {}
    for subcat in knowledge_scope:
        subcat_count = len(know_subcat_sets[subcat])
        knowledge_result[subcat] = {"_count": subcat_count}

    return cat_result, knowledge_result


def format_result_percentages_only(cat_result, knowledge_result, total_postings):
    """
    Format aggregated results as percentages only (NO skill arrays).
    
    Args:
        cat_result: Category aggregation results
        knowledge_result: Knowledge aggregation results
        total_postings: Total number of postings
        
    Returns:
        tuple: (formatted_cats, formatted_knowledge)
    """
    if total_postings == 0:
        return {}, {}

    formatted_cats = {}
    for cat_name in sorted(cat_result, key=lambda c: cat_result[c]["_count"], reverse=True):
        cat_data = cat_result[cat_name]
        if pct_value(cat_data["_count"], total_postings) < MIN_PERCENTAGE:
            continue

        formatted_cat = {"_count": fmt_pct(cat_data["_count"], total_postings)}
        subcats = {k: v for k, v in cat_data.items() if k != "_count"}
        for subcat in sorted(subcats, key=lambda s: subcats[s]["_count"], reverse=True):
            subcat_data = subcats[subcat]
            if pct_value(subcat_data["_count"], total_postings) < MIN_PERCENTAGE:
                continue
            formatted_cat[subcat] = fmt_pct(subcat_data["_count"], total_postings)

        if len(formatted_cat) > 1:  # Has subcategories
            formatted_cats[cat_name] = formatted_cat

    formatted_knowledge = {}
    for subcat in sorted(knowledge_result, key=lambda s: knowledge_result[s]["_count"], reverse=True):
        kdata = knowledge_result[subcat]
        if pct_value(kdata["_count"], total_postings) < MIN_PERCENTAGE:
            continue
        formatted_knowledge[subcat] = fmt_pct(kdata["_count"], total_postings)

    return formatted_cats, formatted_knowledge


def generate_json_file(primary_profile, profile_def, all_postings, category_structure, output_dir):
    """
    Generate pct_profile_skill_breakdowns.json with percentages only (NO skill arrays).
    
    Args:
        primary_profile: Name of the primary profile
        profile_def: Profile definition dict
        all_postings: All postings for this primary profile
        category_structure: Taxonomy structure
        output_dir: Directory to write output file
    """
    total_primary_postings = len(all_postings)
    if not all_postings:
        print(f"  No postings found for {primary_profile}")
        return

    sec_profiles = profile_def.get("secondary_profiles", {})
    result = {"primary_profile": primary_profile}

    # Get all unique seniority levels
    seniority_levels = sorted(set(p.get("seniority", "UNKNOWN") for p in all_postings))
    
    # Calculate core distribution by seniority
    core_dist_by_seniority = {}
    
    # Aggregate
    core_counts = {}
    for node in sec_profiles.get("core", []):
        pid = node["id"]
        count = sum(1 for p in all_postings if (p.get("secondary_profile") or {}).get("id") == pid)
        core_counts[pid] = count
    
    core_dist_by_seniority["aggregate"] = {
        pid: fmt_pct(count, total_primary_postings)
        for pid, count in sorted(core_counts.items(), key=lambda x: x[1], reverse=True)
        if pct_value(count, total_primary_postings) >= MIN_PERCENTAGE
    }
    
    # By seniority level
    for seniority in seniority_levels:
        seniority_postings = [p for p in all_postings if p.get("seniority") == seniority]
        seniority_total = len(seniority_postings)
        if seniority_total == 0:
            continue
            
        core_counts_sen = {}
        for node in sec_profiles.get("core", []):
            pid = node["id"]
            count = sum(1 for p in seniority_postings if (p.get("secondary_profile") or {}).get("id") == pid)
            core_counts_sen[pid] = count
        
        formatted = {
            pid: fmt_pct(count, seniority_total)
            for pid, count in sorted(core_counts_sen.items(), key=lambda x: x[1], reverse=True)
            if pct_value(count, seniority_total) >= MIN_PERCENTAGE
        }
        if formatted:
            core_dist_by_seniority[seniority] = formatted
    
    result["core_distribution"] = core_dist_by_seniority

    # Calculate auxiliary distribution by seniority
    auxiliary_dist_by_seniority = {}
    
    # Aggregate
    auxiliary_counts = {}
    for node in sec_profiles.get("auxiliary", []):
        pid = node["id"]
        count = sum(1 for p in all_postings if pid in (p.get("auxiliary_profiles") or []))
        auxiliary_counts[pid] = count
    
    auxiliary_dist_by_seniority["aggregate"] = {
        pid: fmt_pct(count, total_primary_postings)
        for pid, count in sorted(auxiliary_counts.items(), key=lambda x: x[1], reverse=True)
        if pct_value(count, total_primary_postings) >= MIN_PERCENTAGE
    }
    
    # By seniority level
    for seniority in seniority_levels:
        seniority_postings = [p for p in all_postings if p.get("seniority") == seniority]
        seniority_total = len(seniority_postings)
        if seniority_total == 0:
            continue
            
        auxiliary_counts_sen = {}
        for node in sec_profiles.get("auxiliary", []):
            pid = node["id"]
            count = sum(1 for p in seniority_postings if pid in (p.get("auxiliary_profiles") or []))
            auxiliary_counts_sen[pid] = count
        
        formatted = {
            pid: fmt_pct(count, seniority_total)
            for pid, count in sorted(auxiliary_counts_sen.items(), key=lambda x: x[1], reverse=True)
            if pct_value(count, seniority_total) >= MIN_PERCENTAGE
        }
        if formatted:
            auxiliary_dist_by_seniority[seniority] = formatted
    
    result["auxiliary_distribution"] = auxiliary_dist_by_seniority

    # Process primary additional categories
    if "primary_profile_additional_categories" in profile_def:
        print(f"  Primary Additional Categories")
        primary_cat_scope, primary_knowledge_scope = resolve_primary_additional_scope(
            profile_def["primary_profile_additional_categories"], category_structure
        )
        primary_cat_result, primary_knowledge_result = aggregate_categories_only(
            all_postings, primary_cat_scope, primary_knowledge_scope
        )
        primary_formatted_cats, primary_formatted_knowledge = format_result_percentages_only(
            primary_cat_result, primary_knowledge_result, total_primary_postings
        )
        primary_additional = {}
        if primary_formatted_cats:
            primary_additional["categories"] = primary_formatted_cats
        if primary_formatted_knowledge:
            primary_additional["knowledge"] = primary_formatted_knowledge
        if primary_additional:
            result["primary_additional_categories"] = primary_additional

    # Process core profiles
    result["core"] = []
    for node in sec_profiles.get("core", []):
        pid = node["id"]
        print(f"  Core: {pid}")
        scoped = [p for p in all_postings if (p.get("secondary_profile") or {}).get("id") == pid]
        scoped_count = len(scoped)
        print(f"    Matched {scoped_count} postings")
        if scoped_count == 0:
            continue

        cat_scope, knowledge_scope = resolve_defining_scope(node, category_structure)
        cat_result, knowledge_result = aggregate_categories_only(scoped, cat_scope, knowledge_scope)
        formatted_cats, formatted_knowledge = format_result_percentages_only(
            cat_result, knowledge_result, scoped_count
        )

        entry = {"id": pid, "defining_categories": formatted_cats}
        if formatted_knowledge:
            entry["defining_knowledge"] = formatted_knowledge
        result["core"].append(entry)

    # Process auxiliary profiles
    result["auxiliary"] = []
    for node in sec_profiles.get("auxiliary", []):
        pid = node["id"]
        print(f"  Auxiliary: {pid}")
        scoped = [p for p in all_postings if pid in (p.get("auxiliary_profiles") or [])]
        scoped_count = len(scoped)
        print(f"    Matched {scoped_count} postings")
        if scoped_count == 0:
            continue

        cat_scope, knowledge_scope = resolve_defining_scope(node, category_structure)
        cat_result, knowledge_result = aggregate_categories_only(scoped, cat_scope, knowledge_scope)
        formatted_cats, formatted_knowledge = format_result_percentages_only(
            cat_result, knowledge_result, scoped_count
        )

        entry = {"id": pid, "defining_categories": formatted_cats}
        if formatted_knowledge:
            entry["defining_knowledge"] = formatted_knowledge
        result["auxiliary"].append(entry)

    # Write output file
    """
    filepath = os.path.join(output_dir, JSON_FILENAME)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("// Percentage-based skill demand breakdowns per core and auxiliary secondary profile. "
                "Each category and subcategory shows what % of postings mention it. "
                "Items below 0.1% excluded.\n")
        json.dump(result, f, indent=2)
    
    print(f"  -> {JSON_FILENAME}")
    """

# Write A1: profile distribution
    filepath_a1 = os.path.join(output_dir, PROFILE_DIST_FILENAME)
    with open(filepath_a1, "w", encoding="utf-8") as f:
        f.write("// Core and auxiliary secondary profile distribution by seniority. "
                "Shows what % of postings map to each secondary profile ID. "
                "Items below 0.1% excluded.\n")
        json.dump({
            "primary_profile": result["primary_profile"],
            "core_distribution": result["core_distribution"],
            "auxiliary_distribution": result["auxiliary_distribution"],
        }, f, indent=2)
    print(f"  -> {PROFILE_DIST_FILENAME}")

    # Write A2: skill demand distribution
    a2_result = {
        "primary_profile": result["primary_profile"],
        "secondary_profile_distributions": {
            pid: pct
            for pid, pct in result["core_distribution"].get("aggregate", {}).items()
        },
        "auxiliary_skillset_distributions": {
            pid: pct
            for pid, pct in result["auxiliary_distribution"].get("aggregate", {}).items()
        }
    }
    if "primary_additional_categories" in result:
        a2_result["primary_additional_categories"] = result["primary_additional_categories"]
    a2_result["core"] = result["core"]
    a2_result["auxiliary"] = result["auxiliary"]


    filepath_a2 = os.path.join(output_dir, SKILL_DIST_FILENAME)
    with open(filepath_a2, "w", encoding="utf-8") as f:
        f.write("// Percentage-based skill demand breakdowns per core and auxiliary secondary profile. "
                "Each category and subcategory shows what % of postings mention it. "
                "Items below 0.1% excluded.\n")
        json.dump(a2_result, f, indent=2)
    print(f"  -> {SKILL_DIST_FILENAME}")



# ===========================================================================
# TEXT FILES GENERATION (Knowledge and Skills with Seniority)
# ===========================================================================

def build_hierarchy_from_taxonomy(postings, taxonomy_map):
    """
    Build the full hierarchy using an external taxonomy_map that maps
    skill -> (category, subcategory).

    taxonomy_map: {skill_name: (category, subcategory)}
    """
    category_counts = defaultdict(lambda: defaultdict(int))
    subcat_counts = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    skill_counts = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(int))))
    seniority_totals = defaultdict(int)

    for posting in postings:
        seniority = posting.get("seniority", "UNKNOWN")
        validated_cats = posting.get("validated_categories", {})
        taxonomy_terms = posting.get("validated_taxonomy_terms", [])
        seniority_totals[seniority] += 1

        # Count categories (once per posting)
        for category, subcategories in validated_cats.items():
            category_counts[seniority][category] += 1
            for subcategory in subcategories:
                subcat_counts[seniority][category][subcategory if subcategory else "general_skills"] += 1

        # Count skills mapped to their category/subcategory
        for skill in taxonomy_terms:
            if skill in taxonomy_map:
                cat, subcat = taxonomy_map[skill]
                subcat = subcat if subcat else "general_skills"
                skill_counts[seniority][cat][subcat][skill] += 1

    return category_counts, subcat_counts, skill_counts, seniority_totals


def generate_text_output(category_counts, subcat_counts, skill_counts, seniority_totals):
    """
    Build flat text output split into knowledge and skill (other) categories.

    Knowledge lines:   Subcategory: [PREVALENCE] skill1, skill2
    Other lines:       Category > Subcategory: [PREVALENCE] skill1, skill2

    Only categories with >CATEGORY_THRESHOLD% prevalence.
    ALL subcategories for selected categories are included.
    Skills capped at MAX_SKILLS_PER_SUBCATEGORY per subcategory.
    Prevalence indicator is based on subcategory prevalence.
    """
    knowledge_lines = []
    other_lines = []

    for seniority in sorted(seniority_totals.keys()):
        total = seniority_totals[seniority]
        if total == 0:
            continue

        # Filter and sort categories by prevalence
        cats_with_pct = []
        for cat, count in category_counts[seniority].items():
            pct = count * 100.0 / total
            if pct > CATEGORY_THRESHOLD:
                cats_with_pct.append((cat, pct))

        cats_sorted = sorted(cats_with_pct, key=lambda x: x[1], reverse=True)

        knowledge_seniority_lines = []
        other_seniority_lines = []

        for cat, _ in cats_sorted:
            # Sort subcategories by prevalence — include ALL of them
            subcats = subcat_counts[seniority].get(cat, {})
            subcats_sorted = sorted(subcats.items(), key=lambda x: x[1], reverse=True)

            for subcat, subcat_count in subcats_sorted:
                subcat_pct = subcat_count * 100.0 / total
                label = prevalence_label(subcat_pct)

                # Sort skills by prevalence, cap at max
                skills = skill_counts[seniority].get(cat, {}).get(subcat, {})
                skills_sorted = sorted(skills.keys(), key=lambda s: skills[s], reverse=True)
                skills_capped = skills_sorted[:MAX_SKILLS_PER_SUBCATEGORY]

                if not skills_capped:
                    continue

                if cat.lower() == "knowledge":
                    line = f"{subcat}: [{label}] {', '.join(skills_capped)}"
                    knowledge_seniority_lines.append(line)
                else:
                    line = f"{cat} > {subcat}: [{label}] {', '.join(skills_capped)}"
                    other_seniority_lines.append(line)

        if knowledge_seniority_lines:
            knowledge_lines.append(f"## {seniority}\n")
            knowledge_lines.extend(knowledge_seniority_lines)
            knowledge_lines.append("")

        if other_seniority_lines:
            other_lines.append(f"## {seniority}\n")
            other_lines.extend(other_seniority_lines)
            other_lines.append("")

    KNOWLEDGE_HEADER = "# This file lists knowledge-domain subcategories and their constituent skills per seniority level for a job profile. Each line shows a subcategory with a prevalence indicator (VERY HIGH/HIGH/MID/LOW/VERY LOW) reflecting how frequently that subcategory appears across postings at that seniority, followed by the most common skills.\n"
    SKILL_HEADER = "# This file lists skill categories, subcategories, and their constituent skills per seniority level for a job profile. Each line shows a category>subcategory pair with a prevalence indicator (VERY HIGH/HIGH/MID/LOW/VERY LOW) reflecting how frequently that subcategory appears across postings at that seniority, followed by the most common skills.\n"

    knowledge_out = KNOWLEDGE_HEADER + "\n" + "\n".join(knowledge_lines).strip() if knowledge_lines else ""
    other_out = SKILL_HEADER + "\n" + "\n".join(other_lines).strip() if other_lines else ""

    return knowledge_out, other_out


def generate_text_files(postings, taxonomy_map, output_dir):
    """
    Generate knowledge_categories.txt and skill_categories.txt files.
    
    Args:
        postings: All postings for this profile
        taxonomy_map: Skill -> (category, subcategory) mapping
        output_dir: Directory to write output files
    """
    category_counts, subcat_counts, skill_counts, seniority_totals = \
        build_hierarchy_from_taxonomy(postings, taxonomy_map)

    knowledge_text, other_text = generate_text_output(
        category_counts, subcat_counts, skill_counts, seniority_totals
    )

    # Write knowledge file
    knowledge_path = os.path.join(output_dir, KNOWLEDGE_FILENAME)
    with open(knowledge_path, "w", encoding="utf-8") as f:
        f.write(knowledge_text)
    print(f"  -> {KNOWLEDGE_FILENAME}")

    # Write skills file
    skills_path = os.path.join(output_dir, SKILLS_FILENAME)
    with open(skills_path, "w", encoding="utf-8") as f:
        f.write(other_text)
    print(f"  -> {SKILLS_FILENAME}")


# ===========================================================================
# MAIN EXECUTION
# ===========================================================================

def main():
    """Main execution function."""
    print(f"Loading taxonomy from {TAXONOMY_PATH}...")
    skill_to_cat, category_structure, taxonomy_map = load_taxonomy(TAXONOMY_PATH)
    print(f"  {len(skill_to_cat)} skill mappings, {len(category_structure)} categories\n")

    os.makedirs(OUTPUT_BASE_DIR, exist_ok=True)
    
    # Connect to MongoDB
    pm = BaseColl(coll_name=COLLECTION_NAME, db_name=DB_NAME)

    # Get all profiles
    profiles = get_all_profiles(pm)
    print(f"Found {len(profiles)} distinct primary profiles\n")

    for profile in profiles:
        print(f"{'='*70}")
        print(f"Processing: {profile}")
        print(f"{'='*70}")

        # Load profile definition
        def_filename = PROFILE_FILE_MAP.get(profile)
        if not def_filename:
            print(f"  No profile definition mapped, skipping")
            print()
            continue

        def_path = os.path.join(PROFILES_DIR, def_filename)
        if not os.path.exists(def_path):
            print(f"  WARNING: {def_path} not found, skipping")
            print()
            continue

        profile_def = load_profile_definition(def_path)

        # Fetch ALL postings for this profile (no date filters)
        all_postings = list(pm.fetch_all(query={
            "validated_categories": {"$exists": True},
            "primary_profile": profile,
        }))
        print(f"  Total postings: {len(all_postings)}")

        if not all_postings:
            print(f"  No postings found, skipping")
            print()
            continue

        # Create output directory for this profile
        folder_name = profile.replace("/", "_").replace("\\", "_").strip()
        output_dir = os.path.join(OUTPUT_BASE_DIR, folder_name)
        os.makedirs(output_dir, exist_ok=True)

        # Generate JSON file (percentages only, no skill arrays)
        print("\n  Generating JSON file...")
        generate_json_file(profile, profile_def, all_postings, category_structure, output_dir)

        # Generate text files (knowledge and skills by seniority)
        print("\n  Generating text files...")
        generate_text_files(all_postings, taxonomy_map, output_dir)

        print()

    print("="*70)
    print("Done! All profile reports generated.")
    print(f"Output directory: {OUTPUT_BASE_DIR}/")
    print("="*70)


if __name__ == "__main__":
    main()