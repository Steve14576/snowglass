"""给外发 OBJ 添加接收方注释指纹；几何行保持逐字节不变。"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import shutil
import sys
from datetime import datetime
from pathlib import Path


def hashes(path: Path):
    source = hashlib.sha256()
    geometry = hashlib.sha256()
    with path.open('rb') as stream:
        for line in stream:
            source.update(line)
            if not line.startswith(b'#'):
                geometry.update(line)
    return source.hexdigest(), geometry.hexdigest()


def geometry_hash(path: Path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for line in stream:
            if not line.startswith(b'#'):
                digest.update(line)
    return digest.hexdigest()


def issue(path: Path, code: str):
    source_sha, geometry_sha = hashes(path)
    header = (
        f'# snowglass-artwork: A1-QWEN35-4B\n'
        f'# snowglass-issue: {code}\n'
        f'# snowglass-issued-at: {datetime.now().isoformat()}\n'
        f'# snowglass-usage: quotation-and-sample-only\n'
        f'# snowglass-note: no resale; no redistribution; no extra production; no subcontracting\n'
        f'# snowglass-source-sha256: {source_sha}\n'
        f'# snowglass-geometry-sha256: {geometry_sha}\n'
    ).encode('ascii')
    footer = f'# snowglass-issue-end: {code}\n'.encode('ascii')
    temporary = path.with_name(path.name + '.watermark.part')
    if temporary.exists():
        raise FileExistsError(f'临时文件已存在，未覆盖：{temporary}')
    with path.open('rb') as source, temporary.open('xb') as target:
        source.seek(-1, 2)
        needs_break = source.read(1) != b'\n'
        source.seek(0)
        target.write(header)
        shutil.copyfileobj(source, target, 1024 * 1024)
        if needs_break:
            target.write(b'\n')
        target.write(footer)
    if geometry_hash(temporary) != geometry_sha:
        raise ValueError('水印前后几何数据哈希不一致；未替换原文件')
    temporary.replace(path)
    issued_sha, _ = hashes(path)
    return {'file': str(path), 'issue': code, 'source_sha256': source_sha,
            'geometry_sha256': geometry_sha, 'issued_sha256': issued_sha, 'bytes': path.stat().st_size}


def owner_commitment(path: Path, repository=None):
    if repository is not None and (not repository.startswith('https://github.com/') or any(c.isspace() for c in repository) or len(repository) > 200):
        raise ValueError('GitHub 仓库地址无效')
    version = 2 if repository else 1
    field = 'snowglass-owner-commitment' + ('-v2' if version == 2 else '')
    headers = {}
    with path.open('rb') as stream:
        for index, line in enumerate(stream):
            if index >= 64 or not line.startswith(b'#'):
                break
            key, separator, value = line[1:].strip().partition(b': ')
            if separator:
                headers[key.decode('ascii')] = value.decode('ascii')
    if field in headers:
        raise ValueError(f'这份 OBJ 已有 v{version} 作者承诺值，不重复覆盖')
    code = headers['snowglass-issue']
    master_sha = headers['snowglass-source-sha256']
    geometry_sha = headers['snowglass-geometry-sha256']
    if geometry_hash(path) != geometry_sha:
        raise ValueError('当前 OBJ 几何哈希与水印记录不一致')
    root = Path(__file__).resolve().parent.parent
    suffix = '.owner-proof.json' if version == 1 else '.owner-proof-v2.json'
    proof_path = root / 'out/exports/_private_proofs' / (code + suffix)
    proof_path.parent.mkdir(parents=True, exist_ok=True)
    proof_part = proof_path.with_name(proof_path.name + '.part')
    temporary = path.with_name(path.name + f'.commitment-v{version}.part')
    if proof_path.exists() or proof_part.exists() or temporary.exists():
        raise FileExistsError('证明或临时文件已存在，未覆盖')
    secret = secrets.token_bytes(32)
    message = (f'snowglass-owner-v2|{repository}|{code}|{master_sha}' if version == 2
               else f'snowglass|A1|{code}|{master_sha}')
    commitment = hmac.new(secret, message.encode('ascii'), hashlib.sha256).hexdigest()
    proof = {'kind': f'snowglass.owner-commitment.v{version}', 'private_keep_secret': True,
             'algorithm': 'HMAC-SHA256', 'secret_hex': secret.hex(), 'message': message,
             'commitment': commitment, 'issue': code, 'master_sha256': master_sha,
             'geometry_sha256': geometry_sha, 'created_at': datetime.now().isoformat(), 'obj_file': path.name}
    if repository:
        proof['repository'] = repository
    proof_part.write_text(json.dumps(proof, ensure_ascii=False, indent=2), encoding='utf-8')
    algorithm_field = 'snowglass-owner-algorithm' + ('-v2' if version == 2 else '')
    block = f'# {field}: {commitment}\n# {algorithm_field}: HMAC-SHA256\n'.encode('ascii')
    with path.open('rb') as source, temporary.open('xb') as target:
        target.write(block)
        shutil.copyfileobj(source, target, 1024 * 1024)
    if geometry_hash(temporary) != geometry_sha:
        raise ValueError('承诺值写入前后几何数据哈希不一致；未替换原文件')
    temporary.replace(path)
    issued_sha, _ = hashes(path)
    proof['issued_sha256'] = issued_sha
    proof_part.write_text(json.dumps(proof, ensure_ascii=False, indent=2), encoding='utf-8')
    proof_part.replace(proof_path)
    return {'file': str(path), 'version': version, 'issue': code, 'commitment': commitment,
            'geometry_sha256': geometry_sha, 'issued_sha256': issued_sha,
            'private_proof': str(proof_path), 'warning': '私密证明含随机秘密，不得外发'}


def verify_commitment(path: Path, proof_path: Path, master=None):
    proof = json.loads(proof_path.read_text(encoding='utf-8'))
    version = 2 if proof['kind'].endswith('.v2') else 1
    field = 'snowglass-owner-commitment' + ('-v2' if version == 2 else '')
    headers = {}
    with path.open('rb') as stream:
        for index, line in enumerate(stream):
            if index >= 64 or not line.startswith(b'#'):
                break
            key, separator, value = line[1:].strip().partition(b': ')
            if separator:
                headers[key.decode('ascii')] = value.decode('ascii')
    expected = hmac.new(bytes.fromhex(proof['secret_hex']), proof['message'].encode('ascii'), hashlib.sha256).hexdigest()
    repository = proof.get('repository')
    repository_visible = False
    if repository:
        with path.open('rb') as stream:
            repository_visible = any(repository.encode('ascii') in line for line in stream)
    checks = {'hmac_matches_proof': hmac.compare_digest(expected, proof['commitment']),
              'obj_commitment_matches': hmac.compare_digest(headers.get(field, ''), proof['commitment']),
              'geometry_matches': geometry_hash(path) == proof['geometry_sha256'],
              'issued_file_matches': hashes(path)[0] == proof['issued_sha256'],
              'master_reference_in_message': proof['master_sha256'] in proof['message'],
              'repository_in_private_message': not repository or repository in proof['message'],
              'repository_absent_from_obj': not repository_visible}
    if master is not None:
        checks['actual_master_file_matches'] = hashes(master)[0] == proof['master_sha256']
    if not all(checks.values()):
        raise ValueError('承诺核验失败：'+json.dumps(checks))
    return {'issue': proof['issue'], 'version': version, 'commitment': proof['commitment'], 'checks': checks}


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--commit':
        result = owner_commitment(Path(sys.argv[2]).resolve())
    elif len(sys.argv) == 4 and sys.argv[1] == '--commit-repo':
        result = owner_commitment(Path(sys.argv[2]).resolve(), sys.argv[3])
    elif len(sys.argv) in (4, 5) and sys.argv[1] == '--verify':
        result = verify_commitment(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve(),
                                   Path(sys.argv[4]).resolve() if len(sys.argv) == 5 else None)
    elif len(sys.argv) == 3:
        result = issue(Path(sys.argv[1]).resolve(), sys.argv[2])
    else:
        raise SystemExit('用法：watermark_obj.py <文件.obj> <发行编号>；--commit <文件>；--commit-repo <文件> <GitHub地址>；或 --verify <OBJ> <证明JSON> [母版OBJ]')
    print(json.dumps(result, ensure_ascii=False, indent=2))
