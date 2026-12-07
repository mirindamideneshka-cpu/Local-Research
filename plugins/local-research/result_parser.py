"""Extract model JSON without inventing missing findings or repairing source text."""
import json
import re

ARRAYS = ('findings', 'data_flow', 'hypotheses', 'ruled_out', 'uncertainty', 'suggested_next_check')

def normalize(value):
    if not isinstance(value, dict) or not isinstance(value.get('summary'), str):
        raise ValueError('report must be an object with a string summary')
    if not isinstance(value.get('findings'), list):
        raise ValueError('report findings must be an array')
    out = dict(value)
    for key in ARRAYS:
        items = out.get(key, [])
        if not isinstance(items, list): items = []
        if key in ('uncertainty', 'suggested_next_check'):
            out[key] = [x for x in items if isinstance(x, str)]
            continue
        out[key] = [x for x in items if isinstance(x, dict)]
        for x in out[key]:
            for field in ('evidence', 'evidence_for', 'evidence_against'):
                if field in x:
                    x[field] = [r for r in x[field] if isinstance(r, str)] if isinstance(x[field], list) else []
            for field in ('location', 'fact', 'quote', 'step', 'claim', 'hypothesis'):
                if field in x and not isinstance(x[field], str): x[field] = ''
    return out

def parse_report(content):
    if not isinstance(content, str): raise ValueError('model content is not text')
    text = content.strip().lstrip('\ufeff')
    # Thought text is not an answer and must never be salvaged as findings.
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.S).strip()
    if '<think>' in text:
        raise ValueError('Unclosed thinking block is not a final report')
    decoder = json.JSONDecoder()
    candidates = [0] + [m.start() for m in re.finditer(r'\{', text) if m.start() != 0]
    for start in candidates:
        try:
            value, end = decoder.raw_decode(text, start)
            return normalize(value), {'mode': 'json' if start == 0 and end == len(text) else 'wrapped_json', 'partial': False}
        except (ValueError, TypeError): pass
    # Recover only complete top-level values and complete array objects from a cut-off report.
    for start in candidates:
        if text[start:start+1] != '{': continue
        pos = start + 1; values = {}
        try:
            while True:
                while pos < len(text) and text[pos].isspace(): pos += 1
                key, pos = decoder.raw_decode(text, pos)
                if not isinstance(key, str): break
                while pos < len(text) and text[pos].isspace(): pos += 1
                if text[pos:pos+1] != ':': break
                pos += 1
                while pos < len(text) and text[pos].isspace(): pos += 1
                try: value, pos = decoder.raw_decode(text, pos)
                except ValueError:
                    if key == 'findings' and text[pos:pos+1] == '[':
                        pos += 1; items = []
                        while True:
                            while pos < len(text) and text[pos].isspace(): pos += 1
                            try: item, pos = decoder.raw_decode(text, pos)
                            except ValueError: break
                            if not isinstance(item, dict): break
                            items.append(item)
                            while pos < len(text) and text[pos].isspace(): pos += 1
                            if text[pos:pos+1] != ',': break
                            pos += 1
                        values[key] = items
                    break
                values[key] = value
                while pos < len(text) and text[pos].isspace(): pos += 1
                if text[pos:pos+1] != ',': break
                pos += 1
        except (ValueError, IndexError): pass
        if values.get('findings'):
            try:
                result = normalize(values)
                result['uncertainty'].append('Model JSON was incomplete; only fully decoded findings were retained. Missing fields are not evidence.')
                return result, {'mode': 'complete_fields', 'partial': True}
            except ValueError: pass
    raise ValueError('No usable report JSON; raw model response retained for diagnosis')
