import csv
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import urlopen
from urllib.error import HTTPError
from urllib.parse import quote
from http.server import ThreadingHTTPServer

from collection_catalog import Builder, Server


class ManualCatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'Netronics').mkdir()
        (self.root / 'Netronics/readme.txt').write_text('existing collection')
        self.ibm = self.root / 'Manuals/IBM'
        for folder in ('Original', 'Converted/pdf', 'Browse'):
            (self.ibm / folder).mkdir(parents=True)
        self.original = 'Original/SC41-0001-00 - Manual #1 & 100%.pdf'
        self.converted = 'Converted/pdf/SC41-0001-00 - Manual.pdf'
        for path in (self.original, self.converted):
            (self.ibm / path).write_bytes(b'%PDF-fixture')
        (self.ibm / 'Original/private.boo').write_text('not a listed PDF')
        self.index = self.ibm / 'Browse/index.csv'
        self.write_index([self.original], [self.converted])
        (self.root / 'collection_catalog.json').write_text(json.dumps({
            'sections':[{'path':'Netronics'}],
            'pdf_previews':False, 'image_thumbnails':False,
        }))

    def write_index(self, original, converted):
        row = {'publication':'SC41-0001-00','title':'Example <book>','year':'1993',
               'description':'Example description','series':'SC41',
               'original_paths':json.dumps(original),'converted_paths':json.dumps(converted)}
        with self.index.open('w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f,fieldnames=row)
            w.writeheader(); w.writerow(row)

    def test_build_existing_and_manual_sections(self):
        b = Builder(self.root)
        result = b.build()
        self.assertEqual(result['files'], 1)
        self.assertEqual(result['manuals'], 1)
        self.assertTrue((b.out/'items/Netronics/readme.txt/index.html').is_file())
        self.assertFalse((b.out/'items/Manuals').exists())
        self.assertIn('manuals/index.html', (b.out/'index.html').read_text())
        manual_page = (b.out/'manuals/index.html').read_text()
        for field in ('series','year','family','format'):
            self.assertIn(f'id="manual-{field}"', manual_page)
        self.assertIn('manual-clear-filters', manual_page)
        index = (b.out/'assets/manuals-index.js').read_text()
        self.assertIn('%231%20%26%20100%25.pdf', index)
        self.assertIn('Example <book>', index)
        self.assertEqual(len(b.manual_files), 2)

    def test_manual_categories_and_customization(self):
        b = Builder(self.root)
        b.build()
        self.assertEqual(b.manuals[0]['series_label'], 'AS/400, iSeries and IBM i')
        self.assertIn('AS/400, iSeries and IBM i', b.manuals[0]['product_families'])
        categories = self.ibm / 'manual_categories.json'
        custom = {'series_labels': {'SC41': 'Custom label'},
                  'product_families': [{'label': 'Example family', 'patterns': ['Example']}]}
        categories.write_text(json.dumps(custom))
        b.build()
        self.assertEqual(b.manuals[0]['series_label'], 'Custom label')
        self.assertEqual(b.manuals[0]['product_families'], ['Example family'])
        self.assertEqual(json.loads(categories.read_text()), custom)

    def test_serve_completed_build_without_rebuilding(self):
        Builder(self.root).build()
        with patch.object(Builder, 'build', side_effect=AssertionError('unexpected rebuild')):
            s = Server(self.root, '127.0.0.1', 0, no_build=True)
        self.assertEqual(len(s.b.manual_files), 2)

    def test_missing_build_state_requires_build(self):
        with self.assertRaises(ValueError):
            Server(self.root, '127.0.0.1', 0, no_build=True)

    def test_missing_index_preserves_existing_behavior(self):
        self.index.unlink()
        b = Builder(self.root)
        self.assertEqual(b.build()['manuals'],0)
        self.assertFalse((b.out/'manuals').exists())

    def test_invalid_index_rejected(self):
        self.write_index(['../outside.pdf'], [])
        with self.assertRaises(ValueError):
            Builder(self.root).build()

    def test_server_manual_pdf_allowlist(self):
        Builder(self.root).build()
        s = Server(self.root, '127.0.0.1', 0, no_build=True)
        httpd = ThreadingHTTPServer(('127.0.0.1',0), s.H)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        base = 'http://127.0.0.1:'+str(httpd.server_port)
        for path in (self.original,self.converted):
            with urlopen(base+'/Manuals/IBM/'+quote(path,safe='/')) as response:
                self.assertEqual(response.read(),b'%PDF-fixture')
        with urlopen(base+'/manuals/') as response:
            self.assertIn(b'IBM Manuals',response.read())
        with self.assertRaises(HTTPError) as ctx:
            urlopen(base+'/Manuals/IBM/Original/private.boo')
        self.assertEqual(ctx.exception.code,404)


if __name__ == '__main__':
    unittest.main()
