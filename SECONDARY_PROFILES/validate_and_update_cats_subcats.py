import json
import os
from pathlib import Path
from collections import defaultdict

def validate_secondary_profiles(detailed_file_path, taxonomy_file_path):
    """
    Validate that all categories and subcategories in the detailed secondary profile file
    exist in the taxonomy file.
    """
    # Load both files - SPECIFY ENCODING!
    with open(detailed_file_path, 'r', encoding='utf-8') as f:
        detailed = json.load(f)
    
    with open(taxonomy_file_path, 'r', encoding='utf-8') as f:
        taxonomy = json.load(f)
    
    # Extract all valid categories and subcategories from taxonomy
    valid_categories = {}
    knowledge_subcategories = set()
    knowledge_term_to_subcategory = {}  # Maps term -> subcategory name
    
    for category_name, category_data in taxonomy['categories'].items():
        # For filled_taxonomy.json, subcategories are the keys
        # Include _general but exclude _description
        subcats = set()
        for key in category_data.keys():
            if key != '_description':  # Only skip _description, not _general
                subcats.add(key)
                
                # For Knowledge category, also map terms to subcategories
                if category_name == "Knowledge" and isinstance(category_data[key], list):
                    knowledge_subcategories.add(key)
                    for term in category_data[key]:
                        knowledge_term_to_subcategory[term] = key
        
        valid_categories[category_name] = subcats
    
    # Collect all validation errors
    errors = []
    warnings = []
    updates_made = False
    resolutions = []  # Track what was resolved
    
    primary_profile = detailed['primary_profile']
    
    # Validate primary_profile_additional_categories (new)
    if 'primary_profile_additional_categories' in detailed:
        categories_updated, categories_resolutions = validate_additional_categories(
            detailed['primary_profile_additional_categories'],
            valid_categories,
            knowledge_subcategories,
            knowledge_term_to_subcategory,
            errors,
            warnings,
            context="primary_profile_additional_categories"
        )
        updates_made = updates_made or categories_updated
        resolutions.extend(categories_resolutions)
    
    # Validate core profiles
    for profile in detailed['secondary_profiles']['core']:
        profile_updated, profile_resolutions = validate_profile_categories(
            profile, valid_categories, knowledge_subcategories, 
            knowledge_term_to_subcategory, errors, warnings
        )
        updates_made = updates_made or profile_updated
        resolutions.extend(profile_resolutions)
    
    # Validate auxiliary profiles
    for profile in detailed['secondary_profiles']['auxiliary']:
        profile_updated, profile_resolutions = validate_profile_categories(
            profile, valid_categories, knowledge_subcategories,
            knowledge_term_to_subcategory, errors, warnings
        )
        updates_made = updates_made or profile_updated
        resolutions.extend(profile_resolutions)
    
    # Save if valid and updated
    if len(errors) == 0 and updates_made:
        with open(detailed_file_path, 'w', encoding='utf-8') as f:
            json.dump(detailed, f, indent=2, ensure_ascii=False)
    
    return {
        'is_valid': len(errors) == 0,
        'was_updated': updates_made,
        'error_count': len(errors),
        'warning_count': len(warnings),
        'resolution_count': len(resolutions),
        'errors': errors,
        'warnings': warnings,
        'resolutions': resolutions
    }

def validate_additional_categories(additional_categories, valid_categories, 
                                   knowledge_subcategories, knowledge_term_to_subcategory,
                                   errors, warnings, context="additional_categories"):
    """
    Validate additional_categories or primary_profile_additional_categories.
    For Knowledge: auto-resolve and deduplicate.
    For others: just validate subcategory names.
    Returns (updated, resolutions) tuple.
    """
    updated = False
    resolutions = []
    
    for category_name, subcategory_list in additional_categories.items():
        # Check if category exists
        if category_name not in valid_categories:
            errors.append(f"[{context}] Invalid category: '{category_name}'")
            continue
        
        if not isinstance(subcategory_list, list):
            errors.append(f"[{context}] Category '{category_name}' must have a list of subcategories")
            continue
        
        # Special handling for Knowledge category
        if category_name == "Knowledge":
            updated_knowledge, knowledge_resolutions, knowledge_errors = resolve_knowledge_items(
                subcategory_list,
                knowledge_subcategories,
                knowledge_term_to_subcategory,
                context
            )
            
            # Add any errors from resolution
            errors.extend(knowledge_errors)
            
            # Only update if there were no errors
            if len(knowledge_errors) == 0 and updated_knowledge != subcategory_list:
                additional_categories[category_name] = updated_knowledge
                updated = True
                resolutions.extend(knowledge_resolutions)
        
        # For non-Knowledge categories: just validate
        else:
            for subcat in subcategory_list:
                if subcat not in valid_categories[category_name]:
                    errors.append(
                        f"[{context}] Invalid subcategory: '{subcat}' "
                        f"in category '{category_name}'"
                    )
    
    return updated, resolutions

