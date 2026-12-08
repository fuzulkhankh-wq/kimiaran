import io
import os
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix='kimiaran-test-')
os.environ['DB_PATH'] = os.path.join(TMP, 'test.db')
os.environ['UPLOAD_DIR'] = os.path.join(TMP, 'uploads')
os.environ['ADMIN_PASSWORD'] = 'AdminPass123'
os.environ['SECRET_KEY'] = 'test-secret-key'
os.environ['BASE_URL'] = 'http://localhost'

import server  # noqa: E402


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.app = server.app
        self.app.config['TESTING'] = True
        self.admin = self.app.test_client()
        self.csrf = self.login(self.admin, 'admin', 'AdminPass123')
        r = self.admin.post('/api/password', json={'old': 'AdminPass123', 'new': 'AdminPass456'},
                            headers={'X-CSRF-Token': self.csrf})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.csrf = self.login(self.admin, 'admin', 'AdminPass456')

    def login(self, client, u, p):
        r = client.post('/api/login', json={'u': u, 'p': p})
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()['csrf']

    def h(self, csrf):
        return {'X-CSRF-Token': csrf}

    def add_user(self, u, name, role, p='Password123'):
        r = self.admin.post('/api/users', json={'u': u, 'name': name, 'email': u + '@example.com', 'role': role, 'p': p},
                            headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        c = self.app.test_client()
        csrf = self.login(c, u, p)
        r = c.post('/api/password', json={'old': p, 'new': p + 'X'}, headers={'X-CSRF-Token': csrf})
        self.assertEqual(r.status_code, 200, r.get_json())
        return c, self.login(c, u, p + 'X')

    def test_full_workflow(self):
        off, off_csrf = self.add_user('officer1', 'مسئول یک', 'off')
        an, an_csrf = self.add_user('analyst1', 'کارشناس یک', 'an')

        # customer self-register
        r = self.admin.post('/api/register', json={
            'u': 'qc1', 'name': 'شرکت نمونه', 'email': 'qc1@example.com', 'role': 'qc', 'p': 'Password123'})
        self.assertEqual(r.status_code, 200, r.get_json())
        cust = self.app.test_client()
        cust_csrf = self.login(cust, 'qc1', 'Password123')

        r = cust.post('/api/requests', json={
            'st': 'sup', 'kind': 'محصولات', 'batch': 'B-1001', 'test': 'رئومتری',
            'ns': '2', 'prio': 'عادی', 'note': 'نمونه تست'}, headers=self.h(cust_csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        rid = r.get_json()['id']

        # supervisor sees it
        items = self.admin.get('/api/requests?status=sup').get_json()['items']
        self.assertTrue(any(x['id'] == rid for x in items))

        # refer to officer
        r = self.admin.put(f'/api/requests/{rid}', json={
            'to': 'off', 'fields': {'prio': 'فوری', 'snote': 'لطفاً سریع'}, 'note': 'ارجاع'},
            headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())

        # officer assigns analyst
        r = off.put(f'/api/requests/{rid}', json={
            'to': 'an', 'fields': {'delivery': 'تایید', 'analyst': 'کارشناس یک', 'onote': 'نمونه سالم'},
            'note': 'ارجاع به کارشناس'}, headers=self.h(off_csrf))
        self.assertEqual(r.status_code, 200, r.get_json())

        # analyst result
        detail = an.get(f'/api/requests/{rid}').get_json()
        self.assertEqual(detail['request']['st'], 'an')
        r = an.put(f'/api/requests/{rid}', json={
            'to': 'offR', 'fields': {'res': {'final': 12.5, 'env': '23C', 'params': [
                {'n': 'F.T', 'v': 10}, {'n': 'S.T', 'v': 15}]}}, 'note': 'نتیجه آماده'},
            headers=self.h(an_csrf))
        self.assertEqual(r.status_code, 200, r.get_json())

        # officer approve
        r = off.put(f'/api/requests/{rid}', json={'to': 'supR', 'note': 'تایید'},
                    headers=self.h(off_csrf))
        self.assertEqual(r.status_code, 200, r.get_json())

        # supervisor approve
        r = self.admin.put(f'/api/requests/{rid}', json={'to': 'cust', 'note': 'تایید نهایی'},
                           headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())

        # customer sees and approves
        d = cust.get(f'/api/requests/{rid}').get_json()
        self.assertEqual(d['request']['st'], 'cust')
        self.assertEqual(d['request']['res']['final'], 12.5)
        r = cust.put(f'/api/requests/{rid}', json={'to': 'done', 'note': 'تایید مشتری'},
                     headers=self.h(cust_csrf))
        self.assertEqual(r.status_code, 200, r.get_json())

        d = cust.get(f'/api/requests/{rid}').get_json()
        self.assertEqual(d['request']['st'], 'done')
        self.assertGreaterEqual(len(d['events']), 7)

        # search by batch and by result text
        self.assertEqual(cust.get('/api/requests?q=B-1001').get_json()['total'], 1)
        self.assertEqual(cust.get('/api/requests?q=12.5').get_json()['total'], 1)

        # xlsx export
        r = cust.get('/api/export.xlsx?q=B-1001')
        self.assertEqual(r.status_code, 200)
        self.assertIn('spreadsheetml', r.headers.get('Content-Type', ''))
        self.assertTrue(len(r.data) > 1000)

        # attachment upload / download
        r = cust.post(f'/api/requests/{rid}/files', data={
            'file': (io.BytesIO(b'hello result'), 'result.txt')},
            headers=self.h(cust_csrf), content_type='multipart/form-data')
        self.assertEqual(r.status_code, 200, r.get_json())
        files = cust.get(f'/api/requests/{rid}').get_json()['files']
        self.assertEqual(len(files), 1)
        r = cust.get(f'/api/files/{files[0]["id"]}')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data, b'hello result')

        # conversation + internal note
        r = cust.post(f'/api/requests/{rid}/messages', json={'text': 'سلام، نتیجه را دیدم'},
                      headers=self.h(cust_csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        r = self.admin.post(f'/api/requests/{rid}/messages', json={'text': 'یادداشت داخلی', 'internal': True},
                            headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        cmsgs = cust.get(f'/api/requests/{rid}').get_json()['messages']
        self.assertFalse(any(m['internal'] for m in cmsgs), cmsgs)
        amsgs = self.admin.get(f'/api/requests/{rid}').get_json()['messages']
        self.assertTrue(any(m['internal'] for m in amsgs))

        # external customer invoice
        r = self.admin.post('/api/requests', json={
            'ext': 'شرکت خارجی', 'batch': 'EXT-1', 'test': 'سختی', 'amount': '1500000', 'note': 'خارجی'},
            headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        ext_id = r.get_json()['id']
        inv = self.admin.get('/api/invoices').get_json()['items']
        self.assertTrue(any(i['request_id'] == ext_id for i in inv))
        iid = [i for i in inv if i['request_id'] == ext_id][0]['id']
        r = self.admin.put(f'/api/invoices/{iid}', json={'status': 'paid'}, headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())

        # access isolation
        self.admin.post('/api/register', json={
            'u': 'qc2', 'name': 'شرکت دوم', 'email': 'qc2@example.com', 'role': 'qc', 'p': 'Password123'})
        other = self.app.test_client()
        other_csrf = self.login(other, 'qc2', 'Password123')
        self.assertEqual(other.get(f'/api/requests/{rid}').status_code, 403)
        self.assertEqual(other.get(f'/api/files/{files[0]["id"]}').status_code, 403)
        self.assertEqual(other.get('/api/export.xlsx').status_code, 200)
        self.assertEqual(len(other.get('/api/requests').get_json()['items']), 0)

        # customer cannot perform supervisor transition
        r = other.put(f'/api/requests/{ext_id}', json={'to': 'supR'}, headers=self.h(other_csrf))
        self.assertEqual(r.status_code, 403)

        # supervisor catalog edit
        r = self.admin.put('/api/catalog', json={'items': [
            {'n': 'آزمون تست', 'std': 'ISO 1', 'unit': 'x', 'params': ['a', 'b'], 'env': '20C', 'cost': 1000, 'iso': True}]},
            headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(self.admin.get('/api/catalog').get_json()['items'][0]['n'], 'آزمون تست')


if __name__ == '__main__':
    unittest.main(verbosity=2)
