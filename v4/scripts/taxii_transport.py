"""Read one TAXII 2.1 objects page from the exact HTTPS endpoint chosen by the caller."""
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
from ipaddress import IPv4Address, IPv6Address
import os
import re
import ssl
from urllib.parse import quote, urlencode

from taxii_pages import MAX_OBJECTS, MAX_PAGE_BYTES, TaxiiError, valid_token

TIMEOUT = 30
MEDIA_TYPE = 'application/taxii+json;version=2.1'
ENDPOINT = re.compile(
    r'https://(?P<host>\[[0-9A-Fa-f:.]+\]|[a-zA-Z0-9.-]+)(?::(?P<port>[1-9][0-9]{0,4}))?'
    r'(?P<path>/(?:[a-zA-Z0-9._~-]+/)*collections/[a-zA-Z0-9._~-]+/objects/)')
DNS_LABEL = re.compile(r'[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?')


def _endpoint(endpoint):
    # Validate before parsing or normalizing anything. No userinfo, escaped
    # separators, proxy URLs, query strings or ambiguous numeric hosts.
    match = isinstance(endpoint, str) and len(endpoint) <= 2048 and ENDPOINT.fullmatch(endpoint)
    if not match or any(part in ('.', '..') for part in match['path'].split('/')):
        raise TaxiiError('expected an explicit HTTPS TAXII collection objects endpoint')
    host = match['host']
    port = int(match['port'] or '443')
    if port > 65535:
        raise TaxiiError('invalid TAXII endpoint port')
    try:
        if host.startswith('['):
            host = host[1:-1]
            IPv6Address(host)
        elif re.fullmatch(r'[0-9]+|0[xX][0-9a-fA-F]+', host.split('.')[-1]):
            IPv4Address(host)
        elif len(host) > 253 or not all(DNS_LABEL.fullmatch(label) for label in host.split('.')):
            raise ValueError
    except ValueError:
        raise TaxiiError('invalid TAXII endpoint host') from None
    return host, port, match['path']


def validate_endpoint(endpoint: str) -> str:
    _endpoint(endpoint)
    return endpoint


def _headers(auth_env):
    headers = {'Accept': MEDIA_TYPE, 'Accept-Encoding': 'identity', 'Connection': 'close',
               'User-Agent': 'TinyBrain-TAXII/1'}
    if auth_env is not None:
        if not isinstance(auth_env, str) or not re.fullmatch(r'[a-zA-Z_][a-zA-Z0-9_]{0,127}', auth_env):
            raise TaxiiError('invalid TAXII authorization environment variable name')
        auth = os.environ.get(auth_env, '')
        if len(auth) > 8192 or not re.fullmatch(r'Basic [a-zA-Z0-9+/]+={0,2}|Bearer [a-zA-Z0-9._~+/-]+=*',
                                               auth, flags=re.ASCII | re.IGNORECASE):
            raise TaxiiError('expected a Basic or Bearer authorization value in the named variable')
        headers['Authorization'] = auth
    return headers


class _InvalidResponse(TaxiiError):
    """Only local, non-sensitive diagnostics may pass through to the caller."""


def _header(response, name):
    values = response.headers.get_all(name, [])
    if not values:
        return None
    if len(values) != 1 or not isinstance(values[0], str) or not values[0].isascii() or len(values[0]) > 256:
        raise _InvalidResponse('invalid or duplicate TAXII response header')
    return values[0].strip(' \t')


def _check_media_type(value):
    parts = [part.strip(' \t').lower() for part in (value or '').split(';')]
    params = set()
    for param in parts[1:]:
        if re.fullmatch(r'version[ \t]*=[ \t]*(?:2\.1|"2\.1")', param):
            params.add('version')
        elif re.fullmatch(r'charset[ \t]*=[ \t]*(?:utf-8|"utf-8")', param):
            params.add('charset')
    if parts[0] != 'application/taxii+json' or 'version' not in params or len(params) != len(parts) - 1:
        raise _InvalidResponse('expected TAXII 2.1 JSON response')


def _read(response, cap):
    if response.status != 200:
        raise _InvalidResponse(f'TAXII request failed with HTTP {response.status}')
    _check_media_type(_header(response, 'Content-Type'))
    encoding = _header(response, 'Content-Encoding')
    transfer = _header(response, 'Transfer-Encoding')
    length = _header(response, 'Content-Length')
    if ((encoding is not None and encoding.lower() != 'identity')
            or (transfer is not None and (transfer.lower() != 'chunked' or length is not None))):
        raise _InvalidResponse('unsupported TAXII response encoding')
    if length is not None and (not length.isdecimal() or int(length) > cap):
        raise _InvalidResponse('invalid or oversized TAXII response length')
    first = _header(response, 'X-TAXII-Date-Added-First')
    last = _header(response, 'X-TAXII-Date-Added-Last')
    if any(v is not None and not re.fullmatch(r'[0-9T:.Z-]{1,64}', v) for v in (first, last)):
        raise _InvalidResponse('invalid TAXII date header')
    # The server can omit Content-Length. Bound reads even with chunked framing.
    body = bytearray()
    while chunk := response.read(min(64 * 1024, cap + 1 - len(body))):
        body.extend(chunk)
        if len(body) > cap:
            raise _InvalidResponse('oversized TAXII response')
    if length is not None and len(body) != int(length):
        raise _InvalidResponse('truncated TAXII response')
    return bytes(body), first, last


def fetch_page(endpoint: str, *, limit: int, added_after: str | None,
               next_token: str | None, auth_env: str | None,
               max_bytes: int = MAX_PAGE_BYTES) -> tuple[bytes, str | None, str | None]:
    host, port, path = _endpoint(endpoint)
    if type(limit) is not int or not 1 <= limit <= MAX_OBJECTS:
        raise TaxiiError('invalid TAXII page limit')
    if type(max_bytes) is not int or max_bytes <= 0:
        raise TaxiiError('TAXII transfer budget exhausted')
    query = {'limit': limit, 'match[spec_version]': '2.1'}
    if added_after is not None:
        if not isinstance(added_after, str) or not re.fullmatch(r'[0-9T:.Z-]{1,64}', added_after):
            raise TaxiiError('invalid TAXII added_after value')
        query['added_after'] = added_after
    if next_token is not None:
        if not valid_token(next_token):
            raise TaxiiError('invalid TAXII continuation token')
        query['next'] = next_token
    # Opaque cursors, even URL-shaped ones, are only ever query values.
    target = path + '?' + urlencode(query, quote_via=quote)
    headers = _headers(auth_env)
    try:
        with closing(HTTPSConnection(host, port, timeout=TIMEOUT, context=ssl.create_default_context())) as conn:
            conn.request('GET', target, headers=headers)
            with conn.getresponse() as response:
                return _read(response, min(MAX_PAGE_BYTES, max_bytes))
    except _InvalidResponse:
        raise
    except (HTTPException, OSError, ValueError, OverflowError):
        # The underlying exception may contain a URL, header or server bytes.
        raise TaxiiError('TAXII HTTPS request failed') from None
