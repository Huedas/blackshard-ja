"""Build a BLACKSHARD Japanese patch ZIP using a locally owned original PAK."""
import argparse
import collections
import hashlib
import json
import re
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ORIGINAL_SHA256 = 'bfdd9fb7b0d55bc73c26b1bd0b29ad3985be7aec611b8d101626b7a2cfe43ca6'
BASELINE_SHA256 = '9e19cdef102d021d773f7099c31d17d9a8db4ef32c3d76d15fe7675de41aac3b'
CUT = 18570222
PACK_MAGIC = bytes.fromhex('e1126f5a')

def sha1(data):
    return hashlib.sha1(data).digest()

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def pack(fmt, *args):
    return struct.pack('<' + fmt, *args)

def fstring(text):
    if '\0' in text:
        raise ValueError('NUL in translation')
    if text.isascii():
        raw = text.encode('ascii') + b'\0'
        return pack('i', len(raw)) + raw
    raw = (text + '\0').encode('utf-16le')
    return pack('i', -len(raw)//2) + raw

def unique_pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError('Duplicate JSON key: ' + k)
        out[k] = v
    return out

def make_locres(meta, texts, allow_placeholder_change=False):
    records = []
    for g in meta['groups']:
        for e in g['entries']:
            key = g['namespace'] + ':' + e['key']
            records.append((key, e))
    expected = {key for key, _ in records}
    if len(expected) != len(records) or expected != set(texts):
        raise ValueError('Translation keys changed: missing=%s, extra=%s' %
                         (sorted(expected - set(texts)), sorted(set(texts) - expected)))
    # Preserve existing string order; split shared strings when one key is edited.
    values = {}
    refs = collections.Counter()
    indices = {}
    for key, e in sorted(records, key=lambda r: r[1]['string_index']):
        text = texts[key]
        if not isinstance(text, str) or not text:
            raise ValueError('Empty/non-text translation: ' + key)
        tokens = re.findall(r'\{[^{}]+\}', text)
        if tokens != e['placeholders']:
            msg = 'Placeholder changed: ' + key
            if not allow_placeholder_change:
                raise ValueError(msg + ' (use --allow-placeholder-change only intentionally)')
            print('WARNING:', msg, file=sys.stderr)
        token = (e['string_index'], text)
        idx = values.setdefault(token, len(values))
        indices[key] = idx
        refs[idx] += 1
    body = bytearray(pack('ii', len(records), len(meta['groups'])))
    for g in meta['groups']:
        body += pack('i', g['hash']) + fstring(g['namespace']) + pack('i', len(g['entries']))
        for e in g['entries']:
            key = g['namespace'] + ':' + e['key']
            body += pack('i', e['hash']) + fstring(e['key']) + pack('ii', e['crc'], indices[key])
    body_start = 25 + len(body)
    table = bytearray(pack('i', len(values)))
    for (_, text), idx in values.items():
        table += fstring(text) + pack('i', refs[idx])
    return bytes.fromhex(meta['magic']) + pack('Bq', meta['version'], body_start) + body + table

def payload(data):
    return pack('QQQI', 0, len(data), len(data), 0) + sha1(data) + pack('BI', 0, 0) + data

def make_tail(original, locres):
    if sha256(original) != ORIGINAL_SHA256:
        raise ValueError('Unsupported original PAK SHA256. Use the unmodified supported PAK or .original.bak.')
    f = original.rfind(PACK_MAGIC)
    version, offset, size = struct.unpack_from('<IQQ', original, f+4)
    if version != 11 or offset != CUT or sha1(original[offset:offset+size]) != original[f+24:f+44]:
        raise ValueError('Unexpected PAK layout.')
    tail = bytearray()
    positions = []
    for _ in range(2):
        tail.extend(b'\0' * (-(offset+len(tail)) % 2048))
        positions.append(offset+len(tail))
        tail.extend(payload(locres))
    delta = len(tail)
    main = bytearray(original[offset:offset+size])
    # Exact-build encoded entry offsets for Game/en and Game/fr, respectively.
    for entry, pos in zip((3284, 3308), positions):
        main[110+entry:110+entry+12] = pack('III', 0xe0000000, pos, len(locres))
    for desc in (30, 70):
        suboffset = struct.unpack_from('<Q', main, desc)[0]
        struct.pack_into('<Q', main, desc, suboffset+delta)
    footer = bytearray(original[f-17:])
    struct.pack_into('<Q', footer, 25, offset+delta)
    footer[41:61] = sha1(main)
    return bytes(tail + main + original[offset+size:f-17] + footer)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('original', type=Path, help='Original BLACKSHARD-Windows.pak (or .original.bak)')
    ap.add_argument('--translations', type=Path, default=ROOT/'translations/ja.json')
    ap.add_argument('--output', type=Path, default=ROOT/'dist/BLACKSHARD_JP_Patch.zip')
    ap.add_argument('--allow-placeholder-change', action='store_true')
    args = ap.parse_args()
    meta = json.loads((ROOT/'tools/locres_keys.json').read_text(encoding='utf-8'))
    texts = json.loads(args.translations.read_text(encoding='utf-8-sig'), object_pairs_hook=unique_pairs)
    original = args.original.read_bytes()
    locres = make_locres(meta, texts, args.allow_placeholder_change)
    tail = make_tail(original, locres)
    patched_hash = sha256(original[:CUT]+tail)
    installer = (ROOT/'tools/Install.ps1').read_text(encoding='utf-8').replace('@@PATCH_SHA256@@', patched_hash.upper())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('patchdata.bin', tail)
        z.writestr('Install.ps1', installer)
        for file in ('Install.cmd', 'Restore.cmd'):
            z.write(ROOT/'tools'/file, file)
        z.write(ROOT/'tools/INSTALL.txt', 'README.txt')
    with zipfile.ZipFile(args.output) as z:
        if z.testzip() is not None:
            raise IOError('ZIP verification failed.')
    print('Translations:', len(texts))
    print('Patched SHA256:', patched_hash)
    print('Matches tested v0.2.1:', patched_hash == BASELINE_SHA256)
    print('Created:', args.output)

if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError) as e:
        sys.exit('ERROR: ' + str(e))
