import os
import json
from pathlib import Path

def convert_json_to_utf8(directory='.', backup=True):
    """
    Convert all .json files in the specified directory to UTF-8 encoding.
    
    Args:
        directory: Path to search for JSON files (default: current directory)
        backup: Whether to create .bak backup files (default: True)
    """
    json_files = list(Path(directory).rglob('*.json'))
    
    if not json_files:
        print(f"No .json files found in {directory}")
        return
    
    print(f"Found {len(json_files)} JSON file(s)")
    
    converted = 0
    errors = 0
    
    for file_path in json_files:
        try:
            # Try to detect the current encoding and read the file
            content = None
            original_encoding = None
            
            # Try common encodings
            for encoding in ['utf-8', 'latin-1', 'cp1252', 'iso-8859-1', 'utf-16']:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        content = f.read()
                        original_encoding = encoding
                        # Verify it's valid JSON
                        json.loads(content)
                        break
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
            
            if content is None:
                print(f"❌ Could not decode {file_path}")
                errors += 1
                continue
            
            # Skip if already UTF-8
            if original_encoding == 'utf-8':
                print(f"✓ {file_path} (already UTF-8)")
                continue
            
            # Create backup if requested
            if backup:
                backup_path = str(file_path) + '.bak'
                with open(backup_path, 'w', encoding=original_encoding) as f:
                    f.write(content)
            
            # Write as UTF-8
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            
            print(f"✓ {file_path} ({original_encoding} → UTF-8)")
            converted += 1
            
        except Exception as e:
            print(f"❌ Error processing {file_path}: {str(e)}")
            errors += 1
    
    print(f"\n{'='*50}")
    print(f"Conversion complete!")
    print(f"Converted: {converted} files")
    print(f"Already UTF-8: {len(json_files) - converted - errors} files")
    print(f"Errors: {errors} files")
    if backup and converted > 0:
        print(f"Backup files created with .bak extension")

if __name__ == "__main__":
    # Convert all JSON files in current directory and subdirectories
    convert_json_to_utf8(directory='.', backup=True)
    
    # Or specify a custom directory:
    # convert_json_to_utf8(directory='/path/to/your/files', backup=True)