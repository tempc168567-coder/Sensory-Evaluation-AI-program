"""JSON Schema registry for question_type config fields.

Each schema validates the `config` JSONB field of a question.
Lock validation runs all registered schemas.
"""
from typing import Any

import jsonschema

# --------------------------------------------------------------------------
# Schema definitions per question_type
# --------------------------------------------------------------------------

_SCHEMAS: dict[str, dict[str, Any]] = {
    "line_scale": {
        "type": "object",
        "required": ["scale_min", "scale_max"],
        "properties": {
            "scale_min": {"type": "number"},
            "scale_max": {"type": "number"},
            "scale_type": {
                "type": "string",
                "enum": ["unstructured_line", "structured_line", "continuous"],
            },
            "step": {"type": "number", "exclusiveMinimum": 0},
            "show_reference_anchors_in_ui": {"type": "boolean"},
            "anchors": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["at", "label"],
                    "properties": {
                        "at": {"type": "number"},
                        "label": {"type": "string"},
                        "reference": {"type": "string"},
                    },
                    "additionalProperties": False,
                },
            },
        },
        "additionalProperties": False,
    },
    "category": {
        "type": "object",
        "required": ["options"],
        "properties": {
            "options": {"type": "array", "minItems": 2, "items": {"type": "string"}},
            "single_select": {"type": "boolean"},
        },
    },
    "cata": {
        "type": "object",
        "properties": {
            "min_select": {"type": "integer"},
            "max_select": {"type": ["integer", "null"]},
            "randomize": {"type": "boolean"},
        },
    },
    "rata": {
        "type": "object",
        "properties": {
            "intensity_levels": {"type": "integer", "minimum": 2},
            "randomize": {"type": "boolean"},
        },
    },
    "jar": {
        "type": "object",
        "required": ["levels"],
        "properties": {
            "levels": {"type": "integer", "enum": [3, 5, 7]},
            "labels": {"type": "array"},
        },
    },
    "hedonic_9pt": {
        "type": "object",
        "properties": {
            "labels": {"type": "array", "minItems": 9, "maxItems": 9},
            "show_numbers": {"type": "boolean"},
        },
    },
    "hedonic_face": {
        "type": "object",
        "properties": {
            "levels": {"type": "integer"},
        },
    },
    "rank": {
        "type": "object",
        "properties": {
            "criterion": {"type": "string"},
            "ties_allowed": {"type": "boolean"},
        },
    },
    "tds": {
        "type": "object",
        "required": ["duration_ms", "attribute_pool"],
        "properties": {
            "duration_ms": {"type": "integer", "minimum": 1000},
            "attribute_pool": {
                "type": "array",
                "minItems": 2,
                "items": {
                    "type": "object",
                    "required": ["attribute_id", "label"],
                    "properties": {
                        "attribute_id": {"type": "string", "format": "uuid"},
                        "label": {"type": "string"},
                    },
                },
            },
            "allow_none": {"type": "boolean"},
            "randomize_button_layout_per_panelist": {"type": "boolean"},
        },
    },
    "ti": {
        "type": "object",
        "required": ["duration_ms", "intensity_scale"],
        "properties": {
            "duration_ms": {"type": "integer", "minimum": 1000},
            "intensity_scale": {
                "type": "object",
                "required": ["min", "max"],
                "properties": {
                    "min": {"type": "number"},
                    "max": {"type": "number"},
                    "step": {"type": "number"},
                },
            },
            "sampling_rate_hz": {"type": "integer", "minimum": 1},
        },
    },
    "free_text": {
        "type": "object",
        "properties": {
            "max_length": {"type": "integer"},
            "multiline": {"type": "boolean"},
        },
    },
    "demographic": {
        "type": "object",
        "properties": {
            "field_type": {"type": "string", "enum": ["text", "select", "number", "date"]},
            "options": {"type": "array"},
        },
    },
    "triangle": {
        "type": "object",
        "required": ["sample_pair"],
        "properties": {
            "sample_pair": {
                "type": "array",
                "minItems": 2,
                "maxItems": 2,
                "uniqueItems": True,
                "items": {"type": "string", "minLength": 1},
            },
            "odd_position": {"type": "string", "enum": ["random", "fixed"]},
            "presentation": {"type": "string", "enum": ["simultaneous", "sequential"]},
            "blind_code_strategy": {"type": "string"},
            "include_difference_direction_question": {"type": "boolean"},
        },
    },
    "duo_trio": {
        "type": "object",
        "required": ["reference_sample", "test_samples"],
        "properties": {
            "reference_sample": {"type": "string"},
            "test_samples": {"type": "array", "minItems": 2, "maxItems": 2},
            "reference_mode": {"type": "string", "enum": ["constant", "balanced"]},
            "blind_code_strategy": {"type": "string"},
        },
    },
    "tetrad": {
        "type": "object",
        "required": ["sample_pair"],
        "properties": {
            "sample_pair": {
                "type": "array",
                "minItems": 2,
                "maxItems": 2,
                "uniqueItems": True,
                "items": {"type": "string", "minLength": 1},
            },
            "mode": {"type": "string", "enum": ["unspecified", "specified"]},
        },
    },
    "paired_comparison": {
        "type": "object",
        "required": ["sample_pair"],
        "properties": {
            "sample_pair": {"type": "array", "minItems": 2, "maxItems": 2},
            "criterion": {"type": "string"},
        },
    },
    "two_afc": {
        "type": "object",
        "required": ["sample_pair", "criterion"],
        "properties": {
            "sample_pair": {
                "type": "array",
                "minItems": 2,
                "maxItems": 2,
                "uniqueItems": True,
                "items": {"type": "string", "minLength": 1},
            },
            "criterion": {"type": "string", "minLength": 1},
        },
    },
    "three_afc": {
        "type": "object",
        "required": ["sample_pair", "criterion"],
        "properties": {
            "sample_pair": {
                "type": "array",
                "minItems": 2,
                "maxItems": 2,
                "uniqueItems": True,
                "items": {"type": "string", "minLength": 1},
            },
            "criterion": {"type": "string", "minLength": 1},
        },
    },
}


def validate_question_config(question_type: str, config: dict[str, Any]) -> list[str]:
    """Validate question config against its JSON Schema. Returns list of error messages."""
    schema = _SCHEMAS.get(question_type)
    if schema is None:
        return []  # unknown type — no schema, no error (future-proofing)

    validator = jsonschema.Draft7Validator(schema)
    errors = []
    for error in sorted(validator.iter_errors(config), key=str):
        errors.append(f"{'.'.join(str(p) for p in error.absolute_path) or 'root'}: {error.message}")
    return errors


def discrimination_types() -> frozenset[str]:
    return frozenset({"triangle", "duo_trio", "tetrad", "paired_comparison", "two_afc", "three_afc"})
