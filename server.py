"""
سامانه آزمایشگاه کیمیاآران
Flask + SQLite — نسخه کامل با گردش کار، جستجو، پیوست، گفتگو، اعلان، صورتحساب و گزارش چاپی.
"""
import os
import sys
import re
import json
import math
import hmac
import sqlite3
import smtplib
import secrets
import time
import threading
import csv
import io
import uuid
import html
import mimetypes
from email.message import EmailMessage
from datetime import datetime, timedelta, timezone
from flask import Flask, request, jsonify, session, g, send_file, Response
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.exceptions import HTTPException

BASE = os.path.dirname(os.path.abspath(__file__))

# خروجی کنسول ویندوز ممکن است فارسی را پشتیبانی نکند
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# .env در کنار پروژه (اختیاری)
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(BASE, '.env'))
except Exception:
    pass

DB_PATH = os.environ.get('DB_PATH', os.path.join(BASE, 'lims.db'))
UPLOAD_DIR = os.environ.get('UPLOAD_DIR', os.path.join(BASE, 'uploads'))
BASE_URL = os.environ.get('BASE_URL', 'http://localhost:8000').rstrip('/')
MAX_FILE_MB = max(1, int(os.environ.get('MAX_FILE_MB', '15')))
PUBLIC_URL = os.environ.get('PUBLIC_URL', BASE_URL).rstrip('/')


def secret():
    if os.environ.get('SECRET_KEY'):
        return os.environ['SECRET_KEY']
    p = os.path.join(BASE, '.secret_key')
    if not os.path.exists(p):
        with open(p, 'w', encoding='utf-8') as f:
            f.write(secrets.token_hex(32))
        try:
            os.chmod(p, 0o600)
        except Exception:
            pass
    with open(p, encoding='utf-8') as f:
        return f.read().strip()


app = Flask(__name__, static_folder=os.path.join(BASE, 'static'), static_url_path='')
app.config.update(
    SECRET_KEY=secret(),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=os.environ.get('HTTPS', '0') == '1',
    MAX_CONTENT_LENGTH=(MAX_FILE_MB + 2) * 1024 * 1024,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
)
app.json.ensure_ascii = False

if os.environ.get('TRUST_PROXY', '0') == '1':
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

os.makedirs(UPLOAD_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# ثابت‌ها
# ---------------------------------------------------------------------------
CUST = {'qc', 'rd', 'se'}
STAFF = {'sup', 'off', 'an'}
ALL_ROLES = CUST | STAFF
LABEL = {'qc': 'QC', 'rd': 'R&D', 'se': 'مهندسی فروش',
         'sup': 'سرپرست', 'off': 'مسئول آزمون', 'an': 'کارشناس'}
STEPS = ['ثبت درخواست', 'بررسی سرپرست', 'ارجاع به کارشناس', 'ثبت نتیجه',
         'بررسی مسئول آزمون', 'بررسی سرپرست', 'مشاهده نتیجه']
STN = {
    'draft': 'ذخیره‌شده (ارسال نشده)',
    'sup': 'نزد سرپرست',
    'off': 'نزد مسئول آزمون',
    'an': 'نزد کارشناس',
    'offR': 'بررسی نتیجه (مسئول)',
    'supR': 'بررسی نتیجه (سرپرست)',
    'cust': 'منتظر تایید مشتری',
    'done': 'بایگانی',
}
ST_ORDER = {k: i for i, k in enumerate(['draft', 'sup', 'off', 'an', 'offR', 'supR', 'cust', 'done'])}
PRIORITIES = ('عادی', 'فوری')
DEFAULT_CAT = [
    {'n': 'رئومتری', 'sci': 'Rheometry', 'abbr': 'RHEO', 'std': 'ASTM D5099', 'unit': 'dNm',
     'params': ['F.T', 'S.T', 'Torq max'], 'env': '23±2°C', 'cost': 1200000,
     'unc': '±2%', 'range': '5–80 dNm', 'formula': 'mean', 'iso': True},
    {'n': 'سختی', 'sci': 'Hardness', 'abbr': 'HARD', 'std': 'ISO 868', 'unit': 'Shore A',
     'params': [], 'env': '23°C', 'cost': 300000, 'unc': '±1 Shore A', 'range': '40–90',
     'formula': '', 'iso': False},
    {'n': 'کشش', 'sci': 'Tensile', 'abbr': 'TENS', 'std': 'ISO 37', 'unit': 'MPa',
     'params': ['T1', 'T2', 'T3'], 'env': '23°C', 'cost': 800000, 'unc': '±0.5 MPa',
     'range': '10–30 MPa', 'formula': 'mean', 'iso': True},
]
DEFAULT_SALONS = ['سالن ۱', 'سالن ۲', 'سالن ۳']
DEFAULT_GRADES = ['درجه ۱', 'درجه ۲', 'درجه ۳', 'A', 'B', 'C']
DEFAULT_MATERIALS = ['پیگمنت', 'رزین', 'حلال', 'افزودنی', 'فیلر', 'کائوچو', 'روغن']
DEFAULT_USERS = [
    ('admin', 'سرپرست آزمایشگاه', 'sup'),
]
TR = {
    'cust': {('draft', 'draft'), ('draft', 'sup'), ('sup', 'sup'), ('sup', 'draft'),
             ('cust', 'done'), ('cust', 'sup')},
    'sup': {('sup', 'off'), ('sup', 'draft'), ('sup', 'sup'),
            ('supR', 'cust'), ('supR', 'offR')},
    'off': {('off', 'an'), ('off', 'draft'), ('off', 'sup'), ('offR', 'supR'), ('offR', 'an')},
    'an': {('an', 'offR')},
}
ALLOWED_EXT = {'.pdf', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.tif', '.tiff',
               '.xls', '.xlsx', '.doc', '.docx', '.csv', '.txt', '.zip', '.rar', '.7z'}
FILE_MAX = MAX_FILE_MB * 1024 * 1024

# ---------------------------------------------------------------------------
# پایگاه داده
# ---------------------------------------------------------------------------
def connect():
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA busy_timeout=8000')
    con.execute('PRAGMA foreign_keys=ON')
    return con


def db():
    if 'db' not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def close_db(_):
    d = g.pop('db', None)
    if d:
        d.close()


def init():
    con = connect()
    con.executescript('''
    create table if not exists users(
        u text primary key, name text not null, email text default '', role text not null,
        h text not null, must int default 0, active int default 1, created_at text
    );
    create table if not exists requests(
        id integer primary key autoincrement, by text not null, st text not null, data text not null,
        batch text, test text, customer_name text, analyst text, analyst_user text,
        prio text, has_result int default 0, result_final real, result_date text,
        created_at text, updated_at text
    );
    create table if not exists events(
        id integer primary key autoincrement, request_id integer not null,
        actor text, role text, action text, detail text, at text
    );
    create table if not exists files(
        id integer primary key autoincrement, request_id integer not null,
        stored text not null, orig text not null, mime text default '',
        size integer default 0, by text, created_at text
    );
    create table if not exists messages(
        id integer primary key autoincrement, request_id integer not null,
        author text, role text, text text not null, internal integer default 0, created_at text
    );
    create table if not exists notifications(
        id integer primary key autoincrement, user text not null, text text not null,
        request_id integer, read integer default 0, created_at text
    );
    create table if not exists invoices(
        id integer primary key autoincrement, request_id integer,
        customer text, amount real default 0, status text default 'unpaid',
        note text, created_at text, paid_at text
    );
    create table if not exists kv(k text primary key, v text);
    create index if not exists ix_req_st on requests(st);
    create index if not exists ix_req_by on requests(by);
    create index if not exists ix_req_analyst on requests(analyst_user);
    create index if not exists ix_req_batch on requests(batch);
    create index if not exists ix_req_test on requests(test);
    create index if not exists ix_req_created on requests(created_at);
    create index if not exists ix_ev_req on events(request_id);
    create index if not exists ix_files_req on files(request_id);
    create index if not exists ix_msg_req on messages(request_id);
    create index if not exists ix_notif_user on notifications(user, read);
    create index if not exists ix_inv_req on invoices(request_id);
    ''')

    # ستون‌های جدید برای پایگاه‌داده‌های قدیمی
    req_cols = {r[1] for r in con.execute('PRAGMA table_info(requests)').fetchall()}
    req_add = {
        'batch': 'text', 'test': 'text', 'customer_name': 'text', 'analyst': 'text',
        'analyst_user': 'text', 'prio': 'text', 'has_result': 'integer default 0',
        'result_final': 'real', 'result_date': 'text', 'created_at': 'text', 'updated_at': 'text',
        'req_no': 'text',
    }
    for k, typ in req_add.items():
        if k not in req_cols:
            con.execute(f'alter table requests add column {k} {typ}')
    inv_cols = {r[1] for r in con.execute('PRAGMA table_info(invoices)').fetchall()}
    if 'archived' not in inv_cols:
        con.execute('alter table invoices add column archived text')
    con.execute('create index if not exists ix_req_reqno on requests(req_no)')
    user_cols = {r[1] for r in con.execute('PRAGMA table_info(users)').fetchall()}
    for k, typ in {'active': 'integer default 1', 'created_at': 'text'}.items():
        if k not in user_cols:
            con.execute(f'alter table users add column {k} {typ}')

    if not con.execute('select 1 from users').fetchone():
        for u, name, role in DEFAULT_USERS:
            pw = os.environ.get('ADMIN_PASSWORD') or secrets.token_urlsafe(10)
            con.execute('insert into users(u,name,email,role,h,must,active,created_at) values(?,?,?,?,?,?,?,?)',
                        (u, name, os.environ.get('ADMIN_EMAIL', ''), role,
                         generate_password_hash(pw), 1, 1, now()))
            print(f'*** First run: user "{u}", temporary password: {pw} (must be changed at first login)')

    if not con.execute("select 1 from kv where k='cat'").fetchone():
        con.execute("insert into kv values('cat',?)", (json.dumps(DEFAULT_CAT, ensure_ascii=False),))

    # مهاجرت و پر کردن ستون‌های جستجو از JSON — فقط یک بار
    ver = con.execute("select v from kv where k='schema'").fetchone()
    if not ver or int(ver['v']) < 3:
        rows = con.execute('select id,data,st,by,created_at from requests').fetchall()
        for r in rows:
            try:
                d = json.loads(r['data'])
            except Exception:
                continue
            customer = d.get('customer') or d.get('ext') or d.get('byName') or ''
            analyst = d.get('analyst') or ''
            au = ''
            if analyst:
                row = con.execute("select u from users where role='an' and name=?", (analyst,)).fetchone()
                au = row['u'] if row else ''
            res = d.get('res') or {}
            created = (d.get('date') or r['created_at'] or now())[:19]
            con.execute('''update requests set batch=?,test=?,customer_name=?,analyst=?,analyst_user=?,
                           prio=?,has_result=?,result_final=?,result_date=?,created_at=?,updated_at=?,
                           req_no=? where id=?''',
                        (str(d.get('batch') or '')[:200], str(d.get('test') or '')[:200],
                         str(customer)[:200], str(analyst)[:200], au,
                         d.get('prio') if d.get('prio') in PRIORITIES else 'عادی',
                         1 if res else 0, res.get('final'), res.get('date'),
                         created, created, str(d.get('req_no') or '')[:100], r['id']))
        con.execute("insert or replace into kv values('schema','3')")

    con.commit()
    con.close()


# ---------------------------------------------------------------------------
# ابزارها
# ---------------------------------------------------------------------------
def _lab_now():
    """زمان جاری به وقت آزمایشگاه (پیش‌فرض: تهران).

    سرورهای ابری مثل PythonAnywhere روی UTC کار می‌کنند؛ با LAB_TZ می‌توان
    وقت محلی را تنظیم کرد. برای استفاده از ساعت سیستم: LAB_TZ=local
    """
    tzname = os.environ.get('LAB_TZ', 'Asia/Tehran').strip()
    if tzname.lower() in ('', 'local', 'system'):
        return datetime.now()
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(tzname)).replace(tzinfo=None)
    except Exception:
        pass
    try:
        offset = int(os.environ.get('LAB_TZ_OFFSET', '210'))
    except Exception:
        offset = 210
    return datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=offset)


