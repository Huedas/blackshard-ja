import json
import struct
import unittest
from pathlib import Path
from build import ROOT, make_locres

def parse(blob):
    pos = 17
    def read(fmt):
        nonlocal pos
        result = struct.unpack_from('<'+fmt, blob, pos)
        pos += struct.calcsize('<'+fmt)
        return result[0] if len(result)==1 else result
    def string():
        nonlocal pos
        n = read('i')
        length = n if n >= 0 else -2*n
        value = blob[pos:pos+length].decode('ascii' if n>=0 else 'utf-16le')[:-1]
        pos += length
        return value
    offset=read('q')
    total=read('i')
    keys={}
    for _ in range(read('i')):
        read('i')
        ns=string()
        for _ in range(read('i')):
            read('i')
            k=string()
            read('i')
            keys[ns+':'+k]=read('i')
    assert len(keys)==total and pos==offset
    strings=[]
    for _ in range(read('i')):
        strings.append(string())
        read('i')
    assert pos==len(blob)
    return {key:strings[i] for key,i in keys.items()}

class TestBuild(unittest.TestCase):
    def setUp(self):
        self.meta=json.loads((ROOT/'tools/locres_keys.json').read_text(encoding='utf-8'))
        self.texts=json.loads((ROOT/'translations/ja.json').read_text(encoding='utf-8'))
    def test_baseline(self):
        self.assertEqual(parse(make_locres(self.meta,self.texts)),self.texts)
        self.assertEqual(len(self.texts),971)
    def test_single_edit(self):
        key=':2C1DE4F44B76A90AEACE798E9BF55780'
        edited=self.texts.copy()
        edited[key]='― 起動'
        self.assertEqual(parse(make_locres(self.meta,edited)),edited)
    def test_shared_edit(self):
        groups={}
        for g in self.meta['groups']:
            for e in g['entries']:
                groups.setdefault(e['string_index'],[]).append(g['namespace']+':'+e['key'])
        pair=next(v for v in groups.values() if len(v)>1 and '{' not in self.texts[v[0]])
        edited=self.texts.copy()
        edited[pair[0]]='変更テスト'
        result=parse(make_locres(self.meta,edited))
        self.assertEqual(result,edited)
        self.assertEqual(result[pair[1]],self.texts[pair[1]])
    def test_placeholder_reject(self):
        edited=self.texts.copy()
        key=next(k for k,v in edited.items() if '{Respawn}' in v)
        edited[key]=edited[key].replace('{Respawn}','')
        with self.assertRaises(ValueError):
            make_locres(self.meta,edited)

if __name__=='__main__':
    unittest.main()