def resolve_knowledge_items(knowledge_items, knowledge_subcategories, 
                            knowledge_term_to_subcategory, context):
    """
    Resolve knowledge items: auto-resolve terms to subcategories and deduplicate.
    Returns (updated_list, resolutions, errors).
    STRICT MODE: Invalid items cause errors and prevent file save.
    """
    updated_knowledge = []
    seen = set()
    resolutions = []
    errors = []  # Track errors here
    
    for knowledge_item in knowledge_items:
        resolved_subcategory = None
        
        # Step 1: Check if it's a subcategory name
        if knowledge_item in knowledge_subcategories:
            resolved_subcategory = knowledge_item
        # Step 2: Check if it's a term in the arrays
        elif knowledge_item in knowledge_term_to_subcategory:
            resolved_subcategory = knowledge_term_to_subcategory[knowledge_item]
            resolutions.append(f"[{context}] '{knowledge_item}' → '{resolved_subcategory}'")
        # Step 3: INVALID - ERROR and ABORT
        else:
            errors.append(
                f"[{context}] FATAL: Invalid knowledge item '{knowledge_item}' - "
                f"not a valid subcategory and no matching term found in taxonomy"
            )
            # DON'T add to the list - just error out
            continue
        
        # Add to list only if not already seen (deduplication)
        if resolved_subcategory not in seen:
            updated_knowledge.append(resolved_subcategory)
            seen.add(resolved_subcategory)
        else:
            resolutions.append(f"[{context}] Removed duplicate: '{resolved_subcategory}'")
    
    return updated_knowledge, resolutions, errors

def validate_profile_categories(profile, valid_categories, knowledge_subcategories, 
                                knowledge_term_to_subcategory, errors, warnings):
    """
    Validate categories, subcategories, and knowledge for a single profile.
    Returns (updated, resolutions) tuple.
    """
    updated = False
    resolutions = []
    profile_id = profile.get('id', 'unknown')
    
    # Validate exclusions (new)
    if 'exclusions' in profile:
        for category in profile['exclusions']:
            if category not in valid_categories:
                errors.append(f"[{profile_id}] Invalid exclusion category: '{category}'")
    
    # Validate defining_categories
    if 'defining_categories' in profile:
        for cat_def in profile['defining_categories']:
            category = cat_def['category']
            subcategories = cat_def.get('subcategories')
            
            # Check if category exists
            if category not in valid_categories:
                errors.append(f"[{profile_id}] Invalid category: '{category}'")
                continue
            
            # Check subcategories
            if isinstance(subcategories, list):
                for subcat in subcategories:
                    if subcat not in valid_categories[category]:
                        errors.append(
                            f"[{profile_id}] Invalid subcategory: '{subcat}' "
                            f"in category '{category}'"
                        )
    
    # Validate defining_knowledge
    if 'defining_knowledge' in profile:
        knowledge_items = profile['defining_knowledge']
        
        if not isinstance(knowledge_items, list):
            errors.append(f"[{profile_id}] 'defining_knowledge' must be a list")
        else:
            updated_knowledge, knowledge_resolutions, knowledge_errors = resolve_knowledge_items(
                knowledge_items,
                knowledge_subcategories,
                knowledge_term_to_subcategory,
                profile_id
            )
            
            # Add any errors from resolution
            errors.extend(knowledge_errors)
            
            # Only update if there were no errors
            if len(knowledge_errors) == 0 and updated_knowledge != knowledge_items:
                profile['defining_knowledge'] = updated_knowledge
                updated = True
                resolutions.extend(knowledge_resolutions)
    
    # Validate additional_categories (new)
    if 'additional_categories' in profile:
        categories_updated, categories_resolutions = validate_additional_categories(
            profile['additional_categories'],
            valid_categories,
            knowledge_subcategories,
            knowledge_term_to_subcategory,
            errors,
            warnings,
            context=profile_id
        )
        updated = updated or categories_updated
        resolutions.extend(categories_resolutions)
    
    return updated, resolutions

