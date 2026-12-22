"""Read TAXII 2.1 envelopes and STIX 2.1 bundles without reserializing objects."""
from dataclasses import dataclass
from datetime import datetime
import json
import math
import re
from uuid import RFC_4122, UUID


MAX_PAGE_BYTES = 16 * 1024 * 1024
MAX_OBJECT_BYTES = 8 * 1024 * 1024
MAX_OBJECTS = 1000
MAX_TOKEN_BYTES = 4096
MAX_BUNDLE_BYTES = 64 * 1024 * 1024
MAX_BUNDLE_OBJECTS = 50_000


class TaxiiError(ValueError):
    """A diagnostic safe to print, without response content or credentials."""


@dataclass(repr=False)
class Page:
    objects: list[bytes]
    more: bool
    next_token: str | None
    ids: list[str]


def timestamp(value: str) -> int:
    """Read TAXII's six-digit fractional UTC form as signed epoch nanoseconds."""
    # Python 3.14 can normalize 24:00 to the next day. Reject it before parsing.
    if isinstance(value, str) and re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-9]{2}:[0-9]{2}\.[0-9]{6}Z', value):
        try:
            delta = datetime.fromisoformat(value[:-1]) - datetime(1970, 1, 1)
        except ValueError:
            pass
        else:
            return ((delta.days * 86400 + delta.seconds) * 10**6 + delta.microseconds) * 1000
    raise TaxiiError('invalid TAXII UTC timestamp')


def valid_token(token) -> bool:
    return (isinstance(token, str) and 0 < len(token) <= MAX_TOKEN_BYTES and bool(token.strip())
            and not re.search(r'[\x00-\x1f\x7f-\x9f\ud800-\udfff]', token)
            and len(token.encode('utf-8')) <= MAX_TOKEN_BYTES)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate JSON field')
    return result


def _finite(number):
    value = float(number)
    if not math.isfinite(value):
        raise ValueError('nonfinite JSON number')
    return value


def _check_tree(value, depth=0):
    # CPython versions differ in the nesting tolerated by the JSON decoder.
    # Escaped lone surrogates can also survive a successful UTF-8 decode.
    if depth >= 128:
        raise ValueError('excessive JSON nesting')
    if isinstance(value, dict):
        for key, item in value.items():
            key.encode('utf-8')
            _check_tree(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _check_tree(item, depth + 1)
    elif isinstance(value, str):
        value.encode('utf-8')


def _identity(kind, ident):
    if (not isinstance(kind, str) or not re.fullmatch('[a-z0-9][a-z0-9-]{1,88}[a-z0-9]', kind)
            or '--' in kind or not isinstance(ident, str)
            or not ident.startswith(kind + '--') or len(ident) != len(kind) + 38):
        raise ValueError('invalid STIX identity')
    suffix = ident[-36:]
    uid = UUID(suffix)
    if str(uid) != suffix or uid.variant != RFC_4122:
        raise ValueError('invalid STIX UUID')


def _envelope(text, keys, limit):
    decode = json.JSONDecoder(object_pairs_hook=_unique, parse_float=_finite, parse_constant=_finite).raw_decode
    space = re.compile(r'[ \t\r\n]*').match
    pos = 0

    def take(delimiter):
        nonlocal pos
        pos = space(text, pos).end()
        if not text.startswith(delimiter, pos):
            return False
        pos += 1
        return True

    def require(delimiter):
        if not take(delimiter):
            raise ValueError('missing JSON delimiter')

    def entries(opening, closing):
        require(opening)
        if not take(closing):
            while True:
                yield
                if take(closing):
                    break
                require(',')

    fields, objects, ids = {}, [], []
    for _ in entries('{', '}'):
        start = space(text, pos).end()
        if not text.startswith('"', start):
            raise ValueError('expected JSON field')
        key, pos = decode(text, start)
        if key not in keys or key in fields:
            raise ValueError('unknown or duplicate envelope field')
        require(':')
        if key != 'objects':
            start = space(text, pos).end()
            if not text.startswith(('true', 'false') if key == 'more' else '"', start):
                raise ValueError('invalid envelope field')
            fields[key], pos = decode(text, start)
            continue
        fields[key] = True
        for _ in entries('[', ']'):
            start = space(text, pos).end()
            if len(objects) >= limit or not text.startswith('{', start):
                raise ValueError('invalid STIX object list')
            obj, pos = decode(text, start)
            _check_tree(obj)
            # Native import validates the complete bundle, including version history.
            if obj.get('spec_version', '2.1') != '2.1' or obj.get('type') == 'bundle':
                raise ValueError('expected a STIX 2.1 object')
            _identity(obj.get('type'), obj.get('id'))
            # Re-encode the original substring to preserve whitespace, escapes,
            # property order and number spellings regardless of Unicode offsets.
            raw = text[start:pos].encode('utf-8')
            if len(raw) > MAX_OBJECT_BYTES:
                raise ValueError('oversized STIX object')
            objects.append(raw)
            ids.append(obj['id'])
        if not objects:
            raise ValueError('empty STIX object list')
    if space(text, pos).end() != len(text):
        raise ValueError('trailing JSON data')
    return fields, objects, ids


def parse_page(data: bytes) -> Page:
    if not isinstance(data, bytes) or len(data) > MAX_PAGE_BYTES:
        raise TaxiiError('invalid or oversized TAXII page')
    try:
        fields, objects, ids = _envelope(data.decode('utf-8'), {'objects', 'more', 'next'}, MAX_OBJECTS)
    except (ValueError, RecursionError, OverflowError):
        # A server-supplied field, token or response text may be sensitive.
        raise TaxiiError('invalid TAXII envelope or STIX object') from None
    more, token = fields.get('more', False), fields.get('next')
    if more != ('next' in fields):
        raise TaxiiError('expected next token exactly when TAXII more is true')
    if more and (not objects or not valid_token(token)):
        raise TaxiiError('empty page or invalid TAXII continuation')
    return Page(objects, more, token, ids)


def bundle_objects(data: bytes) -> list[bytes]:
    if not isinstance(data, bytes) or len(data) > MAX_BUNDLE_BYTES:
        raise TaxiiError('invalid or oversized STIX bundle')
    try:
        fields, objects, _ = _envelope(data.decode('utf-8'), {'objects', 'type', 'id'}, MAX_BUNDLE_OBJECTS)
        if fields.get('type') != 'bundle' or not objects:
            raise TaxiiError('expected STIX bundle')
        _identity('bundle', fields.get('id'))
    except (ValueError, RecursionError, OverflowError):
        raise TaxiiError('invalid STIX bundle or object') from None
    return objects
