#!/usr/bin/env python3
"""Assemble (and optionally upload) the ShuoTTS v3.2.1 ModelScope release (v3.2.0 model).

ModelScope carries only the current v3.2.0 model delivery: the single-file model,
v3.2 samples, benchmarks / figures / brand assets, the pure-Rust runtime
wrappers, licences and the ModelScope model card. Legacy weights (v3.0 / v3.1,
v2.0 P8M1, v1.2.1 ONNX) and legacy samples are deliberately not included.

Usage:
  python3 scripts/build_modelscope_release.py
  python3 scripts/build_modelscope_release.py --upload --repo-id greener/shuo-tts
"""
import argparse
import hashlib
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_REL = 'models/shuotts_v3.2/shuotts_v3.2.bin'
CARD_REL = 'release/modelscope/README.md'
OUT_DEFAULT = 'out/modelscope_v3'
DEFAULT_REPO_ID = 'greener/shuo-tts'
ROOT_FILES = ('LICENSE', 'NOTICE', 'THIRD_PARTY_LICENSES.md', 'CITATION.cff')
SCRIPT_FILES = ('shuotts.py', 'paradee_native.py')
TREES = ('benchmarks', 'brand', 'figures')


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def copy_tree(src, dst):
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = [d for d in dirnames if d not in ('__pycache__',)]
        rel = os.path.relpath(dirpath, src)
        target = os.path.join(dst, rel) if rel != '.' else dst
        os.makedirs(target, exist_ok=True)
        for name in filenames:
            if name == '.DS_Store' or name.endswith(('.pyc', '.log')):
                continue
            shutil.copy2(os.path.join(dirpath, name), os.path.join(target, name))


def front_matter(text):
    if not text.startswith('---\n'):
        raise SystemExit('model card has no YAML front matter')
    return text.split('---\n', 2)[1]


def citation_version():
    text = open(os.path.join(ROOT, 'CITATION.cff'), encoding='utf-8').read()
    version = re.search(r'^version:\s*([0-9][^\s]*)\s*$', text, re.M)
    date = re.search(r'^date-released:\s*(\S+)\s*$', text, re.M)
    if not version or not date:
        raise SystemExit('CITATION.cff lacks version / date-released')
    return version.group(1), date.group(1)


def check_relative_links(out):
    missing = []
    link = re.compile(r'\]\(([^)\s]+)\)')
    for dirpath, _dirnames, filenames in os.walk(out):
        for name in filenames:
            if not name.endswith('.md'):
                continue
            path = os.path.join(dirpath, name)
            text = open(path, encoding='utf-8').read()
            for target in link.findall(text):
                target = target.split('#', 1)[0].strip()
                if not target or target.startswith(('http://', 'https://', 'mailto:')):
                    continue
                if not os.path.exists(os.path.normpath(os.path.join(dirpath, target))):
                    missing.append((os.path.relpath(path, out), target))
    if missing:
        raise SystemExit('broken relative links in release package: %s' % missing[:10])


