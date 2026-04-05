import json
from jsonschema import Draft202012Validator, ValidationError
from typing import Dict, Any, Tuple


def load_schema(schema_path: str) -> dict:
    """Load JSON schema from file"""
    with open(schema_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_validator(schema: dict):
    """Create a JSON schema validator"""
    return Draft202012Validator(schema)


def validate_json(data: Dict[str, Any], validator) -> Tuple[bool, str]:
    """Validate JSON data against schema"""
    try:
        validator.validate(data)
        return True, ""
    except ValidationError as e:
        return False, str(e)