def now():
    return _lab_now().strftime('%Y-%m-%d %H:%M:%S')


def today():
    return _lab_now().strftime('%Y-%m-%d')


# ---------------------------------------------------------------------------
# تاریخ شمسی (جلالی)
# ---------------------------------------------------------------------------
J_MONTHS = ['فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور',
            'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند']
_FA_DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
_J_STAMP = re.compile(r'^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T](\d{2}):(\d{2}))?')


def fa_digits(v):
    return str(v).translate(_FA_DIGITS)


def num_fa(v, digits=3):
    """نمایش عدد با جداکننده هزارگان و ارقام فارسی."""
    try:
        f = float(v)
    except Exception:
        return html.escape(str(v if v is not None else ''))
    if not math.isfinite(f):
        return '—'
    if f.is_integer():
        t = f'{int(f):,}'
    else:
        t = f'{f:,.{digits}f}'.rstrip('0').rstrip('.')
    return fa_digits(t)


def g2j(gy, gm, gd):
    """تبدیل تاریخ میلادی به شمسی."""
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (355666 + (365 * gy) + ((gy2 + 3) // 4) - ((gy2 + 99) // 100)
            + ((gy2 + 399) // 400) + gd + g_d_m[gm - 1])
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)
    return jy, jm, jd


def j2g(jy, jm, jd):
    """تبدیل تاریخ شمسی به میلادی."""
    jy += 1595
    days = (-355668 + (365 * jy) + ((jy // 33) * 8) + (((jy % 33) + 3) // 4) + jd
            + ((jm - 1) * 31 if jm < 7 else ((jm - 7) * 30) + 186))
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or (gy % 400 == 0)
    sal_a = [0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 13 and gd > sal_a[gm]:
        gd -= sal_a[gm]
        gm += 1
    return gy, gm, gd


def jmonth_len(jy, jm):
    if jm <= 6:
        return 31
    if jm <= 11:
        return 30
    g = j2g(jy, 12, 30)
    return 30 if g2j(*g) == (jy, 12, 30) else 29


def jdate(value, with_time=True):
    """نمایش شمسی یک تاریخ/زمان میلادی (ISO) با ارقام فارسی."""
    if value is None or value == '':
        return '—'
    txt = str(value).strip()
    m = _J_STAMP.match(txt)
    if not m:
        return txt
    gy, gm, gd = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1 <= gm <= 12 and 1 <= gd <= 31):
        return txt
    jy, jm, jd = g2j(gy, gm, gd)
    out = f'{jy:04d}/{jm:02d}/{jd:02d}'
    if with_time and m.group(4) is not None:
        out += f' {m.group(4)}:{m.group(5)}'
    return fa_digits(out)


def jnow():
    """مهر زمانی شمسی برای نام فایل‌ها (ارقام لاتین)."""
    n = _lab_now()
    jy, jm, jd = g2j(n.year, n.month, n.day)
    return f'{jy:04d}{jm:02d}{jd:02d}-{n.strftime("%H%M")}'


def err(m, c=400):
    return jsonify(error=m), c


def jbody():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


def s(v, n=2000):
    if v is None:
        return ''
    v = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(v))
    return v[:n]


def okpw(p):
    return isinstance(p, str) and 8 <= len(p) <= 128


def valid_email(e):
    return bool(re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', e or ''))


def like_param(q):
    q = s(q, 200).replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return f'%{q}%'


def as_float(v, default=None):
    try:
        f = float(v)
        if not math.isfinite(f):
            return default
        return f
    except Exception:
        return default


def pub(u):
    return {'u': u['u'], 'name': u['name'], 'email': u['email'], 'role': u['role'],
            'must_change': bool(u['must']), 'active': bool(u['active']),
            'created_at': u['created_at']}


def me():
    u = session.get('u')
    if not u:
        return None
    row = db().execute('select * from users where u=?', (u,)).fetchone()
    if not row or not row['active']:
        session.clear()
        return None
    return row


def csrf_token():
    if '_csrf' not in session:
        session['_csrf'] = secrets.token_urlsafe(32)
    return session['_csrf']


def require(*roles):
    if not hasattr(g, 'u') or g.u is None:
        return err('ابتدا وارد شوید', 401)
    if roles and g.u['role'] not in roles:
        return err('دسترسی ندارید', 403)
    return None


def catalog():
    row = db().execute("select v from kv where k='cat'").fetchone()
    try:
        return json.loads(row['v']) if row else []
    except Exception:
        return []


def find_test(name):
    for c in catalog():
        if c.get('n') == name:
            return c
    return None


def apply_test_snapshot(x):
    c = find_test(x.get('test'))
    if c:
        x['testStd'] = c.get('std', '')
        x['testUnit'] = c.get('unit', '')
        x['testParams'] = list(c.get('params') or [])
        x['testEnv'] = c.get('env', '')
        x['testCost'] = c.get('cost', 0)
        x['testIso'] = bool(c.get('iso'))
        x['testSci'] = c.get('sci', '')
        x['testAbbr'] = c.get('abbr', '')
        x['testUnc'] = c.get('unc', '')
        x['testRange'] = c.get('range', '')
        x['testFormula'] = c.get('formula', '')
    return x


def calc_final(formula, params, default):
    """محاسبه نتیجه نهایی از فرمول کاتالوگ (میانگین/جمع/بیشینه/کمینه یا عبارت ریاضی)."""
    if not params:
        return default
    vals = {p['n']: p['v'] for p in params}
    f = (formula or '').strip()
    low = f.lower()
    try:
        if low in ('', 'mean', 'avg', 'average'):
            return sum(vals.values()) / len(vals)
        if low == 'sum':
            return sum(vals.values())
        if low == 'max':
            return max(vals.values())
        if low == 'min':
            return min(vals.values())
        expr = f
        for name in sorted(vals, key=len, reverse=True):
            expr = expr.replace(name, '(' + repr(float(vals[name])) + ')')
        if not re.fullmatch(r'[0-9eE+\-*/().,\s]+', expr):
            return default
        out = eval(expr, {'__builtins__': {}}, {})  # فقط اعداد و عملگرها باقی می‌ماند
        out = float(out)
        return out if math.isfinite(out) else default
    except Exception:
        return default


# ---------------------------------------------------------------------------
# ایمیل / اعلان / رویداد
# ---------------------------------------------------------------------------
def mail_to(to, subject, body):
    if not to:
        return
    host = os.environ.get('SMTP_HOST')
    if not host:
        try:
            print(f'[MAIL not configured] to={to} subject={subject}\n{body}\n')
        except Exception:
            pass
        return

    def run():
        try:
            m = EmailMessage()
            m['From'] = os.environ.get('SMTP_FROM') or os.environ.get('SMTP_USER') or 'noreply@localhost'
            m['To'] = to
            m['Subject'] = subject
            m.set_content(body)
            port = int(os.environ.get('SMTP_PORT', 587))
            with smtplib.SMTP(host, port, timeout=20) as smtp:
                if os.environ.get('SMTP_TLS', '1') == '1':
                    smtp.starttls()
                if os.environ.get('SMTP_USER'):
                    smtp.login(os.environ['SMTP_USER'], os.environ.get('SMTP_PASS', ''))
                smtp.send_message(m)
        except Exception as e:
            print('mail error:', e)

    threading.Thread(target=run, daemon=True).start()


def notify(usernames, text, rid=None, exclude=None):
    sent = set()
    for un in usernames:
        if not un or un == exclude or un in sent:
            continue
        sent.add(un)
        row = db().execute('select email from users where u=? and active=1', (un,)).fetchone()
        if not row:
            continue
        db().execute('insert into notifications(user,text,request_id,read,created_at) values(?,?,?,0,?)',
                     (un, text[:500], rid, now()))
        if row['email']:
            link = f'{PUBLIC_URL}/#/requests/{rid}' if rid else PUBLIC_URL
            mail_to(row['email'], 'اعلان سامانه آزمایشگاه کیمیاآران', f'{text}\n\nمشاهده: {link}')
    db().commit()


def role_users(role):
    return [r['u'] for r in db().execute('select u from users where role=? and active=1', (role,)).fetchall()]


def analyst_username(name):
    if not name:
        return None
    r = db().execute("select u from users where role='an' and active=1 and name=? order by u", (name,)).fetchone()
    return r['u'] if r else None


def add_event(rid, actor, role, action, detail=''):
    db().execute('insert into events(request_id,actor,role,action,detail,at) values(?,?,?,?,?,?)',
                 (rid, actor, role, s(action, 200), s(detail, 3000), now()))


# ---------------------------------------------------------------------------
# محدودیت تلاش (در حافظه هر پردازش)
# ---------------------------------------------------------------------------
ATTEMPTS = {}
LOCK = threading.Lock()


def touched(key, limit, window):
    nowt = time.time()
    with LOCK:
        L = [t for t in ATTEMPTS.get(key, []) if nowt - t < window]
        ATTEMPTS[key] = L
        return len(L)


def touch(key):
    with LOCK:
        ATTEMPTS.setdefault(key, []).append(time.time())


# ---------------------------------------------------------------------------
# محافظت‌ها
# ---------------------------------------------------------------------------
PUBLIC = {'/api/login', '/api/register', '/api/forgot', '/api/me', '/api/logout', '/api/health'}


@app.before_request
def guard():
    if not request.path.startswith('/api/'):
        return
    if request.path in PUBLIC:
        return
    if request.method != 'GET' and not request.is_json and request.content_length:
        if not (request.method == 'POST' and request.path.endswith('/files')):
            return err('نوع محتوا باید JSON باشد', 415)
    u = me()
    if not u:
        return err('ابتدا وارد شوید', 401)
    g.u = u
    if u['must'] and request.path not in ('/api/password', '/api/logout'):
        return err('ابتدا رمز عبور جدید را تعیین کنید', 403)
    if request.method != 'GET':
        tok = request.headers.get('X-CSRF-Token', '')
        if not tok or not hmac.compare_digest(tok, csrf_token()):
            return err('نشست منقضی شده است؛ صفحه را تازه کنید', 403)


@app.after_request
def headers(r):
    r.headers['X-Content-Type-Options'] = 'nosniff'
    r.headers['X-Frame-Options'] = 'DENY'
    r.headers['Referrer-Policy'] = 'same-origin'
    r.headers['Permissions-Policy'] = 'geolocation=(), microphone=(), camera=()'
    r.headers['Cross-Origin-Opener-Policy'] = 'same-origin'
    r.headers['Content-Security-Policy'] = (
        "default-src 'self'; img-src 'self' data: blob:; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; script-src 'self'; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    if os.environ.get('HTTPS', '0') == '1':
        r.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    if request.path.startswith('/api/'):
        r.headers['Cache-Control'] = 'no-store'
    elif request.path.endswith('index.html') or request.path == '/':
        r.headers['Cache-Control'] = 'no-cache'
    return r


@app.errorhandler(413)
def too_large(_):
    return err(f'حجم فایل بیش از {MAX_FILE_MB} مگابایت است', 413)


@app.errorhandler(404)
def not_found(e):
    if request.path.startswith('/api/'):
        return err('مسیر یافت نشد', 404)
    return e


@app.errorhandler(Exception)
def boom(e):
    if isinstance(e, HTTPException):
        return e
    app.logger.exception('unhandled error')
    if request.path.startswith('/api/'):
        return err('خطای داخلی سرور', 500)
    return 'Internal Server Error', 500


# ---------------------------------------------------------------------------
# صفحه‌ها
# ---------------------------------------------------------------------------
@app.route('/')
def index():
    return app.send_static_file('index.html')


@app.get('/api/health')
def health():
    try:
        db().execute('select 1').fetchone()
        return jsonify(ok=True, time=now())
    except Exception:
        return err('db unavailable', 503)


# ---------------------------------------------------------------------------
# احراز هویت
# ---------------------------------------------------------------------------
@app.post('/api/register')
def register():
    ip = request.remote_addr or '?'
    if touched(('reg', ip), 10, 3600) >= 10:
        return err('تعداد ثبت‌نام‌ها بیش از حد مجاز است؛ بعداً تلاش کنید', 429)
    touch(('reg', ip))
    d = jbody()
    u = s(d.get('u'), 32).strip()
    name = s(d.get('name'), 120).strip()
    em = s(d.get('email'), 200).strip()
    role = d.get('role')
    if role not in CUST:
        return err('واحد نامعتبر است')
    if not re.fullmatch(r'[A-Za-z0-9_.-]{3,32}', u):
        return err('نام کاربری باید ۳ تا ۳۲ کاراکتر انگلیسی/عدد باشد')
    if not name:
        return err('نام و نام خانوادگی / شرکت الزامی است')
    if not valid_email(em):
        return err('ایمیل معتبر لازم است')
    if not okpw(d.get('p')):
        return err('رمز عبور حداقل ۸ کاراکتر باشد')
    if db().execute('select 1 from users where u=?', (u,)).fetchone():
        return err('این نام کاربری قبلاً ثبت شده است')
    db().execute('insert into users(u,name,email,role,h,must,active,created_at) values(?,?,?,?,?,0,1,?)',
                 (u, name, em, role, generate_password_hash(d['p']), now()))
    db().commit()
    mail_to(em, 'ثبت‌نام در سامانه آزمایشگاه کیمیاآران',
            f'{name} عزیز،\nحساب شما با نام کاربری «{u}» ساخته شد.\nدر صورت فراموشی رمز از گزینه «فراموشی رمز» استفاده کنید.\n{PUBLIC_URL}')
    notify(role_users('sup'), f'مشتری جدیدی ثبت‌نام کرد: {name} ({LABEL[role]})')
    return jsonify(ok=True)


@app.post('/api/login')
def login():
    d = jbody()
    u = s(d.get('u'), 64).strip()
    key = (request.remote_addr, u.lower())
    if touched(key, 8, 300) >= 8:
        return err('تلاش‌های ناموفق زیاد بود؛ چند دقیقه بعد دوباره تلاش کنید', 429)
    row = db().execute('select * from users where u=?', (u,)).fetchone()
    if not row or not row['active'] or not check_password_hash(row['h'], str(d.get('p', ''))):
        touch(key)
        return err('نام کاربری یا رمز عبور اشتباه است', 401)
    session.clear()
    session.permanent = True
    session['u'] = u
    token = csrf_token()
    return jsonify(user=pub(row), csrf=token)


@app.post('/api/logout')
def logout():
    session.clear()
    return jsonify(ok=True)


@app.get('/api/me')
def whoami():
    u = me()
    if not u:
        return jsonify(user=None)
    return jsonify(user=pub(u), csrf=csrf_token())


@app.post('/api/password')
def password():
    d = jbody()
    if not check_password_hash(g.u['h'], str(d.get('old', ''))):
        return err('رمز فعلی اشتباه است')
    if not okpw(d.get('new')):
        return err('رمز جدید حداقل ۸ کاراکتر باشد')
    db().execute('update users set h=?,must=0 where u=?',
                 (generate_password_hash(d['new']), g.u['u']))
    db().commit()
    return jsonify(ok=True)


@app.post('/api/forgot')
def forgot():
    d = jbody()
    ident = s(d.get('id'), 200).strip()
    key = ('forgot', ident.lower())
    if ident and touched(key, 3, 3600) < 3:
        touch(key)
        row = db().execute('select * from users where u=? or lower(email)=lower(?)', (ident, ident)).fetchone()
        if row and row['email'] and row['active']:
            temp = secrets.token_urlsafe(9)
            db().execute('update users set h=?,must=1 where u=?',
                         (generate_password_hash(temp), row['u']))
            db().commit()
            mail_to(row['email'], 'رمز موقت سامانه آزمایشگاه',
                    f'نام کاربری: {row["u"]}\nرمز موقت: {temp}\nپس از ورود باید رمز جدید تعیین کنید.\n{PUBLIC_URL}')
    return jsonify(ok=True)


@app.put('/api/profile')
def profile():
    d = jbody()
    name = s(d.get('name'), 120).strip()
    em = s(d.get('email'), 200).strip()
    if not name:
        return err('نام الزامی است')
    if em and not valid_email(em):
        return err('ایمیل معتبر نیست')
    db().execute('update users set name=?,email=? where u=?', (name, em, g.u['u']))
    db().commit()
    row = db().execute('select * from users where u=?', (g.u['u'],)).fetchone()
    return jsonify(ok=True, user=pub(row))


# ---------------------------------------------------------------------------
# کاربران (سرپرست)
# ---------------------------------------------------------------------------
@app.get('/api/users')
def users_list():
    e = require('sup')
    if e:
        return e
    rows = db().execute('select * from users order by role,u').fetchall()
    return jsonify(items=[pub(r) for r in rows])


@app.get('/api/analysts')
def analysts():
    e = require('sup', 'off')
    if e:
        return e
    rows = db().execute("select u,name from users where role='an' and active=1 order by name").fetchall()
    return jsonify(items=[{'u': r['u'], 'name': r['name']} for r in rows])


@app.post('/api/users')
def user_add():
    e = require('sup')
    if e:
        return e
    d = jbody()
    u = s(d.get('u'), 32).strip()
    name = s(d.get('name'), 120).strip()
    em = s(d.get('email'), 200).strip()
    role = d.get('role')
    if role not in ALL_ROLES or not name or not re.fullmatch(r'[A-Za-z0-9_.-]{3,32}', u):
        return err('مشخصات نامعتبر (نام کاربری انگلیسی ۳ تا ۳۲ کاراکتر)')
    if em and not valid_email(em):
        return err('ایمیل معتبر نیست')
    if not okpw(d.get('p')):
        return err('رمز اولیه حداقل ۸ کاراکتر باشد')
    if db().execute('select 1 from users where u=? or name=?', (u, name)).fetchone():
        return err('نام یا نام کاربری تکراری است')
    db().execute('insert into users(u,name,email,role,h,must,active,created_at) values(?,?,?,?,?,1,1,?)',
                 (u, name, em, role, generate_password_hash(d['p']), now()))
    db().commit()
    mail_to(em, 'حساب شما در سامانه آزمایشگاه کیمیاآران',
            f'{name} عزیز،\nنام کاربری: {u}\nرمز موقت: {d["p"]}\nنقش: {LABEL[role]}\nپس از اولین ورود باید رمز جدید تعیین کنید.\n{PUBLIC_URL}')
    return jsonify(ok=True)


@app.put('/api/users/<u>')
def user_update(u):
    e = require('sup')
    if e:
        return e
    row = db().execute('select * from users where u=?', (u,)).fetchone()
    if not row:
        return err('کاربر یافت نشد', 404)
    d = jbody()
    name = s(d.get('name', row['name']), 120).strip()
    em = s(d.get('email', row['email']), 200).strip()
    role = d.get('role', row['role'])
    active = 1 if d.get('active', row['active']) else 0
    if not name:
        return err('نام الزامی است')
    if em and not valid_email(em):
        return err('ایمیل معتبر نیست')
    if role not in ALL_ROLES:
        return err('نقش نامعتبر است')
    if u == g.u['u'] and (role != 'sup' or not active):
        return err('نمی‌توانید نقش یا فعال‌بودن حساب خودتان را تغییر دهید')
    if row['role'] == 'sup' and (role != 'sup' or not active):
        cnt = db().execute("select count(*) c from users where role='sup' and active=1").fetchone()['c']
        if cnt <= 1:
            return err('حداقل یک سرپرست فعال باید باقی بماند')
    if db().execute('select 1 from users where name=? and u<>?', (name, u)).fetchone():
        return err('این نام قبلاً استفاده شده است')
    db().execute('update users set name=?,email=?,role=?,active=? where u=?',
                 (name, em, role, active, u))
    p = d.get('p')
    if p:
        if not okpw(p):
            return err('رمز جدید حداقل ۸ کاراکتر باشد')
        db().execute('update users set h=?,must=? where u=?',
                     (generate_password_hash(p), 0 if u == g.u['u'] else 1, u))
        if u != g.u['u'] and em:
            mail_to(em, 'تغییر رمز عبور', f'رمز موقت جدید شما: {p}\nپس از ورود باید رمز جدید تعیین کنید.')
    db().commit()
    return jsonify(ok=True)


@app.delete('/api/users/<u>')
def user_delete(u):
    e = require('sup')
    if e:
        return e
    if u == g.u['u']:
        return err('حساب خودتان را نمی‌توانید حذف کنید')
    row = db().execute('select * from users where u=?', (u,)).fetchone()
    if not row:
        return err('کاربر یافت نشد', 404)
    if row['role'] == 'sup':
        cnt = db().execute("select count(*) c from users where role='sup' and active=1").fetchone()['c']
        if cnt <= 1:
            return err('حداقل یک سرپرست فعال باید باقی بماند')
    if row['role'] == 'an':
        busy = db().execute("select 1 from requests where analyst_user=? and st in ('an','offR') limit 1", (u,)).fetchone()
        if busy:
            return err('این کارشناس کارهای در جریان دارد؛ ابتدا آن‌ها را به کارشناس دیگری ارجاع دهید')
    db().execute('delete from users where u=?', (u,))
    db().commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------------------
# کاتالوگ آزمون‌ها
# ---------------------------------------------------------------------------
@app.get('/api/catalog')
def cat_get():
    return jsonify(items=catalog(), salons=DEFAULT_SALONS, grades=DEFAULT_GRADES,
                   materials=DEFAULT_MATERIALS)


@app.put('/api/catalog')
def cat_put():
    e = require('sup')
    if e:
        return e
    items = jbody().get('items')
    if not isinstance(items, list):
        return err('داده نامعتبر است')
    out, names = [], set()
    for c in items[:200]:
        if not isinstance(c, dict):
            return err('داده آزمون نامعتبر است')
        name = s(c.get('n'), 80).strip()
        if not name:
            return err('نام آزمون الزامی است')
        if name in names:
            return err('نام آزمون تکراری است')
        names.add(name)
        params = c.get('params') or []
        if not isinstance(params, list):
            return err('پارامترها نامعتبر است')
        out.append({
            'n': name, 'sci': s(c.get('sci'), 120), 'abbr': s(c.get('abbr'), 40),
            'std': s(c.get('std'), 80), 'unit': s(c.get('unit'), 30),
            'params': [s(x, 40) for x in params][:20], 'env': s(c.get('env'), 80),
            'cost': max(0.0, as_float(c.get('cost'), 0) or 0),
            'unc': s(c.get('unc'), 80), 'range': s(c.get('range'), 120),
            'formula': s(c.get('formula'), 200), 'iso': bool(c.get('iso')),
        })
    db().execute("update kv set v=? where k='cat'", (json.dumps(out, ensure_ascii=False),))
    db().commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------------------
# پیشنهادهای خودکار (Auto-complete) از سوابق
# ---------------------------------------------------------------------------
@app.get('/api/suggestions')
def suggestions():
    clause, params = scope_for(g.u)
    rows = db().execute(
        f'select data from requests where {clause} order by id desc limit 500', params).fetchall()
    keys = ('batch', 'salon', 'grade', 'material', 'customer', 'cond', 'ctl', 'form',
            'req_no', 'note')
    out = {k: [] for k in keys}
    seen = {k: set() for k in keys}
    for row in rows:
        try:
            d = json.loads(row['data'])
        except Exception:
            continue
        for k in keys:
            v = d.get(k)
            if isinstance(v, str):
                v = v.strip()
                if v and v not in seen[k] and len(out[k]) < 50:
                    seen[k].add(v)
                    out[k].append(v)
    return jsonify(items=out, salons=DEFAULT_SALONS, grades=DEFAULT_GRADES,
                   materials=DEFAULT_MATERIALS)


# ---------------------------------------------------------------------------
# درخواست‌ها
# ---------------------------------------------------------------------------
CF = ['kind', 'salon', 'grade', 'material', 'batch', 'nb', 'ns', 'test', 'form', 'ctl', 'prio',
      'due', 'need', 'fmt', 'cond', 'note', 'customer', 'req_no']
SUP_EXT_FIELDS = ['batch', 'test', 'note', 'need', 'due', 'amount', 'req_no']


def clean(d, keys):
    out = {}
    for k in keys:
        if k in d and d[k] is not None:
            out[k] = s(d[k], 3000 if k in ('note', 'cond', 'form') else 500)
    return out


def scope_for(u):
    if u['role'] in CUST:
        return 'by=?', [u['u']]
    if u['role'] == 'an':
        return "(analyst_user=? OR (COALESCE(analyst_user,'')='' AND analyst=?))", [u['u'], u['name']]
    return '1=1', []


def batch_full(x):
    """مجموعه فیلدهای ستاره‌دار QC که در مراحل بعد به‌عنوان «بچ نامبر» خوانده می‌شود."""
    if x.get('kind') == 'محصولات' and (x.get('salon') or x.get('grade')):
        parts = [x.get('salon'), x.get('grade'), x.get('batch')]
        extra = []
        if x.get('nb'):
            extra.append(f"تعداد بچ: {fa_digits(x.get('nb'))}")
        if x.get('ns'):
            extra.append(f"تعداد نمونه: {fa_digits(x.get('ns'))}")
        code = ' / '.join(str(p) for p in parts if p)
        if extra:
            code += ' (' + '، '.join(extra) + ')'
        return code
    return x.get('batch') or ''


def item(r):
    try:
        d = json.loads(r['data'])
    except Exception:
        d = {}
    d.update(id=r['id'], st=r['st'], by=r['by'])
    d.setdefault('log', [])
    d.setdefault('prio', r['prio'] or 'عادی')
    d['batch'] = r['batch'] or d.get('batch') or ''
    d['batch_full'] = batch_full(d)
    d['test'] = r['test'] or d.get('test') or ''
    d['analyst'] = r['analyst'] or d.get('analyst') or ''
    d['analyst_user'] = r['analyst_user'] or d.get('analyst_user') or ''
    d['req_no'] = (r['req_no'] if 'req_no' in r.keys() else '') or d.get('req_no') or ''
    d['customer'] = r['customer_name'] or d.get('customer') or d.get('byName') or ''
    d['has_result'] = bool(r['has_result'])
    d['created_at'] = r['created_at']
    d['updated_at'] = r['updated_at']
    d['projectEnd'] = project_end(d['req_no']) or ''
    return d


def project_end(req_no):
    """تاریخ پایان پروژه: آخرین تاریخ ثبت نتیجه برای یک شماره درخواست واحد."""
    if not req_no:
        return ''
    row = db().execute(
        "select max(result_date) pe from requests where req_no=? and result_date is not null",
        (req_no,)).fetchone()
    return (row['pe'] if row and row['pe'] else '')


def get_request(i):
    return db().execute('select * from requests where id=?', (i,)).fetchone()


def can_view(u, r):
    if u['role'] in ('sup', 'off'):
        return True
    if u['role'] in CUST:
        return r['by'] == u['u']
    if u['role'] == 'an':
        return (r['analyst_user'] == u['u']) or (
            not r['analyst_user'] and r['analyst'] == u['name'])
    return False


def can_converse(u, r):
    return can_view(u, r)


def build_filters(u, args):
    clause, params = scope_for(u)
    where, ps = [clause], list(params)
    q = s(args.get('q'), 200).strip()
    if q:
        lp = like_param(q)
        sub = (f"batch LIKE ? ESCAPE '\\' OR test LIKE ? ESCAPE '\\' OR customer_name LIKE ? ESCAPE '\\' "
               f"OR analyst LIKE ? ESCAPE '\\' OR req_no LIKE ? ESCAPE '\\' OR data LIKE ? ESCAPE '\\'")
        pp = [lp, lp, lp, lp, lp, lp]
        if q.isdigit():
            sub += ' OR id=?'
            pp.append(int(q))
        internal = 0 if u['role'] in CUST else 1
        sub += f" OR id IN (SELECT request_id FROM events WHERE detail LIKE ? ESCAPE '\\' OR action LIKE ? ESCAPE '\\')"
        pp += [lp, lp]
        sub += f" OR id IN (SELECT request_id FROM messages WHERE internal<=? AND text LIKE ? ESCAPE '\\')"
        pp += [internal, lp]
        where.append('(' + sub + ')')
        ps += pp
    status = s(args.get('status'), 200).strip()
    if status:
        sts = [x for x in status.split(',') if x in STN]
        if sts:
            where.append('st IN (' + ','.join('?' * len(sts)) + ')')
            ps += sts
    if args.get('test'):
        where.append('test=?')
        ps.append(s(args.get('test'), 200))
    if args.get('priority'):
        where.append('prio=?')
        ps.append(s(args.get('priority'), 20))
    if args.get('analyst'):
        where.append('analyst_user=?')
        ps.append(s(args.get('analyst'), 64))
    if args.get('from'):
        where.append('substr(created_at,1,10)>=?')
        ps.append(s(args.get('from'), 10))
    if args.get('to'):
        where.append('substr(created_at,1,10)<=?')
        ps.append(s(args.get('to'), 10))
    if args.get('has_result') in ('1', 'true', 'yes'):
        where.append('has_result=1')
    return ' AND '.join(where), ps


@app.get('/api/requests')
def rq_list():
    u = g.u
    where, params = build_filters(u, request.args)
    total = db().execute(f'select count(*) c from requests where {where}', params).fetchone()['c']
    try:
        page = max(1, int(request.args.get('page', 1)))
        per = min(100, max(5, int(request.args.get('per', 25))))
    except Exception:
        page, per = 1, 25
    pages = max(1, (total + per - 1) // per)
    page = min(page, pages)
    rows = db().execute(
        f'''select * from requests where {where}
            order by case when prio='فوری' then 0 else 1 end, updated_at desc, id desc
            limit ? offset ?''', params + [per, (page - 1) * per]).fetchall()
    return jsonify(items=[item(r) for r in rows], total=total, page=page, pages=pages, per=per)


@app.get('/api/requests/<int:i>')
def rq_get(i):
    u = g.u
    r = get_request(i)
    if not r:
        return err('یافت نشد', 404)
    if not can_view(u, r):
        return err('دسترسی ندارید', 403)
    x = item(r)
    ev = db().execute('select * from events where request_id=? order by id', (i,)).fetchall()
    events = [{'id': e['id'], 'actor': e['actor'], 'role': e['role'], 'action': e['action'],
               'detail': e['detail'], 'at': e['at']} for e in ev]
    mq = 'select * from messages where request_id=?'
    mp = [i]
    if u['role'] in CUST:
        mq += ' and internal=0'
    mq += ' order by id'
    msgs = [{'id': m['id'], 'author': m['author'], 'role': m['role'], 'text': m['text'],
             'internal': bool(m['internal']), 'at': m['created_at']}
            for m in db().execute(mq, mp).fetchall()]
    files = [{'id': f['id'], 'orig': f['orig'], 'size': f['size'], 'mime': f['mime'],
              'by': f['by'], 'at': f['created_at']}
             for f in db().execute('select * from files where request_id=? order by id desc', (i,)).fetchall()]
    inv = []
    if u['role'] == 'sup' or (u['role'] in CUST and r['by'] == u['u']):
        inv = [dict(v) for v in db().execute('select * from invoices where request_id=? order by id desc', (i,)).fetchall()]
    return jsonify(request=x, events=events, messages=msgs, files=files, invoices=inv)


@app.post('/api/requests')
def rq_new():
    u = g.u
    d = jbody()
    st = d.get('st')
    role = u['role']
    if role in CUST:
        if st not in ('draft', 'sup'):
            return err('وضعیت نامعتبر')
        data = clean(d, CF)
        data['kind'] = data.get('kind') if data.get('kind') in ('محصولات', 'مواد اولیه') else 'محصولات'
        data['prio'] = data.get('prio') if data.get('prio') in PRIORITIES else 'عادی'
        data['byName'] = u['name']
        data['customer'] = data.get('customer') or u['name']
        by = u['u']
    elif role == 'sup':
        data = clean(d, SUP_EXT_FIELDS)
        ext = s(d.get('ext') or d.get('customer'), 200).strip()
        if not ext:
            return err('نام مشتری الزامی است')
        data.update(ext=ext, customer=ext, byName=ext, kind='محصولات',
                    prio='عادی', fmt='رسمی')
        st = 'off'
        by = 'ext'
    else:
        return err('دسترسی ندارید', 403)
    if not s(data.get('batch'), 200).strip():
        return err('بچ نامبر الزامی است')
    if not s(data.get('test'), 200).strip():
        return err('نام آزمون الزامی است')
    if role == 'se' and st == 'sup' and not s(data.get('req_no'), 100).strip():
        return err('شماره درخواست واحد مهندسی فروش الزامی است')
    data = apply_test_snapshot(data)
    ts = now()
    data['date'] = ts
    data['log'] = [f'{ts} — ثبت درخواست ({LABEL[role]}: {u["name"]})']
    cur = db().execute(
        '''insert into requests(by,st,data,batch,test,customer_name,analyst,analyst_user,prio,
           req_no,has_result,created_at,updated_at) values(?,?,?,?,?,?,?,?,?,?,0,?,?)''',
        (by, st, json.dumps(data, ensure_ascii=False), data.get('batch'), data.get('test'),
         data.get('customer') or data.get('byName'), '', '', data.get('prio', 'عادی'),
         s(data.get('req_no'), 100), ts, ts))
    rid = cur.lastrowid
    add_event(rid, u['u'], role, 'ثبت درخواست', f'وضعیت: {STN[st]}')
    if role == 'sup':
        amount = as_float(d.get('amount'), 0) or 0
        if amount > 0:
            ic = db().execute('insert into invoices(request_id,customer,amount,status,note,created_at) values(?,?,?,?,?,?)',
                              (rid, data.get('customer'), amount, 'unpaid', 'پیش‌فاکتور خودکار', ts))
            archive_invoice(ic.lastrowid)
    db().commit()
    if st == 'sup':
        # طبق سناریو: ثبت درخواست جدید برای سرپرست و مسئول آزمون اطلاع‌رسانی شود
        notify(role_users('sup') + role_users('off'),
               f'درخواست جدید #{rid} برای بررسی ثبت شد.', rid, exclude=u['u'])
    elif st == 'off':
        notify(role_users('off') + role_users('sup'),
               f'درخواست مشتری خارجی #{rid} ثبت شد و آماده ارجاع است.', rid, exclude=u['u'])
    return jsonify(id=rid, ok=True)


def clear_result(x, reason):
    if x.get('res'):
        hist = x.setdefault('resHistory', [])
        hist.append({**x['res'], 'archived_at': now(), 'reason': reason})
        x['resHistory'] = hist[-10:]
    x['res'] = None


@app.put('/api/requests/<int:i>')
def rq_update(i):
    u = g.u
    d = jbody()
    to = d.get('to')
    f = d.get('fields') if isinstance(d.get('fields'), dict) else {}
    note = s(d.get('note'), 500).strip()
    r = get_request(i)
    if not r:
        return err('یافت نشد', 404)
    if not can_view(u, r):
        return err('دسترسی ندارید', 403)
    x = item(r)
    fr = r['st']
    role = 'cust' if u['role'] in CUST else u['role']
    if to not in STN:
        return err('وضعیت مقصد نامعتبر است')
    if (fr, to) not in TR[role]:
        return err('این تغییر وضعیت برای نقش شما مجاز نیست', 403)
    if role == 'cust' and x['by'] != u['u']:
        return err('دسترسی ندارید', 403)
    if role == 'an' and not (
            r['analyst_user'] == u['u'] or (not r['analyst_user'] and r['analyst'] == u['name'])):
        return err('این کار به شما ارجاع نشده است', 403)

    upd = {}
    action = ''

    def _res_from(fields, base=None):
        """اعتبارسنجی و ساخت نتیجه؛ در صورت ویرایش، نویسنده/تاریخ قبلی حفظ می‌شود."""
        try:
            res = fields.get('res')
            if not isinstance(res, dict):
                return None
            fin = as_float(res.get('final'))
            if fin is None:
                return None
            ps = []
            for p in (res.get('params') or [])[:30]:
                pv = as_float(p.get('v'))
                if pv is None:
                    return None
                ps.append({'n': s(p.get('n'), 60), 'v': pv})
            fin = calc_final(x.get('testFormula'), ps, fin)
            out = {'final': fin, 'params': ps, 'env': s(res.get('env'), 200),
                   'anote': s(res.get('anote'), 3000)}
            if base:
                out['by'] = base.get('by', '')
                out['date'] = base.get('date') or now()
                out['edited_at'] = now()
                out['edited_by'] = u['name']
            else:
                out['date'] = now()
                out['by'] = u['name']
            return out
        except Exception:
            return None

    if role == 'cust' and fr in ('draft', 'sup') and to in ('draft', 'sup'):
        upd = clean(f, CF)
        upd['kind'] = upd.get('kind') if upd.get('kind') in ('محصولات', 'مواد اولیه') else x.get('kind', 'محصولات')
        if upd.get('prio') not in (None, *PRIORITIES):
            upd.pop('prio', None)
        if 'batch' in upd and not upd['batch'].strip():
            return err('بچ نامبر الزامی است')
        if 'test' in upd and not upd['test'].strip():
            return err('نام آزمون الزامی است')
        tmp = {**x, **upd}
        snap = apply_test_snapshot(tmp)
        for k in ('testStd', 'testUnit', 'testParams', 'testEnv', 'testCost', 'testIso',
                  'testSci', 'testAbbr', 'testUnc', 'testRange', 'testFormula'):
            upd[k] = snap.get(k)
        action = 'ویرایش درخواست' if to == fr else ('ارسال به سرپرست' if to == 'sup' else 'ذخیره پیش‌نویس')
    elif role == 'cust' and (fr, to) == ('cust', 'sup'):
        clear_result(x, 'رد نتیجه توسط مشتری')
        # درخواست تکرار با اولویت فوری در رأس کارتابل سرپرست قرار می‌گیرد
        upd = {'repeat': True, 'res': None, 'prio': 'فوری'}
        action = 'رد نتیجه و درخواست تکرار (فوری)'
    elif role == 'cust' and (fr, to) == ('cust', 'done'):
        action = 'تایید نتیجه و بایگانی'
    elif role == 'sup' and fr == 'sup':
        # سرپرست تا قبل از ارجاع، دسترسی کامل ویرایش دارد
        upd = clean(f, CF + ['snote'])
        if upd.get('prio') not in (None, *PRIORITIES):
            upd.pop('prio', None)
        if 'batch' in upd and not upd['batch'].strip():
            return err('بچ نامبر الزامی است')
        if 'test' in upd and not upd['test'].strip():
            return err('نام آزمون الزامی است')
        tmp = {**x, **upd}
        snap = apply_test_snapshot(tmp)
        for k in ('testStd', 'testUnit', 'testParams', 'testEnv', 'testCost', 'testIso',
                  'testSci', 'testAbbr', 'testUnc', 'testRange', 'testFormula'):
            upd[k] = snap.get(k)
        action = ('ارجاع به مسئول آزمون' if to == 'off'
                  else 'ذخیره ویرایش درخواست' if to == 'sup' else 'عودت به مشتری')
    elif role == 'off' and fr == 'off':
        delivery = s(f.get('delivery'), 50) or 'تایید'
        if to == 'an' and delivery == 'تایید':
            a = s(f.get('analyst'), 120)
            au = analyst_username(a)
            if not au:
                return err('کارشناس نامعتبر است')
            clear_result(x, 'ارجاع مجدد به کارشناس')
            upd = {'analyst': a, 'analyst_user': au, 'onote': s(f.get('onote'), 3000),
                   'res': None, 'refDate': now(), 'delivery': 'تایید'}
            action = f'ارجاع به کارشناس {a}'
        else:
            # رد/عدم تحویل نمونه: تعیین تکلیف در مرحله قبل (سرپرست)
            to = 'sup'
            upd = {'delivery': delivery}
            action = 'عدم تایید تحویل نمونه؛ عودت به سرپرست'
    elif role == 'sup' and fr == 'supR':
        if f.get('res'):
            nr = _res_from(f, x.get('res'))
            if nr is None:
                return err('نتیجه نامعتبر است')
            upd['res'] = nr
        action = ('تایید نتیجه و ارسال به مشتری' if to == 'cust'
                  else 'عودت نتیجه به مسئول آزمون')
    elif role == 'off' and fr == 'offR':
        if to == 'supR':
            if f.get('res'):
                nr = _res_from(f, x.get('res'))
                if nr is None:
                    return err('نتیجه نامعتبر است')
                upd['res'] = nr
            action = 'تایید نتیجه و ارسال به سرپرست'
        else:
            a = s(f.get('analyst'), 120) or x.get('analyst')
            au = analyst_username(a)
            if not au:
                return err('کارشناس نامعتبر است')
            clear_result(x, 'عودت نتیجه برای اصلاح')
            upd = {'analyst': a, 'analyst_user': au, 'res': None}
            action = f'رد نتیجه و ارجاع مجدد به {a}'
    elif role == 'an' and fr == 'an':
        nr = _res_from(f)
        if nr is None:
            return err('نتیجه نامعتبر است')
        upd = {'res': nr,
               'analyst': x.get('analyst') or u['name'],
               'analyst_user': x.get('analyst_user') or u['u']}
        action = 'ثبت نتیجه آزمون'

    if not action:
        return err('عملیات نامعتبر است')

    x.update(upd)
    x.pop('id', None)
    x.pop('st', None)
    x.pop('by', None)
    x['log'] = (x.get('log') or [])[-200:]
    x['log'].append(f'{now()} — {action}{(" | " + note) if note else ""} ({LABEL[u["role"]]}: {u["name"]})')
    if note:
        x['lastNote'] = note
    if fr == 'cust' and to in ('sup', 'done'):
        x.pop('repeat', None) if to == 'done' else None
    ts = now()
    customer = x.get('customer') or x.get('byName') or x.get('ext') or ''
    analyst = x.get('analyst') or ''
    au = x.get('analyst_user') or ''
    res = x.get('res') or {}
    db().execute('''update requests set st=?,data=?,batch=?,test=?,customer_name=?,analyst=?,
                    analyst_user=?,prio=?,req_no=?,has_result=?,result_final=?,result_date=?,updated_at=? where id=?''',
                 (to, json.dumps(x, ensure_ascii=False), s(x.get('batch'), 200), s(x.get('test'), 200),
                  s(customer, 200), s(analyst, 200), s(au, 64),
                  x.get('prio') if x.get('prio') in PRIORITIES else 'عادی',
                  s(x.get('req_no'), 100),
                  1 if res else 0, res.get('final'), res.get('date'), ts, i))
    add_event(i, u['u'], u['role'], action, note or ('وضعیت جدید: ' + STN[to]))
    db().commit()

    # اعلان‌ها
    ex = u['u']
    if to == 'sup':
        if fr == 'off':
            notify(role_users('sup'), f'درخواست #{i}: تحویل نمونه تایید نشد و برای تعیین تکلیف عودت شد.', i, exclude=ex)
        else:
            notify(role_users('sup'), f'درخواست #{i} در انتظار بررسی سرپرست است.', i, exclude=ex)
    elif to == 'off':
        notify(role_users('off'), f'درخواست #{i} برای ارجاع به کارشناس در کارتابل شماست.', i, exclude=ex)
    elif to == 'an':
        target = analyst_username(x.get('analyst'))
        if target:
            notify([target], f'درخواست #{i} به شما ارجاع شد.', i, exclude=ex)
    elif to == 'offR':
        notify(role_users('off'), f'نتیجه درخواست #{i} آماده بررسی است.', i, exclude=ex)
        # آلارم مشتری مربوطه پس از ثبت داده/نتیجه جدید
        if r['by'] and r['by'] != 'ext':
            notify([r['by']], f'نتیجه اولیه درخواست #{i} ثبت شد و در حال بررسی است.', i, exclude=ex)
    elif to == 'supR':
        notify(role_users('sup'), f'نتیجه درخواست #{i} برای تایید نهایی آماده است.', i, exclude=ex)
    elif to == 'cust':
        notify([r['by']], f'نتیجه درخواست #{i} آماده است؛ لطفاً مشاهده و تایید کنید.', i, exclude=ex)
    elif to == 'done':
        notify(role_users('sup'), f'مشتری نتیجه درخواست #{i} را تایید و بایگانی کرد.', i, exclude=ex)
    elif to == 'draft' and fr in ('sup', 'off', 'offR'):
        notify([r['by']], f'درخواست #{i} برای اصلاح/تکمیل به شما عودت شد.', i, exclude=ex)
    return jsonify(ok=True, status=to)


@app.get('/api/stats')
def stats():
    u = g.u
    clause, params = scope_for(u)
    rows = db().execute(f'select st,count(*) c from requests where {clause} group by st', params).fetchall()
    counts = {r['st']: r['c'] for r in rows}
    total = sum(counts.values())
    urgent = db().execute(
        f"select count(*) c from requests where {clause} and prio='فوری' and st<>'done'", params).fetchone()['c']
    if u['role'] == 'sup':
        awaiting = counts.get('sup', 0) + counts.get('supR', 0)
    elif u['role'] == 'off':
        awaiting = counts.get('off', 0) + counts.get('offR', 0)
    elif u['role'] == 'an':
        awaiting = counts.get('an', 0)
    else:
        awaiting = counts.get('cust', 0) + counts.get('draft', 0)
    recent = db().execute(
        f'''select * from requests where {clause}
            order by updated_at desc, id desc limit 6''', params).fetchall()
    return jsonify(total=total, done=counts.get('done', 0), urgent=urgent, awaiting=awaiting,
                   by_status=counts, recent=[item(r) for r in recent])


EXPORT_HEADERS = ['شماره', 'وضعیت', 'مشتری', 'بچ', 'آزمون', 'استاندارد', 'اولویت', 'کارشناس',
                  'نتیجه نهایی', 'واحد', 'تاریخ ثبت', 'آخرین تغییر', 'توضیحات']


def export_data(u, args):
    where, params = build_filters(u, args)
    rows = db().execute(
        f'select * from requests where {where} order by id desc limit 10000', params).fetchall()
    out = []
    for r in rows:
        x = item(r)
        res = x.get('res') or {}
        out.append([r['id'], STN.get(r['st'], r['st']), x.get('customer', ''), x.get('batch', ''),
                    x.get('test', ''), x.get('testStd', ''), x.get('prio', ''), x.get('analyst', ''),
                    res.get('final', ''), x.get('testUnit', ''), jdate(r['created_at']),
                    jdate(r['updated_at']), (x.get('note') or '').replace('\n', ' ')])
    # جلوگیری از تزریق فرمول در Excel/CSV (مقادیر شروع‌شده با = + - @)
    return [[("'" + v if isinstance(v, str) and v[:1] in ('=', '+', '-', '@', '\t', '\r') else v)
             for v in row] for row in out]


@app.get('/api/export')
def export_csv():
    rows = export_data(g.u, request.args)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=';', lineterminator='\r\n')
    w.writerow(EXPORT_HEADERS)
    for row in rows:
        w.writerow(row)
    data = '\ufeff' + buf.getvalue()
    fn = f'kimiaran-requests-{jnow()}.csv'
    return Response(data, mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{fn}"'})


@app.get('/api/export.xlsx')
def export_xlsx():
    rows = export_data(g.u, request.args)
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except Exception:
        return export_csv()
    wb = Workbook()
    ws = wb.active
    ws.title = 'درخواست‌ها'
    ws.sheet_view.rightToLeft = True
    head_fill = PatternFill('solid', fgColor='0B6E6E')
    head_font = Font(name='Tahoma', bold=True, color='FFFFFF', size=10)
    thin = Side(style='thin', color='D6E0DE')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws.append(EXPORT_HEADERS)
    for c in ws[1]:
        c.fill = head_fill
        c.font = head_font
        c.alignment = Alignment(horizontal='center', vertical='center')
        c.border = border
    for row in rows:
        ws.append(row)
    widths = [8, 22, 24, 16, 18, 16, 10, 18, 12, 10, 19, 19, 40]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = Font(name='Tahoma', size=9)
            c.border = border
            c.alignment = Alignment(horizontal='right', vertical='center', wrap_text=(c.column == 13))
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = f'A1:{get_column_letter(len(EXPORT_HEADERS))}{ws.max_row}'
    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)
    fn = f'kimiaran-requests-{jnow()}.xlsx'
    return Response(bio.getvalue(),
                    mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{fn}"'})


# ---------------------------------------------------------------------------
# پیوست‌ها
# ---------------------------------------------------------------------------
def safe_part(v, fallback='-'):
    """نام ایمن برای استفاده در مسیر پوشه/فایل."""
    t = s(v, 120).strip()
    t = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '-', t)
    t = re.sub(r'\s+', ' ', t).strip('. ')
    return t[:60] or fallback


def upload_rel_path(x, orig):
    """مسیر بایگانی: uploads/<مشتری>/<سال-ماه شمسی>/<آزمون>/<بچ یا تاریخ>_<نام فایل>"""
    n = _lab_now()
    jy, jm, _ = g2j(n.year, n.month, n.day)
    customer = safe_part(x.get('customer') or x.get('byName') or 'unknown', 'unknown')
    test = safe_part(x.get('test') or 'general', 'general')
    tag = safe_part(x.get('batch') or jnow(), 'file')
    name = safe_part(orig, 'file')
    parts = [customer, f'{jy:04d}-{jm:02d}', test, f'{tag}_{name}']
    return '/'.join(parts)


def file_path(stored):
    rel = str(stored or '').replace('\\', '/').lstrip('/')
    root = os.path.abspath(UPLOAD_DIR)
    p = os.path.abspath(os.path.join(root, rel))
    if p != root and not p.startswith(root + os.sep):
        return None
    return p


@app.post('/api/requests/<int:i>/files')
def file_upload(i):
    u = g.u
    r = get_request(i)
    if not r:
        return err('یافت نشد', 404)
    if not can_view(u, r):
        return err('دسترسی ندارید', 403)
    f = request.files.get('file')
    if not f or not f.filename:
        return err('فایلی انتخاب نشده است')
    orig = os.path.basename(f.filename)[:200]
    ext = os.path.splitext(orig)[1].lower()
    if ext not in ALLOWED_EXT:
        return err('این نوع فایل مجاز نیست (PDF، تصویر، اکسل، ورد، CSV، TXT، ZIP)')
    x = item(r)
    rel = upload_rel_path(x, orig)
    stored = rel
    path = file_path(stored)
    if path and os.path.exists(path):
        base, fext = os.path.splitext(rel)
        stored = f'{base}_{uuid.uuid4().hex[:6]}{fext}'
        path = file_path(stored)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    f.save(path)
    size = os.path.getsize(path)
    if size > FILE_MAX:
        try:
            os.remove(path)
        except Exception:
            pass
        return err(f'حجم فایل بیش از {MAX_FILE_MB} مگابایت است', 413)
    if size == 0:
        try:
            os.remove(path)
        except Exception:
            pass
        return err('فایل خالی است')
    mime = f.mimetype or mimetypes.guess_type(orig)[0] or 'application/octet-stream'
    db().execute('insert into files(request_id,stored,orig,mime,size,by,created_at) values(?,?,?,?,?,?,?)',
                 (i, stored, orig, s(mime, 120), size, u['u'], now()))
    add_event(i, u['u'], u['role'], 'پیوست فایل', orig)
    db().commit()
    return jsonify(ok=True)


@app.get('/api/files/<int:fid>')
def file_download(fid):
    u = g.u
    f = db().execute('select * from files where id=?', (fid,)).fetchone()
    if not f:
        return err('فایل یافت نشد', 404)
    r = get_request(f['request_id'])
    if not r or not can_view(u, r):
        return err('دسترسی ندارید', 403)
    path = file_path(f['stored'])
    if not path or not os.path.exists(path):
        return err('فایل روی سرور موجود نیست', 404)
    return send_file(path, as_attachment=True, download_name=f['orig'],
                     mimetype='application/octet-stream')


@app.delete('/api/files/<int:fid>')
def file_delete(fid):
    u = g.u
    f = db().execute('select * from files where id=?', (fid,)).fetchone()
    if not f:
        return err('فایل یافت نشد', 404)
    r = get_request(f['request_id'])
    if not r or not can_view(u, r):
        return err('دسترسی ندارید', 403)
    if u['role'] != 'sup' and f['by'] != u['u']:
        return err('فقط بارگذارنده یا سرپرست می‌تواند حذف کند', 403)
    db().execute('delete from files where id=?', (fid,))
    add_event(f['request_id'], u['u'], u['role'], 'حذف پیوست', f['orig'])
    db().commit()
    try:
        p = file_path(f['stored'])
        if p and os.path.exists(p):
            os.remove(p)
    except Exception:
        pass
    return jsonify(ok=True)


# ---------------------------------------------------------------------------
# گفتگو
# ---------------------------------------------------------------------------
@app.post('/api/requests/<int:i>/messages')
def message_add(i):
    u = g.u
    r = get_request(i)
    if not r:
        return err('یافت نشد', 404)
    if not can_converse(u, r):
        return err('دسترسی ندارید', 403)
    d = jbody()
    text = s(d.get('text'), 3000).strip()
    if not text:
        return err('متن پیام خالی است')
    internal = 1 if (u['role'] in STAFF and d.get('internal')) else 0
    db().execute('insert into messages(request_id,author,role,text,internal,created_at) values(?,?,?,?,?,?)',
                 (i, u['u'], u['role'], text, internal, now()))
    add_event(i, u['u'], u['role'], 'یادداشت داخلی' if internal else 'پیام در گفتگو',
              text[:200])
    db().commit()
    if not internal:
        if u['role'] in CUST:
            notify(role_users('off') + role_users('sup'), f'پیام جدید مشتری در درخواست #{i}', i, exclude=u['u'])
        else:
            targets = [r['by']]
            if r['analyst_user']:
                targets.append(r['analyst_user'])
            notify(targets, f'پیام جدید در درخواست #{i}', i, exclude=u['u'])
    return jsonify(ok=True)


# ---------------------------------------------------------------------------
# اعلان‌ها
# ---------------------------------------------------------------------------
@app.get('/api/notifications')
def notifications_list():
    u = g.u
    rows = db().execute('select * from notifications where user=? order by id desc limit 100', (u['u'],)).fetchall()
    unread = db().execute('select count(*) c from notifications where user=? and read=0', (u['u'],)).fetchone()['c']
    return jsonify(items=[{'id': r['id'], 'text': r['text'], 'request_id': r['request_id'],
                           'read': bool(r['read']), 'at': r['created_at']} for r in rows],
                   unread=unread)


@app.post('/api/notifications/read')
def notifications_read():
    u = g.u
    d = jbody()
    if d.get('id'):
        db().execute('update notifications set read=1 where id=? and user=?', (d.get('id'), u['u']))
    else:
        db().execute('update notifications set read=1 where user=?', (u['u'],))
    db().commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------------------
# صورتحساب
# ---------------------------------------------------------------------------
@app.get('/api/invoices')
def invoices_list():
    u = g.u
    if u['role'] == 'sup':
        rows = db().execute('''select i.*,r.batch,r.test from invoices i
                               left join requests r on r.id=i.request_id order by i.id desc''').fetchall()
    elif u['role'] in CUST:
        rows = db().execute('''select i.*,r.batch,r.test from invoices i
                               join requests r on r.id=i.request_id
                               where r.by=? order by i.id desc''', (u['u'],)).fetchall()
    else:
        return err('دسترسی ندارید', 403)
    return jsonify(items=[dict(r) for r in rows])


@app.post('/api/invoices')
def invoice_add():
    e = require('sup')
    if e:
        return e
    d = jbody()
    rid = d.get('request_id')
    r = get_request(int(rid)) if str(rid or '').isdigit() else None
    if not r:
        return err('درخواست یافت نشد', 404)
    amount = as_float(d.get('amount'))
    if amount is None or amount < 0:
        return err('مبلغ نامعتبر است')
    x = item(r)
    if r['by'] != 'ext':
        return err('طبق سناریو، پیش‌فاکتور فقط برای مشتریان خارج از سامانه صادر می‌شود')
    note = s(d.get('note'), 500)
    ts = now()
    cur = db().execute('insert into invoices(request_id,customer,amount,status,note,created_at) values(?,?,?,?,?,?)',
                       (r['id'], x.get('customer') or '', amount, 'unpaid', note, ts))
    add_event(r['id'], g.u['u'], g.u['role'], 'صدور پیش‌فاکتور', f'{amount:,.0f} ریال')
    archive_invoice(cur.lastrowid)
    db().commit()
    return jsonify(ok=True, id=cur.lastrowid)


@app.put('/api/invoices/<int:iid>')
def invoice_update(iid):
    e = require('sup')
    if e:
        return e
    inv = db().execute('select * from invoices where id=?', (iid,)).fetchone()
    if not inv:
        return err('صورتحساب یافت نشد', 404)
    d = jbody()
    status = d.get('status', inv['status'])
    if status not in ('unpaid', 'paid', 'canceled'):
        return err('وضعیت نامعتبر است')
    amount = as_float(d.get('amount'), inv['amount'])
    note = s(d.get('note', inv['note']), 500)
    paid_at = now() if status == 'paid' else None
    db().execute('update invoices set amount=?,status=?,note=?,paid_at=? where id=?',
                 (amount, status, note, paid_at, iid))
    if inv['request_id']:
        add_event(inv['request_id'], g.u['u'], g.u['role'],
                  'به‌روزرسانی صورتحساب', f'وضعیت: {status} — مبلغ: {amount:,.0f}')
    archive_invoice(iid)
    db().commit()
    return jsonify(ok=True)


@app.delete('/api/invoices/<int:iid>')
def invoice_delete(iid):
    e = require('sup')
    if e:
        return e
    inv = db().execute('select * from invoices where id=?', (iid,)).fetchone()
    if not inv:
        return err('یافت نشد', 404)
    db().execute('delete from invoices where id=?', (iid,))
    db().commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------------------
# گزارش‌های چاپی
# ---------------------------------------------------------------------------
def h(v):
    return html.escape('' if v is None else str(v))


def print_shell(title, body):
    return f'''<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{h(title)}</title>
<link href="https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;600;800&display=swap" rel="stylesheet">
<style>
*{{box-sizing:border-box}}body{{font:14px/1.8 Vazirmatn,Tahoma,sans-serif;color:#14262b;margin:0;background:#eef3f2}}
.page{{max-width:820px;margin:24px auto;background:#fff;padding:34px 40px;border:1px solid #d6e0de;border-radius:10px}}
.head{{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px solid #0b6e6e;padding-bottom:14px;margin-bottom:18px}}
.brand{{font-size:22px;font-weight:800;color:#0b6e6e}}.sub{{color:#5d7279;font-size:12px}}
table{{width:100%;border-collapse:collapse;margin:12px 0}}th,td{{border:1px solid #cfdad8;padding:7px 9px;text-align:right}}
th{{background:#e8f3f2;font-size:12px;color:#0b6e6e}}td{{font-size:13px}}
.meta{{display:grid;grid-template-columns:1fr 1fr;gap:6px 24px;margin:14px 0}}
.meta div{{display:flex;gap:8px;font-size:13px}}.meta b{{color:#5d7279;font-weight:600;min-width:110px}}
.badge{{display:inline-block;border:1px solid #0b6e6e;color:#0b6e6e;border-radius:20px;padding:1px 10px;font-size:12px}}
.naci{{display:flex;flex-direction:column;align-items:center;justify-content:center;width:72px;height:72px;border:2px solid #0b6e6e;border-radius:50%;color:#0b6e6e;line-height:1.1;margin-inline-start:14px}}
.naci b{{font-size:16px;letter-spacing:1px}}.naci span{{font-size:8px;text-align:center}}
.iso{{border-color:#a15c00;color:#a15c00}}
.sign{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:20px;margin-top:42px;text-align:center;font-size:12px;color:#5d7279}}
.sign div{{border-top:1px dashed #9fb5b2;padding-top:8px}}
.note{{background:#f6f9f8;border-right:3px solid #0b6e6e;padding:10px 14px;font-size:13px;margin:14px 0}}
.foot{{margin-top:26px;border-top:1px solid #d6e0de;padding-top:10px;font-size:11px;color:#5d7279;display:flex;justify-content:space-between}}
.btn{{display:inline-block;background:#0b6e6e;color:#fff;text-decoration:none;padding:8px 18px;border-radius:6px;font-size:13px}}
.toolbar{{max-width:820px;margin:16px auto -8px;text-align:left}}
@media print{{body{{background:#fff}}.page{{margin:0;border:0;border-radius:0;max-width:none;padding:0}}
.toolbar{{display:none}}@page{{size:A4;margin:14mm}}}}
</style></head><body>
<div class="toolbar"><button class="btn" data-print type="button">چاپ / ذخیره PDF</button></div>
<div class="page">{body}</div>
<script src="/print.js"></script>
</body></html>'''


@app.get('/request/<int:i>/print')
def request_print(i):
    u = me()
    if not u:
        return Response('ابتدا وارد شوید', 401, mimetype='text/plain')
    r = get_request(i)
    if not r or not can_view(u, r):
        return Response('دسترسی ندارید', 403, mimetype='text/plain')
    x = item(r)
    res = x.get('res') or {}
    params = res.get('params') or []
    unit = x.get('testUnit') or ''
    unc = res.get('unc') or x.get('testUnc') or ''
    acc = x.get('testRange') or ''
    if params:
        rows = ''.join(
            f'<tr><td>{fa_digits(i + 1)}</td><td>{h(p.get("n"))}</td><td>{num_fa(p.get("v"))}</td>'
            f'<td>{h(unit)}</td><td>{h(unc)}</td><td>{h(acc)}</td></tr>'
            for i, p in enumerate(params))
    else:
        rows = (f'<tr><td>۱</td><td>نتیجه نهایی</td><td>{num_fa(res.get("final"))}</td>'
                f'<td>{h(unit)}</td><td>{h(unc)}</td><td>{h(acc)}</td></tr>')
    events = db().execute("select * from events where request_id=? order by id", (i,)).fetchall()
    timeline = ''.join(
        f'<tr><td>{h(jdate(e["at"]))}</td><td>{h(LABEL.get(e["role"], e["role"]))} — {h(e["actor"])}</td>'
        f'<td>{h(e["action"])}{(" — " + h(e["detail"])) if e["detail"] else ""}</td></tr>'
        for e in events)
    iso_badge = ('<div class="badge iso" style="margin-top:6px">ISO/IEC 17025</div>'
                 if x.get('testIso') else '')
    body = f'''
<div class="head"><div style="display:flex;align-items:center;gap:14px">
<div><div class="brand">آزمایشگاه کیمیاآران</div>
<div class="sub">گزارش رسمی نتیجه آزمون — سامانه LIMS</div></div>
<div class="naci" title="NACI"><b>NACI</b><span>مرکز ملی تایید صلاحیت<br>آزمایشگاه‌های ایران</span></div>
</div>
<div style="text-align:left"><div class="badge">{h(STN.get(r["st"], r["st"]))}</div>
{iso_badge}
<div class="sub" style="margin-top:6px">شماره گزارش: <b>{fa_digits(r["id"])}</b></div></div></div>
<div class="meta">
<div><b>مشتری / واحد</b>{h(x.get("customer") or x.get("byName"))}</div>
<div><b>شماره درخواست مشتری</b>{h(x.get("req_no") or "—")}</div>
<div><b>بچ نامبر</b>{h(x.get("batch_full") or x.get("batch"))}</div>
<div><b>آزمون</b>{h(x.get("test"))}{(" (" + h(x.get("testAbbr")) + ")") if x.get("testAbbr") else ""}</div>
<div><b>نام علمی آزمون</b>{h(x.get("testSci") or "—")}</div>
<div><b>استاندارد</b>{h(x.get("testStd"))}</div>
<div><b>تعداد نمونه</b>{h(x.get("ns") or "—")}</div>
<div><b>تاریخ ثبت</b>{h(jdate(r["created_at"]))}</div>
<div><b>کارشناس</b>{h(x.get("analyst"))}</div>
<div><b>تاریخ نتیجه</b>{h(jdate(res.get("date")))}</div>
<div><b>شرایط محیطی</b>{h(res.get("env") or x.get("testEnv"))}</div>
<div><b>تحویل نمونه</b>{h(x.get("delivery") or "—")}</div>
<div><b>فرمت گزارش</b>{h(x.get("fmt") or "رسمی")}</div>
<div><b>عدم قطعیت اندازه‌گیری</b>{h(unc or "—")}</div>
<div><b>محدوده پذیرش</b>{h(acc or "—")}</div>
<div><b>تاریخ تحویل نمونه</b>{h(jdate(x.get("due")) if x.get("due") else "—")}</div>
</div>
<table><tr><th>#</th><th>پارامتر اندازه‌گیری</th><th>نتیجه</th><th>واحد</th><th>عدم قطعیت</th><th>محدوده پذیرش</th></tr>{rows}
<tr><th colspan="2">نتیجه نهایی</th><th colspan="4">{num_fa(res.get("final"))} {h(unit)}</th></tr></table>
{f'<div class="note"><b>توضیحات مشتری:</b> {h(x.get("note"))}</div>' if x.get("note") else ""}
{f'<div class="note"><b>شرایط انجام آزمون:</b> {h(x.get("cond"))}</div>' if x.get("cond") else ""}
{f'<div class="note"><b>توضیحات مسئول آزمون:</b> {h(x.get("onote"))}</div>' if x.get("onote") else ""}
{f'<div class="note"><b>توضیحات کارشناس:</b> {h(res.get("anote"))}</div>' if res.get("anote") else ""}
<table><tr><th>زمان</th><th>نقش / کاربر</th><th>اقدام</th></tr>{timeline}</table>
<div class="sign"><div>کارشناس آزمون<br>{h(x.get("analyst"))}</div>
<div>مسئول آزمون<br>{h("")}</div><div>سرپرست آزمایشگاه<br>{h("")}</div></div>
<div class="foot"><span>این گزارش از سامانه ثبت و پیگیری آزمون کیمیاآران صادر شده است.</span>
<span>تاریخ چاپ: {h(jdate(now()))}</span></div>'''
    return Response(print_shell(f'گزارش نتیجه آزمون #{i}', body), mimetype='text/html')


@app.get('/invoice/<int:iid>/print')
def invoice_print(iid):
    u = me()
    if not u:
        return Response('ابتدا وارد شوید', 401, mimetype='text/plain')
    inv = db().execute('select * from invoices where id=?', (iid,)).fetchone()
    if not inv:
        return Response('یافت نشد', 404, mimetype='text/plain')
    r = get_request(inv['request_id']) if inv['request_id'] else None
    if u['role'] == 'sup':
        pass
    elif u['role'] in CUST and r and r['by'] == u['u']:
        pass
    else:
        return Response('دسترسی ندارید', 403, mimetype='text/plain')
    x = item(r) if r else {}
    return Response(invoice_document(dict(inv), x), mimetype='text/html')


def invoice_document(inv, x):
    status = {'unpaid': 'پرداخت نشده', 'paid': 'پرداخت شده', 'canceled': 'لغو شده'}.get(inv['status'], inv['status'])
    body = f'''
<div class="head"><div><div class="brand">آزمایشگاه کیمیاآران</div>
<div class="sub">پیش‌فاکتور / صورتحساب خدمات آزمون (مشتری خارج از سامانه)</div></div>
<div style="text-align:left"><div class="sub">شماره سند</div><div style="font-size:20px;font-weight:800">{inv["id"]}</div></div></div>
<div class="meta"><div><b>مشتری</b>{h(inv["customer"])}</div><div><b>تاریخ صدور</b>{h(jdate(inv["created_at"]))}</div>
<div><b>درخواست</b>{h("#" + str(inv["request_id"] or "-"))}</div><div><b>وضعیت</b>{h(status)}</div>
<div><b>بچ نامبر</b>{h(x.get("batch"))}</div><div><b>آزمون</b>{h(x.get("test"))}</div></div>
<table><tr><th>شرح</th><th>مبلغ (ریال)</th></tr>
<tr><td>خدمات آزمون {h(x.get("test"))} — بچ {h(x.get("batch"))}</td><td>{num_fa(inv["amount"], 0)}</td></tr>
<tr><th>جمع کل</th><th>{num_fa(inv["amount"], 0)} ریال</th></tr></table>
{f'<div class="note">{h(inv["note"])}</div>' if inv["note"] else ""}
<div class="sign"><div>مهر و امضای آزمایشگاه</div><div>مشتری</div><div>واحد مالی</div></div>
<div class="foot"><span>سامانه آزمایشگاه کیمیاآران</span><span>{h(jdate(now()))}</span></div>'''
    return print_shell(f'صورتحساب #{inv["id"]}', body)


def archive_invoice(iid):
    """ذخیره نسخه HTML بایگانی پیش‌فاکتور در uploads/_invoices/<سال-ماه>/."""
    inv = db().execute('select * from invoices where id=?', (iid,)).fetchone()
    if not inv:
        return ''
    r = get_request(inv['request_id']) if inv['request_id'] else None
    x = item(r) if r else {}
    doc = invoice_document(dict(inv), x)
    n = _lab_now()
    jy, jm, _ = g2j(n.year, n.month, n.day)
    rel = f'_invoices/{jy:04d}-{jm:02d}/invoice-{iid}.html'
    path = file_path(rel)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(doc)
        db().execute('update invoices set archived=? where id=?', (rel, iid))
        return rel
    except Exception as e:
        print('invoice archive error:', e)
        return ''


# ---------------------------------------------------------------------------
init()

if __name__ == '__main__':
    app.run(host=os.environ.get('HOST', '127.0.0.1'),
            port=int(os.environ.get('PORT', 8000)),
            debug=os.environ.get('FLASK_DEBUG') == '1')