def build(out, model_path, card_path):
    if not os.path.exists(model_path):
        raise SystemExit('missing model: ' + model_path)
    if not os.path.exists(card_path):
        raise SystemExit('missing ModelScope card: ' + card_path)
    card = open(card_path, encoding='utf-8').read()
    front = front_matter(card)
    for key in ('license: Apache License 2.0', 'tasks:', 'frameworks:', 'domain:', 'language:'):
        if key not in front:
            raise SystemExit('ModelScope card lacks front-matter field: ' + key)
    if 'library_name: onnx' in front:
        raise SystemExit('ModelScope card must not use the HF ONNX library_name field')
    expected = re.search(r'SHA256=([0-9a-f]{64})', card)
    if not expected:
        raise SystemExit('model card does not publish a SHA256=<64 hex> value')
    actual = sha256_file(model_path)
    if expected.group(1) != actual:
        raise SystemExit('model SHA256 %s differs from card SHA256 %s' % (actual, expected.group(1)))

    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(os.path.join(out, 'samples'))
    os.makedirs(os.path.join(out, 'scripts'))

    shutil.copy2(model_path, os.path.join(out, 'shuotts_v3.2.bin'))
    for name in ROOT_FILES:
        shutil.copy2(os.path.join(ROOT, name), os.path.join(out, name))
    shutil.copy2(card_path, os.path.join(out, 'README.md'))
    for name in SCRIPT_FILES:
        shutil.copy2(os.path.join(ROOT, 'scripts', name), os.path.join(out, 'scripts', name))
    for name in TREES:
        copy_tree(os.path.join(ROOT, 'release', name), os.path.join(out, name))
    samples = os.path.join(ROOT, 'release', 'samples')
    for name in sorted(os.listdir(samples)):
        if name.startswith('v3_') and name.endswith('.wav'):
            shutil.copy2(os.path.join(samples, name), os.path.join(out, 'samples', name))

    version, released = citation_version()
    version_txt = '\n'.join([
        'ShuoTTS v%s — ModelScope model repository (v3.2.0 model; runtime/demo patch)' % version,
        'Model: shuotts_v3.2.bin',
        'Model SHA256: ' + actual,
        'Release date: ' + released,
        'License: Apache-2.0 (model/runtime) + MIT (Vocos-24kHz vocoder)',
        'Upstream: https://github.com/green-dalii/shuo-tts',
        'Hugging Face: https://huggingface.co/greenerdalii/shuo-tts',
        'Legacy weights are not included in this repository.',
    ]) + '\n'
    open(os.path.join(out, 'VERSION.txt'), 'w', encoding='utf-8').write(version_txt)

    files = []
    for dirpath, _dirnames, filenames in os.walk(out):
        for name in filenames:
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, out).replace(os.sep, '/')
            if rel == 'SHA256SUMS':
                continue
            files.append((rel, sha256_file(path), os.path.getsize(path)))
    files.sort()
    with open(os.path.join(out, 'SHA256SUMS'), 'w', encoding='utf-8') as f:
        for rel, digest, _size in files:
            f.write('%s  %s\n' % (digest, rel))

    legacy = [rel for rel, _h, _n in files if re.search(
        r'shuotts_v3\.(0|1)\.bin|paradee_int8\.onnx|paradee_v12\.p8m|paradee_zh\.py|'
        r'samples/(zh_|cs_|en_)|self_check\.py|(^|/)config\.json|requirements\.txt|'
        r'(^|/)example\.py|samples\.json', rel)]
    if legacy:
        raise SystemExit('legacy artefacts leaked into the ModelScope package: %s' % legacy[:10])
    check_relative_links(out)
    total = sum(n for _rel, _h, n in files) + os.path.getsize(os.path.join(out, 'SHA256SUMS'))
    print('built %s: %d files, %.2f MB, model sha256 %s' % (out, len(files) + 1, total / 1e6, actual))
    return front


def upload(repo_id, out, token, chinese_name, commit_message):
    try:
        from modelscope.hub.api import HubApi
        from modelscope.hub.constants import Licenses, ModelVisibility
    except ImportError as exc:
        raise SystemExit('ModelScope SDK is required for --upload: %s' % exc)
    api = HubApi()
    api.get_cookies(token, cookies_required=True)
    try:
        api.get_model(repo_id)
    except Exception:
        api.create_model(
            repo_id,
            visibility=ModelVisibility.PUBLIC,
            license=Licenses.APACHE_V2,
            chinese_name=chinese_name,
            token=token,
        )
    info = api.upload_folder(
        repo_id=repo_id,
        folder_path=out,
        commit_message=commit_message,
        commit_description='ModelScope mirror of the current ShuoTTS release; legacy weights are not included.',
        repo_type='model',
        token=token,
        max_workers=8,
    )
    print('uploaded:', repo_id)
    print('commit:', getattr(info, 'commit_url', info))
    print('https://www.modelscope.cn/models/' + repo_id)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=OUT_DEFAULT)
    ap.add_argument('--model', default=MODEL_REL)
    ap.add_argument('--card', default=CARD_REL)
    ap.add_argument('--upload', action='store_true')
    ap.add_argument('--repo-id', default=DEFAULT_REPO_ID)
    ap.add_argument('--commit-message', default='release: ShuoTTS v3.2.1 (ModelScope, v3.2.0 model)')
    args = ap.parse_args()
    out = os.path.join(ROOT, args.out)
    model = os.path.join(ROOT, args.model)
    card = os.path.join(ROOT, args.card)
    build(out, model, card)
    if not args.upload:
        print('dry run: pass --upload to publish')
        return
    version, _date = citation_version()
    chinese_name = 'ShuoTTS v%s 单文件纯 Rust 中英双语端侧 TTS' % version
    upload(args.repo_id, out, os.environ.get('MODELSCOPE_API_TOKEN'), chinese_name, args.commit_message)


if __name__ == '__main__':
    main()