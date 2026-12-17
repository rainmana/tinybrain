"""Build the release inventory from the compiler messages for this executable."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tomllib
from urllib.parse import quote


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def manifest(path):
    with path.open('rb') as stream:
        return tomllib.load(stream)


def build_inputs(messages):
    packages = {}
    executable = None
    with messages.open(encoding='utf-8') as stream:
        for line in stream:
            event = json.loads(line)
            if event['reason'] != 'compiler-artifact':
                continue
            path = Path(event['manifest_path'])
            packages[event['package_id']] = path
            if event['target']['name'] == 'tinybrain' and event['executable']:
                if path.resolve() != Path('Cargo.toml').resolve():
                    raise ValueError('Unexpected executable producer')
                executable = Path(event['executable'])
    if not executable or not executable.is_file():
        raise ValueError('Missing tinybrain executable in Cargo build messages')
    return executable, packages


NOTICE = re.compile(r'^(licen[cs]es?|copying|copyright|notices?|unlicense|authors|'
                    r'third[-_ ]party[-_ ](?:notices|licenses))(?:[-_. ]|$)', re.I)


def notice_files(directory, recursive):
    paths = directory.rglob('*') if recursive else directory.iterdir()
    return {path.relative_to(directory).as_posix(): path.read_bytes() for path in sorted(paths)
            if (NOTICE.match(path.name) or path.parent.name.lower() == 'licenses')
            and path.suffix.lower() not in ('.yml', '.yaml') and path.is_file()}


def native_component(package, directory, texts):
    # Versions come from the vendored C headers in the selected crate archive.
    headers = {'libsqlite3-sys': ('SQLite', 'sqlite3/sqlite3.h', 'SQLITE_VERSION'),
               'aws-lc-sys': ('AWS-LC', 'aws-lc/include/openssl/base.h', 'AWSLC_VERSION_NUMBER_STRING'),
               'lz4-sys': ('LZ4', 'liblz4/lib/lz4.h', 'LZ4'),
               'zstd-sys': ('Zstandard', 'zstd/lib/zstd.h', 'ZSTD')}
    if package not in headers:
        return None
    name, header, prefix = headers[package]
    contents = (directory / header).read_text(encoding='utf-8')
    if package in ('lz4-sys', 'zstd-sys'):
        version = '.'.join(re.search(rf'^#define {prefix}_VERSION_{part}\s+(\d+)', contents, re.M)[1]
                           for part in ('MAJOR', 'MINOR', 'RELEASE'))
    else:
        version = re.search(rf'^#define {prefix}\s+"([^"]+)"', contents, re.M)[1]
    if package == 'libsqlite3-sys':
        texts[header + ' (public-domain dedication)'] = contents.split('**********', 1)[0].encode()
    return {'type': 'library', 'name': name, 'version': version,
            'bom-ref': f'native:{name}@{version}', 'description': f'Vendored in {package}, version from {header}.'}


def write_inventory(bundle, packages, target, commit, binary_hash):
    lock = {(p['name'], p['version']): p for p in manifest(Path('Cargo.lock'))['package']}
    reviewed = {key: entry for entry in json.loads(Path('distribution/notice-sources.json').read_text())
                for key in entry['packages']}
    slate = Path('.deps/slatedb').resolve()
    slate_rev = output('git', '-C', slate, 'rev-parse', 'HEAD')
    slate_tree = output('git', '-C', slate, 'write-tree')
    helix = Path('.deps/helix').resolve()
    helix_rev = output('git', '-C', helix, 'rev-parse', 'HEAD')
    helix_tree = output('git', '-C', helix, 'write-tree')
    components, notices, stored = [], {}, set()
    root = None
    for package_id, path in sorted(packages.items()):
        directory = path.parent.resolve()
        info = manifest(path)['package']
        name = info['name']
        version = package_id.rsplit('#', 1)[-1].rsplit('@', 1)[-1]
        key = f'{name}@{version}'
        entry = lock[name, version]
        source = entry.get('source', '')
        license_expr = info.get('license')
        component = {'type': 'library', 'name': name, 'version': version, 'bom-ref': 'cargo:' + key}
        if source.startswith('registry+'):
            if source != 'registry+https://github.com/rust-lang/crates.io-index':
                raise ValueError(f'Unrecognized registry for {key}: {source}')
            source_url = f'https://static.crates.io/crates/{name}/{name}-{version}.crate'
            component['purl'] = f'pkg:cargo/{name}@{quote(version, safe="")}'
            component['externalReferences'] = [{'type': 'distribution', 'url': source_url,
                'hashes': [{'alg': 'SHA-256', 'content': entry['checksum']}]}]
            texts = notice_files(directory, recursive=True)
        elif source.startswith('git+'):
            repo = Path(output('git', '-C', directory, 'rev-parse', '--show-toplevel'))
            url, rev = source[4:].split('#')
            source_url = url.split('?')[0].removesuffix('.git') + '/tree/' + rev
            texts = notice_files(repo, recursive=False)
            texts.update(notice_files(directory, recursive=False))
            if isinstance(license_expr, dict):
                license_expr = manifest(repo / 'Cargo.toml')['workspace']['package']['license']
        elif directory.is_relative_to(slate):
            source_url = 'https://github.com/HelixDB/slatedb/tree/' + slate_rev
            component['properties'] = [{'name': 'tinybrain:patched-git-tree', 'value': slate_tree}]
            license_expr = manifest(slate / 'Cargo.toml')['workspace']['package']['license']
            texts = notice_files(slate, recursive=False)
            texts.update(notice_files(directory, recursive=False))
        elif directory.is_relative_to(helix):
            source_url = 'https://github.com/HelixDB/helix-db/tree/' + helix_rev
            component['properties'] = [{'name': 'tinybrain:patched-git-tree', 'value': helix_tree}]
            license_expr = license_expr if isinstance(license_expr, str) else 'Apache-2.0'
            texts = {'Helix root LICENSE': (helix / 'LICENSE').read_bytes()}
        elif path.resolve() == Path('Cargo.toml').resolve():
            source_url = 'https://github.com/rainmana/tinybrain/tree/' + commit
            texts = {'Tinybrain LICENSE': Path('../LICENSE').read_bytes()}
        else:
            raise ValueError(f'Unrecognized package source for {key}')
        if source_url and 'externalReferences' not in component:
            component['externalReferences'] = [{'type': 'vcs', 'url': source_url}]
        review = reviewed.get(key)
        if review:
            for filename, local in review['files'].items():
                texts[review['revision'] + '/' + filename] = (Path('distribution/upstream') / local).read_bytes()
            if review.get('include_standard_apache_license'):
                texts['Apache-2.0 (declared license option)'] = Path('distribution/upstream/flatbuffers-7e163021-LICENSE').read_bytes()
        if info.get('license-file'):
            texts[info['license-file']] = (directory / info['license-file']).read_bytes()
        if not texts or not isinstance(license_expr, str):
            raise ValueError(f'Missing distribution notice or license declaration for {key}')
        component['licenses'] = [{'expression': re.sub(r'\s*/\s*', ' OR ', license_expr)}]
        nested = native_component(name, directory, texts)
        if nested:
            component['components'] = [nested]
        ref = component['bom-ref']
        if ref in notices:
            raise ValueError(f'Ambiguous package identity: {ref}')
        files = {}
        for original, content in sorted(texts.items()):
            dest = 'notices/' + hashlib.sha256(content).hexdigest() + '.txt'
            if dest not in stored:
                bundle.writestr(dest, content)
                stored.add(dest)
            files[original] = dest
        notices[ref] = {'source': source_url, 'files': files}
        if isinstance(info.get('authors'), list) and info['authors']:
            notices[ref]['declared_authors'] = info['authors']
        if path.resolve() == Path('Cargo.toml').resolve():
            root = dict(component, type='application', hashes=[{'alg': 'SHA-256', 'content': binary_hash}])
        else:
            components.append(component)
    if root is None:
        raise ValueError('Missing Tinybrain package in release inventory')
    rust = output('rustc', '--version').split()[1]
    rust_ref = f'rust-std:{target}@{rust}'
    copyright_file = Path(output('rustc', '--print', 'sysroot')) / 'share/doc/rust/COPYRIGHT-library.html'
    bundle.write(copyright_file, 'notices/RUST-COPYRIGHT.html')
    notices[rust_ref] = {'source': f'https://github.com/rust-lang/rust/tree/{rust}/library',
                         'files': {'COPYRIGHT-library.html': 'notices/RUST-COPYRIGHT.html'}}
    components.append({'type': 'library', 'name': 'Rust standard library', 'version': rust, 'bom-ref': rust_ref})
    bom = {'bomFormat': 'CycloneDX', 'specVersion': '1.6', 'version': 1,
           'metadata': {'component': root, 'properties': [{'name': 'tinybrain:target', 'value': target},
               {'name': 'tinybrain:commit', 'value': commit},
               {'name': 'tinybrain:scope', 'value': 'Cargo compiler artifacts including build dependencies and proc macros, Rust standard library and identified bundled C libraries. Operating-system libraries and build tools are outside this inventory.'}]},
           'components': sorted(components, key=lambda c: c['bom-ref'])}
    for filename, document in [('sbom.cdx.json', bom), ('notices/index.json', notices)]:
        bundle.writestr(filename, json.dumps(document, indent=2, sort_keys=True) + '\n')
