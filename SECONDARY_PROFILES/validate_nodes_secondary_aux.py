#!/usr/bin/env python3
"""
Validate node IDs between individual secondary profile spec files
and the master secondary_profile_taxonomy.json.

Usage: python validate_all.py <path_to_spec_files_dir>

Expects:
  - <dir>/secondary_profile_taxonomy.json (master file with all profiles)
  - <dir>/<filename>.json (individual spec files with full profile definitions)

The mapping between master keys and spec filenames is hardcoded below.
"""

import json
import sys
import os

# Hardcoded mapping: master JSON key → spec filename
PROFILE_MAP = {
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


def extract_ids_from_spec(data):
    """Extract IDs from individual spec file (has secondary_profiles.core/auxiliary)."""
    sp = data.get("secondary_profiles", {})
    core_ids = [item["id"] for item in sp.get("core", [])]
    aux_ids = [item["id"] for item in sp.get("auxiliary", [])]
    return core_ids, aux_ids


def extract_ids_from_master_entry(data):
    """Extract IDs from a master taxonomy entry (has core/auxiliary directly)."""
    core_ids = [item["id"] for item in data.get("core", [])]
    aux_ids = [item["id"] for item in data.get("auxiliary", [])]
    return core_ids, aux_ids


def compare_ids(spec_ids, master_ids, label):
    """Compare two lists of IDs. Returns list of issues."""
    spec_set = set(spec_ids)
    master_set = set(master_ids)
    issues = []

    missing_from_master = spec_set - master_set
    extra_in_master = master_set - spec_set

    if not missing_from_master and not extra_in_master:
        if spec_ids == master_ids:
            print(f"    {label} ({len(spec_ids)}): ✅ Identical")
        else:
            print(f"    {label} ({len(spec_ids)}): ✅ Same IDs, different order")
    else:
        print(f"    {label}: ❌ MISMATCH")
        if missing_from_master:
            print(f"      In spec but NOT in master: {sorted(missing_from_master)}")
            issues.extend([f"spec_only:{x}" for x in missing_from_master])
        if extra_in_master:
            print(f"      In master but NOT in spec: {sorted(extra_in_master)}")
            issues.extend([f"master_only:{x}" for x in extra_in_master])
        if len(missing_from_master) == len(extra_in_master) and len(missing_from_master) > 0:
            print(f"      ⚠️  Possible rename(s): {sorted(missing_from_master)} → {sorted(extra_in_master)}")

    return issues


def main():
    if len(sys.argv) < 2:
        base_dir = "."
    else:
        base_dir = sys.argv[1]

    master_path = os.path.join(base_dir, "secondary_profile_taxonomy.json")
    if not os.path.exists(master_path):
        print(f"❌ Master file not found: {master_path}")
        sys.exit(1)

    with open(master_path, encoding='utf-8') as f:
        master = json.load(f)

    total_issues = 0
    profiles_checked = 0
    profiles_ok = 0
    profiles_failed = []
    missing_files = []

    print("=" * 70)
    print("SECONDARY PROFILE ID VALIDATION")
    print(f"Master: {master_path}")
    print(f"Spec dir: {base_dir}")
    print("=" * 70)

    for profile_name, filename in PROFILE_MAP.items():
        spec_path = os.path.join(base_dir, filename)

        print(f"\n  [{profiles_checked + 1}/15] {profile_name}")
        print(f"  File: {filename}")

        # Check master has this profile
        if profile_name not in master:
            print(f"    ❌ Profile '{profile_name}' NOT FOUND in master taxonomy!")
            total_issues += 1
            profiles_failed.append(profile_name)
            profiles_checked += 1
            continue

        # Check spec file exists
        if not os.path.exists(spec_path):
            print(f"    ⚠️  Spec file not found: {spec_path} (skipping)")
            missing_files.append(filename)
            profiles_checked += 1
            continue

        # Load spec
        with open(spec_path, encoding='utf-8') as f:
            spec = json.load(f)

        # Extract IDs
        spec_core, spec_aux = extract_ids_from_spec(spec)
        master_core, master_aux = extract_ids_from_master_entry(master[profile_name])

        print(f"    Spec:   {len(spec_core)} core, {len(spec_aux)} auxiliary")
        print(f"    Master: {len(master_core)} core, {len(master_aux)} auxiliary")

        core_issues = compare_ids(spec_core, master_core, "Core")
        aux_issues = compare_ids(spec_aux, master_aux, "Auxiliary")

        all_issues = core_issues + aux_issues
        if all_issues:
            total_issues += len(all_issues)
            profiles_failed.append(profile_name)
        else:
            profiles_ok += 1

        profiles_checked += 1

    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print(f"  Profiles checked: {profiles_checked}/15")
    print(f"  ✅ Passed: {profiles_ok}")
    print(f"  ❌ Failed: {len(profiles_failed)}")
    if profiles_failed:
        for p in profiles_failed:
            print(f"     - {p}")
    if missing_files:
        print(f"  ⚠️  Missing spec files: {len(missing_files)}")
        for f in missing_files:
            print(f"     - {f}")
    print(f"  Total issues: {total_issues}")
    print()

    sys.exit(0 if total_issues == 0 else 1)


if __name__ == "__main__":
    main()