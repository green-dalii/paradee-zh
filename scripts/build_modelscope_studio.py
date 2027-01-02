#!/usr/bin/env python3
"""Build (and optionally push) the ModelScope Studio Static mirror of the v3.2 demo.

The demo payload is the same pure-static site as the Hugging Face Space: index.html,
v3_app.js, v3_worker.js, the 1.00 MB WASM engine, the 29.94 MiB single-file model,
the A/B samples and brand assets. Only the README card differs: ModelScope Studio
uses its own card format (domain / tags / models / license).

Usage:
  python3 scripts/build_modelscope_studio.py
  python3 scripts/build_modelscope_studio.py --upload --repo-id greener/shuo-tts-demo
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_v3_space as hf_space  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STUDIO_CARD_REL = 'release/modelscope/studio/README.md'
OUT_DEFAULT = 'out/ms_studio_v3'
DEFAULT_REPO_ID = 'greener/shuo-tts-demo'
REQUIRED = (
    'index.html', 'v3_app.js', 'v3_worker.js',
    'shuotts_wasm.wasm', 'shuotts_v3.2.bin', 'README.md',
    'brand/favicon.svg', 'brand/logo-mark.svg',
    'samples/v3_polyphone.wav',
)


def validate(out):
    for rel in REQUIRED:
        if not os.path.exists(os.path.join(out, rel)):
            raise SystemExit('missing Studio file: ' + rel)
    identity = hf_space.check_worker_model_identity(out)
    if identity:
        raise SystemExit('worker/model identity mismatch: ' + '; '.join(identity))
    card = open(os.path.join(out, 'README.md'), encoding='utf-8').read()
    if not card.startswith('---\n'):
        raise SystemExit('Studio card has no YAML front matter')
    front = card.split('---\n', 2)[1]
    for key in ('domain:', 'tags:', 'models:', '  - greener/shuo-tts', 'license: Apache License 2.0'):
        if key not in front:
            raise SystemExit('Studio card lacks front-matter field: ' + key)
    for key in ('sdk: static', 'custom_headers:', 'app_file:'):
        if key in front:
            raise SystemExit('Studio card still carries Hugging Face fields: ' + key)
    total = 0
    count = 0
    for dirpath, _dirnames, filenames in os.walk(out):
        for name in filenames:
            count += 1
            total += os.path.getsize(os.path.join(dirpath, name))
    if total > 40_000_000:
        raise SystemExit('Studio payload %.1f MB > 40 MB budget' % (total / 1e6))
    print('built %s: %d files, %.2f MB' % (out, count, total / 1e6))


def git_token():
    token = os.environ.get('MODELSCOPE_API_TOKEN')
    if token:
        return token
    path = os.path.expanduser('~/.modelscope/credentials/git_token')
    if not os.path.exists(path):
        raise SystemExit('no ModelScope token: set MODELSCOPE_API_TOKEN or run modelscope login')
    return open(path, encoding='utf-8').read().strip()


def run_git(args, cwd, token, env=None):
    proc = subprocess.run(['git'] + args, cwd=cwd, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        message = (proc.stderr or proc.stdout).replace(token, '<token>')
        raise SystemExit('git %s failed: %s' % (' '.join(args[:2]), message.strip()[:800]))
    return proc.stdout


def upload(repo_id, out, token, commit_message):
    if shutil.which('git-lfs') is None:
        raise SystemExit('git-lfs is required to push the 29.94 MiB model and 1.00 MB wasm')
    token_q = urllib.parse.quote(token, safe='')
    url = 'https://oauth2:%s@www.modelscope.cn/studios/%s.git' % (token_q, repo_id)
    tmp = tempfile.mkdtemp(prefix='ms_studio_', dir=os.path.join(ROOT, 'out'))
    env = dict(os.environ)
    env['GIT_LFS_SKIP_SMUDGE'] = '1'
    try:
        run_git(['clone', url, tmp], ROOT, token, env=env)
        run_git(['lfs', 'install', '--local'], tmp, token)
        for name in os.listdir(tmp):
            if name in ('.git', '.gitattributes'):
                continue
            path = os.path.join(tmp, name)
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
        for name in os.listdir(out):
            src = os.path.join(out, name)
            dst = os.path.join(tmp, name)
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        run_git(['add', '-A'], tmp, token)
        run_git(['-c', 'user.name=ShuoTTS Release', '-c', 'user.email=shuotts@users.noreply.github.com',
                 'commit', '-m', commit_message], tmp, token)
        run_git(['push', 'origin', 'HEAD:master'], tmp, token)
        print('pushed:', 'https://www.modelscope.cn/studios/' + repo_id)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=OUT_DEFAULT)
    ap.add_argument('--rebuild-wasm', action='store_true')
    ap.add_argument('--upload', action='store_true')
    ap.add_argument('--repo-id', default=DEFAULT_REPO_ID)
    ap.add_argument('--commit-message', default='release(demo): ShuoTTS v3.2.1 static Studio demo (persistent cache)')
    args = ap.parse_args()
    card = os.path.join(ROOT, STUDIO_CARD_REL)
    if not os.path.exists(card):
        raise SystemExit('missing Studio card: ' + card)
    out = hf_space.build(args.out, rebuild_wasm=args.rebuild_wasm)
    shutil.copy2(card, os.path.join(out, 'README.md'))
    validate(out)
    if not args.upload:
        print('dry run: pass --upload to push to ModelScope Studio')
        return
    upload(args.repo_id, out, git_token(), args.commit_message)


if __name__ == '__main__':
    main()
