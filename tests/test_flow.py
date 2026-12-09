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
        # پایگاه‌داده تازه برای هر تست تا تست‌ها مستقل بمانند
        if os.path.exists(server.DB_PATH):
            os.remove(server.DB_PATH)
        server.init()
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
            {'n': 'آزمون تست', 'std': 'ISO 1', 'unit': 'x', 'params': ['a', 'b'], 'env': '20C',
             'cost': 1000, 'iso': True, 'sci': 'Sci name', 'abbr': 'TST', 'unc': '±1',
             'range': '1–10', 'formula': '(a+b)/2'}]},
            headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        cat = self.admin.get('/api/catalog').get_json()['items'][0]
        self.assertEqual(cat['n'], 'آزمون تست')
        self.assertEqual(cat['abbr'], 'TST')
        self.assertEqual(cat['formula'], '(a+b)/2')

    def test_edit_result_and_repeat(self):
        off, off_csrf = self.add_user('officer2', 'مسئول دو', 'off')
        an, an_csrf = self.add_user('analyst2', 'کارشناس دو', 'an')
        self.admin.post('/api/register', json={
            'u': 'qc3', 'name': 'شرکت سوم', 'email': 'qc3@example.com', 'role': 'qc', 'p': 'Password123'})
        cust = self.app.test_client()
        cust_csrf = self.login(cust, 'qc3', 'Password123')

        r = cust.post('/api/requests', json={
            'st': 'sup', 'kind': 'مواد اولیه', 'material': 'رزین', 'batch': 'M-9',
            'test': 'کشش', 'ns': '2', 'prio': 'عادی'}, headers=self.h(cust_csrf))
        rid = r.get_json()['id']
        # notification to supervisor and officer on creation
        self.assertTrue(any('درخواست جدید #%d' % rid in (n['text'] or '')
                            for n in self.admin.get('/api/notifications').get_json()['items']))

        # supervisor edits full request while in sup
        r = self.admin.put(f'/api/requests/{rid}', json={
            'to': 'sup', 'fields': {'note': 'ویرایش سرپرست', 'cond': 'خشک', 'snote': 'بررسی شد'},
            'note': 'ویرایش'}, headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        d = self.admin.get(f'/api/requests/{rid}').get_json()['request']
        self.assertEqual(d['st'], 'sup')
        self.assertEqual(d['note'], 'ویرایش سرپرست')

        # flow to supR with formula result
        self.admin.put(f'/api/requests/{rid}', json={'to': 'off', 'fields': {}, 'note': 'ارجاع'},
                       headers=self.h(self.csrf))
        off.put(f'/api/requests/{rid}', json={'to': 'an', 'fields': {'analyst': 'کارشناس دو', 'delivery': 'تایید'},
                                              'note': 'ارجاع'}, headers=self.h(off_csrf))
        an.put(f'/api/requests/{rid}', json={'to': 'offR', 'fields': {'res': {
            'final': 999, 'env': '23C', 'anote': 'یادداشت کارشناس',
            'params': [{'n': 'T1', 'v': 10}, {'n': 'T2', 'v': 20}, {'n': 'T3', 'v': 60}]}},
            'note': 'نتیجه'}, headers=self.h(an_csrf))
        d = self.admin.get(f'/api/requests/{rid}').get_json()['request']
        self.assertAlmostEqual(d['res']['final'], 30.0, places=3)
        self.assertEqual(d['res']['anote'], 'یادداشت کارشناس')

        # officer edits one parameter; final recalculated and anote kept
        off.put(f'/api/requests/{rid}', json={'to': 'supR', 'fields': {'res': {
            'final': 1, 'env': '24C', 'anote': 'اصلاح مسئول',
            'params': [{'n': 'T1', 'v': 10}, {'n': 'T2', 'v': 20}, {'n': 'T3', 'v': 30}]}},
            'note': 'تایید'}, headers=self.h(off_csrf))
        d = self.admin.get(f'/api/requests/{rid}').get_json()['request']
        self.assertEqual(d['st'], 'supR')
        self.assertAlmostEqual(d['res']['final'], 20.0, places=3)
        self.assertEqual(d['res']['anote'], 'اصلاح مسئول')

        # supervisor edits one parameter at final approval
        self.admin.put(f'/api/requests/{rid}', json={'to': 'cust', 'fields': {'res': {
            'final': 1, 'env': '25C', 'anote': 'اصلاح سرپرست',
            'params': [{'n': 'T1', 'v': 20}, {'n': 'T2', 'v': 20}, {'n': 'T3', 'v': 20}]}},
            'note': 'تایید نهایی'}, headers=self.h(self.csrf))
        d = cust.get(f'/api/requests/{rid}').get_json()['request']
        self.assertEqual(d['st'], 'cust')
        self.assertAlmostEqual(d['res']['final'], 20.0, places=3)
        self.assertEqual(d['res']['anote'], 'اصلاح سرپرست')

        # customer rejects -> repeat with urgent priority, back to supervisor
        r = cust.put(f'/api/requests/{rid}', json={'to': 'sup', 'fields': {}, 'note': 'نتیجه اشتباه'},
                     headers=self.h(cust_csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        d = cust.get(f'/api/requests/{rid}').get_json()['request']
        self.assertEqual(d['st'], 'sup')
        self.assertTrue(d.get('repeat'))
        self.assertEqual(d['prio'], 'فوری')
        self.assertIsNone(d.get('res'))
        # repeat request appears first in supervisor inbox
        first = self.admin.get('/api/requests?status=sup').get_json()['items'][0]
        self.assertEqual(first['id'], rid)

        # invoices: only external customers, archived automatically
        r = self.admin.post('/api/requests', json={
            'ext': 'مشتری خارجی', 'batch': 'EX-7', 'test': 'کشش', 'amount': '250000'},
            headers=self.h(self.csrf))
        ext_id = r.get_json()['id']
        inv = [i for i in self.admin.get('/api/invoices').get_json()['items'] if i['request_id'] == ext_id]
        self.assertTrue(inv and inv[0]['archived'])
        r = self.admin.post('/api/invoices', json={'request_id': rid, 'amount': 1000},
                            headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 400)

    def test_roles_and_permission_overrides(self):
        # حساب پیش‌فرض مدیر کل با همه دسترسی‌ها
        me = self.admin.get('/api/me').get_json()
        self.assertEqual(me['user']['role'], 'adm')
        self.assertEqual(me['user']['base'], 'adm')
        self.assertTrue(me['user']['perms']['users.manage'])
        self.assertTrue(me['user']['perms']['roles.manage'])
        self.assertIn('adm', me['roles'])

        # ساخت نقش سفارشی از پایه QC و دسترسی مشاهده همه درخواست‌ها
        r = self.admin.post('/api/roles', json={
            'key': 'qc_lead', 'name': 'سرپرست QC', 'base': 'qc',
            'perms': {'request.view_all': True}}, headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())

        lead, lead_csrf = self.add_user('lead1', 'سرپرست کیو سی', 'qc_lead')
        me = lead.get('/api/me').get_json()
        self.assertEqual(me['user']['base'], 'qc')
        self.assertTrue(me['user']['perms']['request.view_all'])
        self.assertTrue(me['user']['perms']['request.create'])
        self.assertFalse(me['user']['perms']['users.manage'])
        self.assertIn('qc_lead', me['roles'])

        # نقش سفارشی بدون دسترسی مدیریت نباید کاربران/نقش‌ها را ببیند
        self.assertEqual(lead.get('/api/users').status_code, 403)
        self.assertEqual(lead.get('/api/roles').status_code, 403)

        # دسترسی اختصاصی برای یک کاربر
        r = self.admin.put('/api/users/lead1', json={
            'perms': {'messages.internal': True}}, headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        me = lead.get('/api/me').get_json()
        self.assertTrue(me['user']['perms']['messages.internal'])
        self.assertTrue(me['user']['overrides']['messages.internal'])

        # نقش‌های پیش‌فرض حذف نمی‌شوند
        self.assertEqual(self.admin.delete('/api/roles/sup',
                                           headers=self.h(self.csrf)).status_code, 400)
        # نقش بدون کاربر قابل حذف است
        self.admin.post('/api/roles', json={
            'key': 'temp', 'name': 'موقت', 'base': 'qc'}, headers=self.h(self.csrf))
        self.assertEqual(self.admin.delete('/api/roles/temp',
                                           headers=self.h(self.csrf)).status_code, 200)

        # تغییر نام کاربری توسط خود کاربر و حفظ ورود
        r = lead.put('/api/profile', json={
            'name': 'سرپرست کیو سی', 'u': 'lead_qc', 'old': 'Password123X'},
            headers=self.h(lead_csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(r.get_json()['user']['u'], 'lead_qc')
        self.assertEqual(lead.get('/api/me').get_json()['user']['u'], 'lead_qc')
        # ورود با نام کاربری جدید
        c = self.app.test_client()
        self.login(c, 'lead_qc', 'Password123X')


if __name__ == '__main__':
    unittest.main(verbosity=2)
