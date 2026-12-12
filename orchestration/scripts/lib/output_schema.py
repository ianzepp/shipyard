"""Validate the JSON Schema subset used by pass and triage.

Only schema-defined paths and array indices may appear in errors.
"""
import re


def validate_schema(value, schema, path='$'):
    kind = schema.get('type')
    types = {'object': dict, 'array': list, 'string': str, 'boolean': bool, 'integer': int}
    if kind not in types or type(value) is not types[kind]:
        raise ValueError(f'{path}: expected {kind}')
    if 'enum' in schema and value not in schema['enum']:
        raise ValueError(f'{path}: schema enum mismatch')
    if kind == 'string':
        if len(value) < schema.get('minLength', 0) or len(value) > schema.get('maxLength', float('inf')):
            raise ValueError(f'{path}: schema string length')
        if 'pattern' in schema and re.search(schema['pattern'], value) is None:
            raise ValueError(f'{path}: schema pattern mismatch')
    elif kind == 'array':
        if len(value) > schema.get('maxItems', float('inf')):
            raise ValueError(f'{path}: schema array length')
        if schema.get('uniqueItems') and any(item in value[:i] for i, item in enumerate(value)):
            raise ValueError(f'{path}: schema duplicate items')
        for index, item in enumerate(value):
            validate_schema(item, schema['items'], f'{path}[{index}]')
    elif kind == 'object':
        props = schema.get('properties', {})
        for key in schema.get('required', []):
            if key not in value:
                raise ValueError(f'{path}.{key}: required field missing')
        if schema.get('additionalProperties') is False and value.keys() - props.keys():
            raise ValueError(f'{path}: schema unexpected field')
        for key, item in value.items():
            if key in props:
                validate_schema(item, props[key], f'{path}.{key}')
