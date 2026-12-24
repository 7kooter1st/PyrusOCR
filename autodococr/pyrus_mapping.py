"""Resolve form fields by code/name and plan unambiguous field updates."""
import json
import re
from typing import Literal
from pathlib import Path
from datetime import date
from .contracts import PipelineError

DEFAULT_MAPPING = Path(__file__).resolve().parents[1] / 'api/pyrus/field_mapping.json'


def load_mapping(path=None):
    return json.loads(Path(path or DEFAULT_MAPPING).read_text(encoding='utf-8'))


def walk_fields(fields, parents=()):
    for field in fields:
        yield field, parents
        if field.get('type') == 'title':
            children = field.get('info', {}).get('fields')
            if children is None:
                children = (field.get('value') or {}).get('fields', [])
            yield from walk_fields(children, (*parents, field))


def empty(value):
    # 0, false, nonempty collections and sentinel text are existing values.
    return value is None or (isinstance(value, str) and not value.strip())


def resolve(selector, form):
    fields = list(walk_fields(form.get('fields', [])))
    code = selector.get('code')
    matches = [(f, p) for f, p in fields if code and (f.get('code') or f.get('info', {}).get('code')) == code]
    if len(matches) == 1:
        field, parents = matches[0]
        if field.get('type') != selector['type']:
            return None, 'target_type_changed'
        return (field, parents), None
    section = selector.get('section')
    if section:
        fields = [(f, p) for f, p in fields if any(x.get('name') == section for x in p)]
    elif section == '':
        fields = [(f, p) for f, p in fields if not p]
    matches = [(f, p) for f, p in fields if code and (f.get('code') or f.get('info', {}).get('code')) == code]
    if not matches:
        matches = [(f, p) for f, p in fields if f.get('name') == selector['name']]
    if len(matches) != 1:
        return None, 'ambiguous_target' if matches else 'missing_target'
    field, parents = matches[0]
    if field.get('type') != selector['type']:
        return None, 'target_type_changed'
    return (field, parents), None


def nested_updates(flat, form):
    def visit(fields):
        result = []
        for field in fields:
            if field.get('type') == 'title':
                children = visit(field.get('info', {}).get('fields', []))
                if children:
                    result.append({'id': field['id'], 'value': {'fields': children}})
            elif field['id'] in flat:
                result.append({'id': field['id'], 'value': flat[field['id']]})
        return result
    return {'field_updates': visit(form.get('fields', []))}


FillMode = Literal["fill_empty", "replace_placeholders", "overwrite"]
PLACEHOLDER = re.compile(r"замен(?:ить|и|ите|ять|яй|яйте)(?:\s*:\s*.*)?", re.I)


def writable(value, mode):
    if empty(value) or mode == "overwrite":
        return True
    return (mode == "replace_placeholders" and isinstance(value, str)
            and bool(PLACEHOLDER.fullmatch(value.strip())))


def plan_updates(task, form, documents, mapping=None, *, fill_mode: FillMode = "fill_empty"):
    mapping = mapping or load_mapping()
    if task.get('form_id') != form.get('id'):
        raise PipelineError('form_mismatch', 'Форма не соответствует задаче', 422)
    current = {}
    for f, parents in walk_fields(task.get('fields', [])):
        if f['id'] in current:
            raise PipelineError('duplicate_task_field', 'Неоднозначное поле задачи', 422)
        current[f['id']] = f.get('value')
    candidates, skipped = {}, []
    grouped = {kind: {} for kind in mapping['documents']}
    for document_index, document in enumerate(documents):
        kind = document['document_type']
        rules = mapping['documents'].get(kind, {})
        for source, value in document['fields'].items():
            detail = {'document_index': document_index, 'document_type': kind, 'source': source}
            detail.update({k: document[k] for k in ("attachment_id", "page") if k in document})
            if empty(value):
                continue
            selector = rules.get(source)
            if not selector:
                skipped.append({**detail, 'reason': 'unmapped_field'})
                continue
            target, reason = resolve(selector, form)
            if reason:
                skipped.append({**detail, 'reason': reason})
                continue
            field, parents = target
            fid = field['id']
            if fid not in current:
                skipped.append({**detail, 'field_id': fid, 'reason': 'current_value_unavailable'})
                continue
            if not writable(current[fid], fill_mode):
                skipped.append({**detail, 'field_id': fid, 'reason': 'already_filled'})
                continue
            if field['type'] == 'text':
                value = str(value)
            elif field['type'] == 'date':
                try:
                    value = date.fromisoformat(value).isoformat()
                except (ValueError, TypeError):
                    skipped.append({**detail, 'field_id': fid, 'reason': 'invalid_date'})
                    continue
            else:
                skipped.append({**detail, 'field_id': fid, 'reason': 'unsupported_target_type'})
                continue
            candidates.setdefault(fid, []).append((kind, value, detail))
    conflicts = []
    flat = {}
    for fid, readings in candidates.items():
        if len({v for _, v, _ in readings}) > 1:
            conflicts.append({'field_id': fid, 'reason': 'conflicting_documents',
                              'sources': [detail for _, _, detail in readings]})
            continue
        kind, value, _ = readings[0]
        if current[fid] == value:
            skipped.append({**readings[0][2], 'field_id': fid, 'reason': 'unchanged'})
            continue
        flat[fid] = value
        # One physical target appears in at most one request, even if types share it.
        grouped[kind][fid] = value
    path = f"tasks/{task['id']}/comments"
    return {'task_id': task['id'], 'form_id': form['id'], 'write_performed': False,
            'requests': {kind: {'method': 'POST', 'path': path, 'json': nested_updates(values, form)}
                         for kind, values in grouped.items()},
            'combined_request': {'method': 'POST', 'path': path, 'json': nested_updates(flat, form)},
            'skipped': skipped, 'conflicts': conflicts}
