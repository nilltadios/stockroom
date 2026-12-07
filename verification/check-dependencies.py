#!/usr/bin/env -S uv run --python 3.15
"""Record dependency provenance and compare direct crates, git pins, and Rust with upstream."""
import datetime, json, pathlib, subprocess, sys, tomllib, urllib.request

root = pathlib.Path(__file__).resolve().parents[1]
out = root / 'verification' / 'dependency-sources'
out.mkdir(exist_ok=True)


def command(*args):
    return subprocess.check_output(args, cwd=root, text=True).strip()


def fetch(url, name):
    request = urllib.request.Request(url, headers={'User-Agent': 'stockroom-dependency-check/1'})
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read()
    (out / name).write_bytes(body)
    return body


metadata = json.loads(command('cargo', 'metadata', '--locked', '--all-features', '--format-version=1'))
packages = {p['id']: p for p in metadata['packages']}
node = next(n for n in metadata['resolve']['nodes'] if n['id'] == metadata['resolve']['root'])
manifest = tomllib.loads((root / 'Cargo.toml').read_text())
declared = {**manifest.get('dependencies', {}), **manifest.get('dev-dependencies', {})}

versions = {}
outdated = []
for dep in node['deps']:
    package = packages[dep['pkg']]
    name = package['name']
    if name not in declared:
        continue
    info = {'resolved': package['version'], 'source': package['source']}
    if package['source'] and package['source'].startswith('registry+'):
        url = f'https://crates.io/api/v1/crates/{name}'
        data = json.loads(fetch(url, name + '.json'))
        latest = data['crate'].get('max_stable_version') or data['crate']['max_version']
        current = latest == package['version']
        info.update(latest_stable=latest, current=current, source_url=url)
        if not current:
            outdated.append(f'{name}: {package["version"]} -> {latest}')
    versions[name] = info

stable_url = 'https://static.rust-lang.org/dist/channel-rust-stable.toml'
stable = tomllib.loads(fetch(stable_url, 'rust-stable.toml').decode())
rust_latest_stable = stable['pkg']['rust']['version']
rust_latest_num = rust_latest_stable.split()[0]
toolchain_channel = tomllib.loads((root / 'rust-toolchain.toml').read_text())['toolchain']['channel']
flatpak_manifest = json.loads((root / 'flatpak' / 'dev.nilltadios.Stockroom.json').read_text())
flatpak_rust_url = flatpak_manifest['modules'][0]['sources'][0]['url']
rust_current = (
    toolchain_channel == rust_latest_num
    and f'rust-{toolchain_channel}-' in flatpak_rust_url
)
if not rust_current:
    outdated.append(
        f'rust: toolchain={toolchain_channel} flatpak_url={flatpak_rust_url} latest={rust_latest_num}'
    )

libcosmic_pinned = versions['libcosmic']['source'].rsplit('#', 1)[1]
libcosmic_head = command('git', 'ls-remote', 'https://github.com/pop-os/libcosmic.git', 'HEAD').split()[0]
if libcosmic_pinned != libcosmic_head:
    outdated.append(f'libcosmic: {libcosmic_pinned[:12]} -> {libcosmic_head[:12]}')

cosmic_protocols_pinned = versions['cosmic-protocols']['source'].rsplit('#', 1)[1]
cosmic_protocols_head = command('git', 'ls-remote', 'https://github.com/pop-os/cosmic-protocols.git', 'HEAD').split()[0]
if cosmic_protocols_pinned != cosmic_protocols_head:
    outdated.append(f'cosmic-protocols: {cosmic_protocols_pinned[:12]} -> {cosmic_protocols_head[:12]}')

update = subprocess.run(['cargo', 'update', '--dry-run', '--verbose'], cwd=root, text=True, capture_output=True)
(out / 'cargo-update.txt').write_text(update.stdout + update.stderr)

result = {
    'checked_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'python': sys.executable,
    'rustc': command('rustc', '--version'),
    'cargo': command('cargo', '--version'),
    'rust_toolchain_channel': toolchain_channel,
    'rust_latest_stable': rust_latest_stable,
    'rust_current': rust_current,
    'rust_source_url': stable_url,
    'libcosmic_pinned': libcosmic_pinned,
    'libcosmic_head': libcosmic_head,
    'cosmic_protocols_pinned': cosmic_protocols_pinned,
    'cosmic_protocols_head': cosmic_protocols_head,
    'direct_dependencies': dict(sorted(versions.items())),
    'outdated': outdated,
    'compatible_update_check_exit': update.returncode,
    'compatible_update_check_output': str(out / 'cargo-update.txt'),
}
(root / 'verification' / 'dependencies.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=2))
if update.returncode:
    raise SystemExit(update.returncode)
if outdated:
    print('OUTDATED:\n  ' + '\n  '.join(outdated), file=sys.stderr)
    raise SystemExit(1)