def validate_all_files():
    """
    Validate all 15 secondary profile files.
    """
    taxonomy_file = "filled_taxonomy.json"
    
    # All 15 primary profile files
    profile_files = [
        "ai_llm_applications.json",
        "backend_development.json",
        "data_analytics_bi.json",
        "data_engineering.json",
        "data_science_ml.json",
        "devops_platform_engineering.json",
        "domain_specific_development.json",
        "enterprise_platforms.json",
        "frontend_development.json",
        "fullstack_development.json",
        "generalist_software_engineer.json",
        "mobile_development.json",
        "qa_testing.json",
        "security_engineering.json",
        "systems_embedded_engineering.json"
    ]
    
    # Summary tracking
    results = {}
    total_errors = 0
    total_warnings = 0
    total_resolutions = 0
    valid_count = 0
    updated_count = 0
    failed_files = []
    
    print("=" * 80)
    print("VALIDATING ALL SECONDARY PROFILE FILES")
    print("=" * 80)
    print(f"Processing {len(profile_files)} files...\n")
    
    for profile_file in profile_files:
        try:
            result = validate_secondary_profiles(profile_file, taxonomy_file)
            results[profile_file] = result
            
            # Update counters
            total_errors += result['error_count']
            total_warnings += result['warning_count']
            total_resolutions += result['resolution_count']
            
            if result['is_valid']:
                valid_count += 1
                if result['was_updated']:
                    updated_count += 1
            else:
                failed_files.append(profile_file)
            
            # Print status per file
            status = "✅" if result['is_valid'] else "❌"
            update_info = f" [🔄 UPDATED]" if result['was_updated'] else ""
            print(f"{status} {profile_file}{update_info}")
            
            if result['error_count'] > 0:
                print(f"   └─ {result['error_count']} error(s)")
                # Show first few errors for quick diagnosis
                for error in result['errors'][:3]:
                    print(f"      • {error}")
                if len(result['errors']) > 3:
                    print(f"      • ... and {len(result['errors']) - 3} more")
            if result['resolution_count'] > 0:
                print(f"   └─ {result['resolution_count']} resolution(s)")
                
        except FileNotFoundError as e:
            print(f"❌ {profile_file} - FILE NOT FOUND")
            failed_files.append(profile_file)
            results[profile_file] = {'is_valid': False, 'error': 'File not found'}
        except json.JSONDecodeError as e:
            print(f"❌ {profile_file} - INVALID JSON")
            failed_files.append(profile_file)
            results[profile_file] = {'is_valid': False, 'error': 'Invalid JSON'}
        except Exception as e:
            print(f"❌ {profile_file} - ERROR: {str(e)}")
            failed_files.append(profile_file)
            results[profile_file] = {'is_valid': False, 'error': str(e)}
    
    # Print consolidated summary
    print("\n" + "=" * 80)
    print("CONSOLIDATED SUMMARY")
    print("=" * 80)
    print(f"""
📊 Files Processed:     {len(profile_files)}
✅ Valid Files:         {valid_count}
❌ Failed Files:        {len(failed_files)}
🔄 Files Updated:       {updated_count}

📝 Total Errors:        {total_errors}
⚠️  Total Warnings:      {total_warnings}
🔧 Total Resolutions:   {total_resolutions}
""")
    
    if failed_files:
        print("❌ FAILED FILES:")
        for failed_file in failed_files:
            result = results[failed_file]
            if 'error' in result:
                print(f"   • {failed_file} - {result['error']}")
            else:
                print(f"   • {failed_file} - {result['error_count']} error(s)")
    
    if updated_count > 0:
        print(f"\n🔄 UPDATED FILES:")
        for file, result in results.items():
            if result.get('was_updated'):
                print(f"   • {file} - {result['resolution_count']} resolution(s)")
    
    if total_errors > 0:
        print("\n" + "⚠️ " * 27)
        print("VALIDATION FAILED - See detailed errors above")
        print("⚠️ " * 27)
    else:
        print("\n" + "🎉 " * 27)
        print("ALL FILES VALIDATED SUCCESSFULLY!")
        print("🎉 " * 27)
    
    return len(failed_files) == 0

if __name__ == "__main__":
    try:
        success = validate_all_files()
        exit(0 if success else 1)
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        exit(1)