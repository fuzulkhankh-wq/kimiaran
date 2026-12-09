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


    def test_units_multitest_and_multiselect_filters(self):
        # ۱) مدیر واحد سازمانی جدید می‌سازد
        units = self.admin.get('/api/units').get_json()['items']
        keys = {x['key'] for x in units}
        self.assertTrue({'qc', 'rd', 'se'}.issubset(keys))
        units.append({'key': 'lab2', 'name': 'آزمایشگاه دوم', 'base': 'qc'})
        r = self.admin.put('/api/units', json={'items': units}, headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertIn('lab2', {x['key'] for x in r.get_json()['items']})

        # ۲) مشتری با واحد جدید ثبت‌نام می‌کند و واحدش خودکار در پروفایل است
        r = self.admin.post('/api/register', json={
            'u': 'lab2cust', 'name': 'شرکت آزمایشگاه دوم', 'email': 'lab2@example.com',
            'unit': 'lab2', 'p': 'Password123'})
        self.assertEqual(r.status_code, 200, r.get_json())
        cust = self.app.test_client()
        cust_csrf = self.login(cust, 'lab2cust', 'Password123')
        me = cust.get('/api/me').get_json()['user']
        self.assertEqual(me['unit'], 'lab2')
        self.assertEqual(me['unitName'], 'آزمایشگاه دوم')

        # ۳) مدیر آزمون جدید تعریف می‌کند و مشتری آن را در کاتالوگ می‌بیند
        cat = self.admin.get('/api/catalog').get_json()['items']
        cat.append({'n': 'آزمون جدید مدیر', 'std': 'ISO 999', 'unit': 'mm', 'params': ['a'],
                    'env': '20C', 'cost': 500, 'iso': True, 'sci': 'New test', 'abbr': 'NEW',
                    'unc': '±0.1', 'range': '1–5', 'formula': 'a'})
        r = self.admin.put('/api/catalog', json={'items': cat}, headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertIn('آزمون جدید مدیر',
                      [x['n'] for x in cust.get('/api/catalog').get_json()['items']])

        # ۴) ثبت چند آزمون: هر آزمون یک رکورد جدا با شماره درخواست مشترک
        r = cust.post('/api/requests', json={
            'st': 'sup', 'kind': 'محصولات', 'salon': 'سالن ۱', 'grade': 'A', 'batch': 'ML-77',
            'ns': '2', 'prio': 'عادی', 'tests': ['رئومتری', 'کشش', 'آزمون جدید مدیر']},
            headers=self.h(cust_csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        ids = r.get_json()['ids']
        self.assertEqual(len(ids), 3)
        self.assertEqual(r.get_json()['id'], ids[0])
        rows = [cust.get(f'/api/requests/{i}').get_json()['request'] for i in ids]
        self.assertEqual([x['test'] for x in rows], ['رئومتری', 'کشش', 'آزمون جدید مدیر'])
        self.assertEqual({x['sys_no'] for x in rows}.__len__(), 1)
        self.assertTrue(rows[0]['sys_no'].startswith('LAB2-'))
        self.assertRegex(rows[0]['sys_no'], r'^LAB2-\d{4}-0001$')
        self.assertEqual([x['sys_line'] for x in rows], [1, 2, 3])
        self.assertEqual({x['sys_count'] for x in rows}, {3})
        self.assertEqual(rows[0]['customer'], 'شرکت آزمایشگاه دوم')
        self.assertEqual(rows[0]['unit'], 'آزمایشگاه دوم')
        self.assertEqual(server.sys_no_text(rows[1]), rows[1]['sys_no'] + '-2')
        # شماره درخواست برای ثبت بعدی همان واحد افزایش می‌یابد
        r2 = cust.post('/api/requests', json={
            'st': 'draft', 'batch': 'ML-78', 'tests': ['کشش']}, headers=self.h(cust_csrf))
        d2 = cust.get(f"/api/requests/{r2.get_json()['id']}").get_json()['request']
        self.assertRegex(d2['sys_no'], r'^LAB2-\d{4}-0002$')

        # ۵) فیلترهای چندانتخابی آزمون/اولویت/وضعیت
        q = cust.get('/api/requests?test=رئومتری,کشش&per=100').get_json()
        self.assertEqual(q['total'], 3)  # دو ردیف این ثبت + یک درخواست بعدی (کشش)
        self.assertTrue({x['test'] for x in q['items']}.issubset({'رئومتری', 'کشش'}))
        q = cust.get('/api/requests?priority=عادی,فوری&per=100').get_json()
        self.assertEqual(q['total'], 4)
        q = cust.get('/api/requests?status=sup,draft&per=100').get_json()
        self.assertEqual(q['total'], 4)

        # ۶) واحد دارای کاربر قابل حذف نیست
        r = self.admin.put('/api/units', json={'items': [x for x in units if x['key'] != 'lab2']},
                           headers=self.h(self.csrf))
        self.assertEqual(r.status_code, 400)

        # ۷) جستجوی سراسری نام آزمون جدید
        self.assertEqual(cust.get('/api/requests?q=آزمون جدید مدیر').get_json()['total'], 1)

        # ۸) جستجو/فیلتر بر اساس نام مشتری و واحد سازمانی مشتری (کارتابل ارجاع‌شونده)
        self.assertTrue(all(x['unit_key'] == 'lab2' for x in rows))
        self.assertEqual(
            self.admin.get('/api/requests?customer=آزمایشگاه دوم&per=100').get_json()['total'], 4)
        self.assertEqual(
            self.admin.get('/api/requests?customer=LAB2CUST&per=100').get_json()['total'], 0)
        self.assertEqual(
            cust.get('/api/requests?customer=شرکت آزمایشگاه&per=100').get_json()['total'], 4)
        self.assertEqual(
            cust.get('/api/requests?customer=نام نادرست&per=100').get_json()['total'], 0)
        self.assertEqual(
            self.admin.get('/api/requests?unit=lab2&per=100').get_json()['total'], 4)
        self.assertEqual(
            self.admin.get('/api/requests?unit=qc&per=100').get_json()['total'], 0)
        self.assertEqual(
            self.admin.get('/api/requests?unit=qc,lab2&per=100').get_json()['total'], 4)

    def test_se_customer_gets_automatic_number_without_manual_req_no(self):
        # مشتری مهندسی فروش نباید برای ثبت درخواست، شماره درخواست دستی وارد کند
        r = self.admin.post('/api/register', json={
            'u': 'se_cust', 'name': 'شرکت مهندسی فروش', 'email': 'se@example.com',
            'unit': 'se', 'p': 'Password123'})
        self.assertEqual(r.status_code, 200, r.get_json())
        c = self.app.test_client()
        csrf = self.login(c, 'se_cust', 'Password123')
        r = c.post('/api/requests', json={
            'st': 'sup', 'batch': 'SE-1', 'tests': ['کشش'], 'prio': 'عادی'},
            headers=self.h(csrf))
        self.assertEqual(r.status_code, 200, r.get_json())
        rid = r.get_json()['id']
        d = c.get(f'/api/requests/{rid}').get_json()['request']
        self.assertEqual(d['req_no'], '')
        self.assertRegex(d['sys_no'], r'^SE-\d{4}-0001$')
        self.assertEqual(d['unit'], 'مهندسی فروش')
        # همان شماره در فهرست درخواست‌های مشتری و کارتابل سرپرست دیده می‌شود
        mine = [x for x in c.get('/api/requests?per=100').get_json()['items'] if x['id'] == rid][0]
        inbox = [x for x in self.admin.get('/api/requests?status=sup&per=100').get_json()['items']
                 if x['id'] == rid][0]
        self.assertEqual(mine['sys_no'], d['sys_no'])
        self.assertEqual(inbox['sys_no'], d['sys_no'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
