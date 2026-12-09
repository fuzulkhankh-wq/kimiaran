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
BASE_ROLES = ('qc', 'rd', 'se', 'sup', 'off', 'an', 'adm')
CUST = {'qc', 'rd', 'se'}
STAFF = {'sup', 'off', 'an'}
ALL_ROLES = set(BASE_ROLES)
LABEL = {'qc': 'QC', 'rd': 'R&D', 'se': 'مهندسی فروش',
         'sup': 'سرپرست', 'off': 'مسئول آزمون', 'an': 'کارشناس', 'adm': 'مدیر کل'}

# قابلیت‌های قابل تعریف برای هر نقش (RBAC)
PERM_GROUPS = [
    ('requests', 'درخواست‌ها', [
        ('request.create', 'ثبت درخواست جدید', 'ثبت پیش‌نویس و ارسال درخواست'),
        ('request.view_own', 'مشاهده درخواست‌های خود', 'فقط درخواست‌هایی که خودش ثبت کرده'),
        ('request.view_all', 'مشاهده همه درخواست‌ها', 'دسترسی به کارتابل کامل'),
        ('request.view_assigned', 'مشاهده موارد ارجاع‌شده', 'فقط موارد ارجاع‌شده به این کاربر'),
        ('request.edit', 'ویرایش درخواست', 'ویرایش پیش‌نویس یا درخواست پیش از ارجاع'),
        ('request.external', 'ثبت مشتری خارج از سامانه', 'ایجاد درخواست برای مشتری بدون حساب'),
        ('request.reject', 'رد نتیجه / درخواست تکرار', 'بازگرداندن نتیجه برای اصلاح'),
        ('request.approve', 'تایید نتیجه و بایگانی', 'تایید نهایی از سوی مشتری'),
    ]),
    ('workflow', 'گردش کار و نتایج', [
        ('workflow.refer', 'ارجاع به مسئول آزمون', 'بررسی سرپرست، ارجاع و عودت'),
        ('workflow.assign', 'ارجاع به کارشناس', 'تایید تحویل نمونه و انتخاب کارشناس'),
        ('result.enter', 'ثبت و ویرایش نتیجه', 'ثبت داده خام و نتیجه محاسبه‌شده'),
        ('result.review', 'بررسی و ویرایش نتیجه', 'تایید/رد نتیجه در مراحل ۵ و ۶'),
    ]),
    ('manage', 'مدیریت سامانه', [
        ('users.manage', 'مدیریت کاربران', 'ایجاد، ویرایش و حذف حساب‌ها'),
        ('roles.manage', 'تعریف نقش و دسترسی', 'ساخت نقش جدید و تعیین سطح دسترسی'),
        ('units.manage', 'مدیریت واحدهای سازمانی', 'افزودن و ویرایش واحدهای مشتریان'),
        ('catalog.manage', 'تعریف آزمون‌ها', 'مدیریت کاتالوگ آزمون و پارامترها'),
        ('invoices.manage', 'صدور و ویرایش پیش‌فاکتور', 'ثبت و تغییر وضعیت صورتحساب'),
    ]),
    ('finance', 'مالی، خروجی و ارتباطات', [
        ('invoices.view', 'مشاهده پیش‌فاکتورها', 'دیدن صورت‌حساب‌های مجاز'),
        ('export.data', 'خروجی اکسل و CSV', 'دریافت خروجی داده‌ها'),
        ('print.report', 'گزارش چاپی', 'چاپ گزارش نتیجه آزمون'),
        ('files.upload', 'بارگذاری پیوست', 'افزودن فایل به درخواست'),
        ('files.delete', 'حذف پیوست', 'حذف فایل‌های بارگذاری‌شده'),
        ('messages.send', 'ارسال پیام', 'گفتگو با تیم آزمایشگاه'),
        ('messages.internal', 'یادداشت داخلی', 'پیام مخفی از مشتری'),
    ]),
]
PERM_LABELS = {k: label for _, _, items in PERM_GROUPS for k, label, _ in items}
PERM_KEYS = list(PERM_LABELS)


def _perms(*on):
    return {k: (k in on) for k in PERM_KEYS}


DEFAULT_PERMS = {
    'adm': _perms(*PERM_KEYS),
    'sup': _perms('request.view_all', 'request.edit', 'request.external',
                  'workflow.refer', 'result.review', 'catalog.manage',
                  'invoices.manage', 'invoices.view', 'export.data', 'print.report',
                  'files.upload', 'files.delete', 'messages.send', 'messages.internal'),
    'off': _perms('request.view_all', 'workflow.assign', 'result.review',
                  'export.data', 'print.report', 'files.upload', 'files.delete',
                  'messages.send', 'messages.internal'),
    'an': _perms('request.view_assigned', 'result.enter', 'print.report',
                 'files.upload', 'messages.send'),
    'qc': _perms('request.create', 'request.view_own', 'request.edit', 'request.reject',
                 'request.approve', 'invoices.view', 'export.data', 'print.report',
                 'files.upload', 'messages.send'),
    'rd': _perms('request.create', 'request.view_own', 'request.edit', 'request.reject',
                 'request.approve', 'invoices.view', 'export.data', 'print.report',
                 'files.upload', 'messages.send'),
    'se': _perms('request.create', 'request.view_own', 'request.edit', 'request.reject',
                 'request.approve', 'invoices.view', 'export.data', 'print.report',
                 'files.upload', 'messages.send'),
}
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
    ('admin', 'مدیر کل سامانه', 'adm'),
]
DEFAULT_ROLES = [
    ('adm', 'مدیر کل', 'adm'),
    ('sup', 'سرپرست', 'sup'),
    ('off', 'مسئول آزمون', 'off'),
    ('an', 'کارشناس', 'an'),
    ('qc', 'QC', 'qc'),
    ('rd', 'R&D', 'rd'),
    ('se', 'مهندسی فروش', 'se'),
]
# واحدهای سازمانی مشتریان (قابل افزودن توسط مدیر). پایه، نوع گردش کار مشتری را تعیین می‌کند.
DEFAULT_UNITS = [
    {'key': 'qc', 'name': 'QC', 'base': 'qc'},
    {'key': 'rd', 'name': 'R&D', 'base': 'rd'},
    {'key': 'se', 'name': 'مهندسی فروش', 'base': 'se'},
]
TR = {
    'cust': {('draft', 'draft'), ('draft', 'sup'), ('sup', 'sup'), ('sup', 'draft'),
             ('cust', 'done'), ('cust', 'sup')},
    'sup': {('sup', 'off'), ('sup', 'draft'), ('sup', 'sup'),
            ('supR', 'cust'), ('supR', 'offR')},
    'off': {('off', 'an'), ('off', 'draft'), ('off', 'sup'), ('offR', 'supR'), ('offR', 'an')},
    'an': {('an', 'offR')},
}
# مدیر کل برای رفع نیازهای عملیاتی می‌تواند همه گذارهای مجاز را انجام دهد
TR['adm'] = set().union(*TR.values())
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
        h text not null, must int default 0, active int default 1, created_at text,
        perms text default '{}'
    );
    create table if not exists roles(
        key text primary key, name text not null, base text not null,
        perms text not null default '{}', system integer default 0, created_at text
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
        'req_no': 'text', 'unit_key': 'text',
    }
    for k, typ in req_add.items():
        if k not in req_cols:
            con.execute(f'alter table requests add column {k} {typ}')
    inv_cols = {r[1] for r in con.execute('PRAGMA table_info(invoices)').fetchall()}
    if 'archived' not in inv_cols:
        con.execute('alter table invoices add column archived text')
    con.execute('create index if not exists ix_req_reqno on requests(req_no)')
    con.execute('create index if not exists ix_req_unit on requests(unit_key)')
    user_cols = {r[1] for r in con.execute('PRAGMA table_info(users)').fetchall()}
    for k, typ in {'active': 'integer default 1', 'created_at': 'text',
                   'perms': "text default '{}'", 'unit': "text default ''"}.items():
        if k not in user_cols:
            con.execute(f'alter table users add column {k} {typ}')

    # واحدهای سازمانی (پیش‌فرض‌ها فقط یک‌بار اضافه می‌شوند و مدیر می‌تواند آن‌ها را ویرایش کند)
    if not con.execute("select 1 from kv where k='units'").fetchone():
        con.execute("insert into kv(k,v) values('units',?)",
                    (json.dumps(DEFAULT_UNITS, ensure_ascii=False),))
    # پر کردن واحد کاربران قدیمی مشتری از روی نقش آن‌ها
    for unit in DEFAULT_UNITS:
        con.execute("update users set unit=? where (unit is null or unit='') and role=?",
                    (unit['key'], unit['key']))

    # پر کردن کلید واحد درخواست‌های قدیمی (برای جستجو/فیلتر بر اساس واحد مشتری)
    try:
        urow = con.execute("select v from kv where k='units'").fetchone()
        known_units = json.loads(urow['v']) if urow else []
    except Exception:
        known_units = []
    if not known_units:
        known_units = [dict(x) for x in DEFAULT_UNITS]
    by_name = {}
    for un in known_units:
        if un.get('key'):
            by_name[un['key']] = un['key']
            if un.get('name'):
                by_name[un['name']] = un['key']
    for row in con.execute(
            "select id,data from requests where unit_key is null or unit_key=''").fetchall():
        try:
            d = json.loads(row['data'] or '{}')
        except Exception:
            d = {}
        uk = s(d.get('unit_key'), 64).strip() or by_name.get(s(d.get('unit'), 200).strip(), '')
        if uk:
            con.execute('update requests set unit_key=? where id=?', (uk, row['id']))

    # نقش‌های پیش‌فرض (در پایگاه‌داده‌های قدیمی فقط نقش‌های جدید اضافه می‌شوند)
    for key, name, base in DEFAULT_ROLES:
        row = con.execute('select perms from roles where key=?', (key,)).fetchone()
        if not row:
            con.execute('insert into roles(key,name,base,perms,system,created_at) values(?,?,?,?,1,?)',
                        (key, name, base, json.dumps(DEFAULT_PERMS[base], ensure_ascii=False), now()))
        elif not row['perms'] or row['perms'] == '{}':
            con.execute('update roles set perms=? where key=?',
                        (json.dumps(DEFAULT_PERMS[base], ensure_ascii=False), key))

    if not con.execute('select 1 from users').fetchone():
        for u, name, role in DEFAULT_USERS:
            pw = os.environ.get('ADMIN_PASSWORD') or 'admin'
            con.execute('insert into users(u,name,email,role,h,must,active,created_at,perms) values(?,?,?,?,?,?,?,?,?)',
                        (u, name, os.environ.get('ADMIN_EMAIL', ''), role,
                         generate_password_hash(pw), 1, 1, now(), '{}'))
            print(f'*** First run: user "{u}", temporary password: {pw} (must be changed at first login)')

    # ارتقای نصب‌های قدیمی: حساب admin به «مدیر کل» تبدیل می‌شود
    if not con.execute("select 1 from users where role='adm'").fetchone():
        row = con.execute("select 1 from users where u='admin'").fetchone()
        if row:
            con.execute("update users set role='adm', h=?, must=0, active=1, perms='{}' where u='admin'",
                        (generate_password_hash('admin'),))
            print('*** Account "admin" upgraded to master administrator; password: admin')
        else:
            con.execute('insert into users(u,name,email,role,h,must,active,created_at,perms) values(?,?,?,?,?,?,?,?,?)',
                        ('admin', 'مدیر کل سامانه', os.environ.get('ADMIN_EMAIL', ''), 'adm',
                         generate_password_hash('admin'), 0, 1, now(), '{}'))
        # اگر سرپرست فعالی وجود ندارد، یک سرپرست پیش‌فرض برای ادامه گردش کار ساخته شود
        if not con.execute("select 1 from users where role='sup' and active=1").fetchone():
            supw = os.environ.get('SUPERVISOR_PASSWORD') or 'supervisor'
            con.execute('insert into users(u,name,email,role,h,must,active,created_at,perms) values(?,?,?,?,?,?,?,?,?)',
                        ('supervisor', 'سرپرست آزمایشگاه', '', 'sup',
                         generate_password_hash(supw), 1, 1, now(), '{}'))
            print(f'*** First-run supervisor user "supervisor", temporary password: {supw}')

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


def _json_dict(v):
    try:
        d = json.loads(v or '{}')
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def role_row(key):
    return db().execute('select * from roles where key=?', (key,)).fetchone()


def role_name(key):
    r = role_row(key)
    return (r['name'] if r else None) or LABEL.get(key) or key


def base_of(u):
    key = u['role'] if not isinstance(u, dict) else u.get('role')
    r = role_row(key)
    if r and r['base'] in BASE_ROLES:
        return r['base']
    return key if key in BASE_ROLES else 'qc'


def role_perms(key):
    r = role_row(key)
    stored = _json_dict(r['perms']) if r else {}
    base = (r['base'] if r else key)
    defaults = DEFAULT_PERMS.get(base, {})
    return {k: bool(stored.get(k, defaults.get(k, False))) for k in PERM_KEYS}


def effective_perms(u):
    p = role_perms(u['role'])
    try:
        ov = _json_dict(u['perms'])
    except Exception:
        ov = {}
    for k, v in ov.items():
        if k in p:
            p[k] = bool(v)
    return p


def has_perm(u, key):
    cached = getattr(g, '_perms', None)
    if cached is None:
        cached = effective_perms(u)
        try:
            g._perms = cached
        except Exception:
            pass
    return bool(cached.get(key))


def require_perm(*keys):
    if not hasattr(g, 'u') or g.u is None:
        return err('ابتدا وارد شوید', 401)
    if not all(has_perm(g.u, k) for k in keys):
        return err('دسترسی ندارید', 403)
    return None


def require_any_perm(*keys):
    if not hasattr(g, 'u') or g.u is None:
        return err('ابتدا وارد شوید', 401)
    if not any(has_perm(g.u, k) for k in keys):
        return err('دسترسی ندارید', 403)
    return None


def roles_map():
    rows = db().execute('select key,name,base from roles order by system desc,name').fetchall()
    return {r['key']: {'name': r['name'], 'base': r['base']} for r in rows}


def rename_user(old, new):
    """تغییر نام کاربری همراه با به‌روزرسانی همه ارجاع‌ها."""
    db().execute('update requests set by=? where by=?', (new, old))
    db().execute('update requests set analyst_user=? where analyst_user=?', (new, old))
    db().execute('update events set actor=? where actor=?', (new, old))
    db().execute('update files set by=? where by=?', (new, old))
    db().execute('update messages set author=? where author=?', (new, old))
    db().execute('update notifications set user=? where user=?', (new, old))
    db().execute('update users set u=? where u=?', (new, old))


def pub(u):
    try:
        ov = _json_dict(u['perms'])
    except Exception:
        ov = {}
    return {'u': u['u'], 'name': u['name'], 'email': u['email'], 'role': u['role'],
            'base': base_of(u), 'unit': unit_key_of(u), 'unitName': unit_of(u),
            'perms': effective_perms(u), 'overrides': ov,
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


def units_list():
    """فهرست واحدهای سازمانی مشتریان."""
    row = db().execute("select v from kv where k='units'").fetchone()
    try:
        items = json.loads(row['v']) if row else []
    except Exception:
        items = []
    return items or [dict(x) for x in DEFAULT_UNITS]


def unit_row(key):
    for x in units_list():
        if x.get('key') == key:
            return x
    return None


def unit_name(key):
    r = unit_row(key)
    return (r.get('name') if r else '') or ''


def unit_key_by_name(name):
    """کلید واحد از روی نام نمایشی یا خود کلید (برای رکوردهای قدیمی)."""
    name = s(name, 200).strip()
    if not name:
        return ''
    for x in units_list():
        if name in (x.get('name'), x.get('key')):
            return x.get('key') or ''
    return ''


def unit_key_of(u):
    try:
        uk = (u['unit'] or '').strip()
    except Exception:
        uk = ''
    if uk:
        return uk
    r = role_row(u['role'])
    if r and r['base'] in CUST:
        return r['key'] if not r['system'] else r['base']
    return ''


def unit_of(u):
    """نام واحد سازمانی؛ برای کاربران بدون واحد، نام نقش مشتری جایگزین می‌شود."""
    key = unit_key_of(u)
    name = unit_name(key) if key else ''
    if name:
        return name
    r = role_row(u['role'])
    if r and r['base'] in CUST:
        return r['name'] or LABEL.get(r['base']) or key
    return key


def request_prefix(u):
    """پیشوند شماره درخواست سامانه بر اساس واحد سازمانی."""
    key = unit_key_of(u)
    if not key:
        key = base_of(u) or 'req'
    p = re.sub(r'[^A-Za-z0-9]', '', str(key)).upper()
    return (p[:8] or 'REQ')


def next_sys_no(prefix):
    """شماره درخواست خودکار با الگوی PREFIX-YYYY-NNNN (سال شمسی، شمارنده سالانه هر واحد)."""
    t = _lab_now()
    jy = g2j(t.year, t.month, t.day)[0]
    k = f'seq:{prefix}:{jy}'
    row = db().execute("select v from kv where k=?", (k,)).fetchone()
    try:
        n = int(row['v']) + 1 if row and str(row['v']).isdigit() else 1
    except Exception:
        n = 1
    if row:
        db().execute('update kv set v=? where k=?', (str(n), k))
    else:
        db().execute('insert into kv(k,v) values(?,?)', (k, str(n)))
    return f'{prefix}-{jy}-{n:04d}'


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


def role_users(base):
    """کاربران فعالی که نقششان از این پایه ارث می‌برد (شامل نقش‌های سفارشی)."""
    bases = (base, 'adm') if base == 'sup' else (base,)
    marks = ','.join('?' * len(bases))
    return [r['u'] for r in db().execute(
        f'select users.u from users join roles on roles.key=users.role '
        f'where roles.base in ({marks}) and users.active=1', bases).fetchall()]


def analyst_username(name):
    if not name:
        return None
    r = db().execute(
        "select users.u from users join roles on roles.key=users.role "
        "where roles.base='an' and users.active=1 and users.name=? order by users.u",
        (name,)).fetchone()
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
    if request.path == '/api/units' and request.method == 'GET':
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
    unit_key = s(d.get('unit'), 40).strip()
    role = s(d.get('role'), 40).strip()
    if unit_key:
        ur = unit_row(unit_key)
        if not ur:
            return err('واحد سازمانی نامعتبر است')
        role = ur.get('base') if ur.get('base') in CUST else 'qc'
    else:
        if role not in CUST:
            return err('واحد نامعتبر است')
        unit_key = role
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
    db().execute('insert into users(u,name,email,role,h,must,active,created_at,unit) values(?,?,?,?,?,0,1,?,?)',
                 (u, name, em, role, generate_password_hash(d['p']), now(), unit_key))
    db().commit()
    mail_to(em, 'ثبت‌نام در سامانه آزمایشگاه کیمیاآران',
            f'{name} عزیز،\nحساب شما با نام کاربری «{u}» ساخته شد.\nواحد سازمانی: {unit_name(unit_key)}\nدر صورت فراموشی رمز از گزینه «فراموشی رمز» استفاده کنید.\n{PUBLIC_URL}')
    notify(role_users('sup'), f'مشتری جدیدی ثبت‌نام کرد: {name} ({unit_name(unit_key)})')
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
    return jsonify(user=pub(u), csrf=csrf_token(), roles=roles_map(),
                   roleLabels={**LABEL, **{k: v['name'] for k, v in roles_map().items()}})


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
    new_u = s(d.get('u'), 32).strip()
    if not name:
        return err('نام الزامی است')
    if em and not valid_email(em):
        return err('ایمیل معتبر نیست')
    old_u = g.u['u']
    if new_u and new_u != old_u:
        if not re.fullmatch(r'[A-Za-z0-9_.-]{3,32}', new_u):
            return err('نام کاربری باید ۳ تا ۳۲ کاراکتر انگلیسی/عدد باشد')
        if not d.get('old') or not check_password_hash(g.u['h'], str(d.get('old', ''))):
            return err('برای تغییر نام کاربری، رمز عبور فعلی را وارد کنید')
        if db().execute('select 1 from users where u=?', (new_u,)).fetchone():
            return err('این نام کاربری قبلاً استفاده شده است')
        rename_user(old_u, new_u)
        session['u'] = new_u
        old_u = new_u
    db().execute('update users set name=?,email=? where u=?', (name, em, old_u))
    db().commit()
    row = db().execute('select * from users where u=?', (old_u,)).fetchone()
    return jsonify(ok=True, user=pub(row))


# ---------------------------------------------------------------------------
# کاربران و نقش‌ها (مدیر سامانه)
# ---------------------------------------------------------------------------
@app.get('/api/users')
def users_list():
    e = require_perm('users.manage')
    if e:
        return e
    rows = db().execute('select * from users order by role,u').fetchall()
    return jsonify(items=[pub(r) for r in rows])


@app.get('/api/analysts')
def analysts():
    e = require_any_perm('workflow.assign', 'workflow.refer', 'users.manage', 'request.view_all')
    if e:
        return e
    rows = db().execute(
        "select users.u,users.name from users join roles on roles.key=users.role "
        "where roles.base='an' and users.active=1 order by users.name").fetchall()
    return jsonify(items=[{'u': r['u'], 'name': r['name']} for r in rows])


@app.get('/api/permissions')
def permissions_meta():
    e = require_any_perm('roles.manage', 'users.manage')
    if e:
        return e
    groups = [{'key': gk, 'label': gl,
               'items': [{'key': k, 'label': lb, 'hint': hh} for k, lb, hh in items]}
              for gk, gl, items in PERM_GROUPS]
    return jsonify(groups=groups, keys=PERM_KEYS, labels=PERM_LABELS,
                   bases=[{'key': b, 'label': LABEL[b]} for b in BASE_ROLES],
                   defaults=DEFAULT_PERMS)


@app.get('/api/roles')
def roles_list():
    e = require_any_perm('roles.manage', 'users.manage')
    if e:
        return e
    rows = db().execute(
        'select roles.*, (select count(*) from users where users.role=roles.key) users '
        'from roles order by roles.system desc, roles.name').fetchall()
    out = []
    for r in rows:
        out.append({'key': r['key'], 'name': r['name'], 'base': r['base'],
                    'perms': role_perms(r['key']), 'system': bool(r['system']),
                    'users': r['users']})
    return jsonify(items=out)


@app.post('/api/roles')
def role_add():
    e = require_perm('roles.manage')
    if e:
        return e
    d = jbody()
    key = s(d.get('key'), 32).strip().lower()
    name = s(d.get('name'), 80).strip()
    base = s(d.get('base'), 16).strip()
    if not re.fullmatch(r'[a-z][a-z0-9_-]{1,31}', key):
        return err('کلید نقش باید با حرف انگلیسی شروع شود و شامل حروف/عدد/خط تیره باشد')
    if not name:
        return err('نام نقش الزامی است')
    if base not in BASE_ROLES:
        return err('نوع پایه نقش نامعتبر است')
    if role_row(key):
        return err('این کلید نقش قبلاً استفاده شده است')
    perms = DEFAULT_PERMS.get(base, {}).copy()
    given = d.get('perms')
    if isinstance(given, dict):
        for k in PERM_KEYS:
            if k in given:
                perms[k] = bool(given[k])
    db().execute('insert into roles(key,name,base,perms,system,created_at) values(?,?,?,?,0,?)',
                 (key, name, base, json.dumps(perms, ensure_ascii=False), now()))
    db().commit()
    return jsonify(ok=True, key=key)


@app.put('/api/roles/<key>')
def role_update(key):
    e = require_perm('roles.manage')
    if e:
        return e
    r = role_row(key)
    if not r:
        return err('نقش یافت نشد', 404)
    d = jbody()
    name = s(d.get('name', r['name']), 80).strip()
    base = s(d.get('base', r['base']), 16).strip()
    if not name:
        return err('نام نقش الزامی است')
    if base not in BASE_ROLES:
        return err('نوع پایه نقش نامعتبر است')
    if r['system'] and base != r['base']:
        return err('نوع پایه نقش‌های پیش‌فرض قابل تغییر نیست')
    perms = role_perms(key)
    given = d.get('perms')
    if isinstance(given, dict):
        for k in PERM_KEYS:
            if k in given:
                perms[k] = bool(given[k])
    if key == 'adm':
        perms['users.manage'] = True
        perms['roles.manage'] = True
    db().execute('update roles set name=?,base=?,perms=? where key=?',
                 (name, base, json.dumps(perms, ensure_ascii=False), key))
    db().commit()
    return jsonify(ok=True)


@app.delete('/api/roles/<key>')
def role_delete(key):
    e = require_perm('roles.manage')
    if e:
        return e
    r = role_row(key)
    if not r:
        return err('نقش یافت نشد', 404)
    if r['system']:
        return err('نقش‌های پیش‌فرض قابل حذف نیستند')
    if key == g.u['role']:
        return err('نقش حساب خودتان را نمی‌توانید حذف کنید')
    cnt = db().execute('select count(*) c from users where role=?', (key,)).fetchone()['c']
    if cnt:
        return err('این نقش به %d کاربر اختصاص دارد؛ ابتدا نقش آن‌ها را تغییر دهید' % cnt)
    db().execute('delete from roles where key=?', (key,))
    db().commit()
    return jsonify(ok=True)


@app.post('/api/users')
def user_add():
    e = require_perm('users.manage')
    if e:
        return e
    d = jbody()
    u = s(d.get('u'), 32).strip()
    name = s(d.get('name'), 120).strip()
    em = s(d.get('email'), 200).strip()
    role = s(d.get('role'), 64).strip()
    unit = s(d.get('unit'), 40).strip()
    if not role_row(role) or not name or not re.fullmatch(r'[A-Za-z0-9_.-]{3,32}', u):
        return err('مشخصات نامعتبر (نقش موجود و نام کاربری انگلیسی ۳ تا ۳۲ کاراکتر)')
    if unit and not unit_row(unit):
        return err('واحد سازمانی نامعتبر است')
    if not unit and role in ('qc', 'rd', 'se'):
        unit = role
    if em and not valid_email(em):
        return err('ایمیل معتبر نیست')
    if not okpw(d.get('p')):
        return err('رمز اولیه حداقل ۸ کاراکتر باشد')
    if db().execute('select 1 from users where u=? or name=?', (u, name)).fetchone():
        return err('نام یا نام کاربری تکراری است')
    ov = {}
    given = d.get('perms')
    if isinstance(given, dict):
        ov = {k: bool(given[k]) for k in PERM_KEYS if k in given}
    db().execute('insert into users(u,name,email,role,h,must,active,created_at,perms,unit) values(?,?,?,?,?,1,1,?,?,?)',
                 (u, name, em, role, generate_password_hash(d['p']), now(),
                  json.dumps(ov, ensure_ascii=False), unit))
    db().commit()
    mail_to(em, 'حساب شما در سامانه آزمایشگاه کیمیاآران',
            f'{name} عزیز،\nنام کاربری: {u}\nرمز موقت: {d["p"]}\nنقش: {role_name(role)}\nپس از اولین ورود باید رمز جدید تعیین کنید.\n{PUBLIC_URL}')
    return jsonify(ok=True)


def _active_perm_count(perm, exclude=None):
    n = 0
    for r in db().execute('select * from users where active=1').fetchall():
        if exclude and r['u'] == exclude:
            continue
        if effective_perms(r).get(perm):
            n += 1
    return n


@app.put('/api/users/<u>')
def user_update(u):
    e = require_perm('users.manage')
    if e:
        return e
    row = db().execute('select * from users where u=?', (u,)).fetchone()
    if not row:
        return err('کاربر یافت نشد', 404)
    d = jbody()
    name = s(d.get('name', row['name']), 120).strip()
    em = s(d.get('email', row['email']), 200).strip()
    role = s(d.get('role', row['role']), 64).strip()
    unit = s(d.get('unit', row['unit'] if 'unit' in row.keys() else ''), 40).strip()
    active = 1 if d.get('active', row['active']) else 0
    new_u = s(d.get('new_u'), 32).strip() or u
    if not name:
        return err('نام الزامی است')
    if em and not valid_email(em):
        return err('ایمیل معتبر نیست')
    if not role_row(role):
        return err('نقش نامعتبر است')
    if unit and not unit_row(unit):
        return err('واحد سازمانی نامعتبر است')
    if u == g.u['u'] and (role != row['role'] or not active):
        return err('نمی‌توانید نقش یا فعال‌بودن حساب خودتان را تغییر دهید')
    if u == g.u['u'] and 'perms' in d:
        return err('دسترسی‌های اختصاصی حساب خودتان را از این بخش تغییر ندهید')
    if new_u != u:
        if not re.fullmatch(r'[A-Za-z0-9_.-]{3,32}', new_u):
            return err('نام کاربری باید ۳ تا ۳۲ کاراکتر انگلیسی/عدد باشد')
        if db().execute('select 1 from users where u=?', (new_u,)).fetchone():
            return err('این نام کاربری قبلاً استفاده شده است')
    if db().execute('select 1 from users where name=? and u<>?', (name, u)).fetchone():
        return err('این نام قبلاً استفاده شده است')

    # پیش‌بینی دسترسی بعد از تغییر و جلوگیری از قفل‌شدن سامانه
    ov = _json_dict(row['perms'])
    if isinstance(d.get('perms'), dict):
        ov = {k: bool(d['perms'][k]) for k in PERM_KEYS if k in d['perms']}
    new_perms = role_perms(role) if active else {k: False for k in PERM_KEYS}
    for k, v in ov.items():
        if k in new_perms and active:
            new_perms[k] = bool(v)
    for p in ('users.manage', 'roles.manage'):
        if effective_perms(row).get(p) and not new_perms.get(p):
            if _active_perm_count(p, exclude=u) <= 0:
                return err('حداقل یک کاربر فعال با دسترسی مدیریت باید باقی بماند')
    if role == 'sup' and (row['role'] != 'sup' or not active):
        cnt = db().execute("select count(*) c from users join roles on roles.key=users.role "
                           "where roles.base='sup' and users.active=1 and users.u<>?",
                           (u,)).fetchone()['c']
        if cnt <= 0:
            return err('حداقل یک سرپرست فعال باید باقی بماند')

    if new_u != u:
        rename_user(u, new_u)
        if u == g.u['u']:
            session['u'] = new_u
        u = new_u
    db().execute('update users set name=?,email=?,role=?,unit=?,active=?,perms=? where u=?',
                 (name, em, role, unit, active, json.dumps(ov, ensure_ascii=False), u))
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
    e = require_perm('users.manage')
    if e:
        return e
    if u == g.u['u']:
        return err('حساب خودتان را نمی‌توانید حذف کنید')
    row = db().execute('select * from users where u=?', (u,)).fetchone()
    if not row:
        return err('کاربر یافت نشد', 404)
    if row['active']:
        ef = effective_perms(row)
        for p in ('users.manage', 'roles.manage'):
            if ef.get(p) and _active_perm_count(p, exclude=u) <= 0:
                return err('حداقل یک کاربر فعال با دسترسی مدیریت باید باقی بماند')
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
    e = require_perm('catalog.manage')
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
# واحدهای سازمانی مشتریان
# ---------------------------------------------------------------------------
@app.get('/api/units')
def units_get():
    return jsonify(items=units_list())


@app.put('/api/units')
def units_put():
    e = require_perm('units.manage')
    if e:
        return e
    items = jbody().get('items')
    if not isinstance(items, list):
        return err('داده نامعتبر است')
    out, keys, names = [], set(), set()
    for x in items[:100]:
        if not isinstance(x, dict):
            return err('واحد سازمانی نامعتبر است')
        key = s(x.get('key'), 32).strip().lower()
        name = s(x.get('name'), 80).strip()
        base = s(x.get('base'), 10).strip()
        if not re.fullmatch(r'[a-z][a-z0-9_-]{1,31}', key):
            return err('کلید واحد باید با حرف انگلیسی شروع شود و شامل حروف/عدد/خط تیره باشد')
        if not name:
            return err('نام واحد الزامی است')
        if base not in ('qc', 'rd', 'se'):
            return err('نوع پایه واحد نامعتبر است')
        if key in keys:
            return err('کلید واحد تکراری است')
        if name in names:
            return err('نام واحد تکراری است')
        keys.add(key)
        names.add(name)
        out.append({'key': key, 'name': name, 'base': base})
    for k in ('qc', 'rd', 'se'):
        if k not in keys:
            return err('واحدهای پیش‌فرض QC، R&D و مهندسی فروش قابل حذف نیستند')
    old = {x['key'] for x in units_list()}
    for k in old - keys:
        if db().execute('select 1 from users where unit=? limit 1', (k,)).fetchone():
            return err(f'واحد «{unit_name(k)}» به کاربر اختصاص دارد و قابل حذف نیست')
    db().execute("update kv set v=? where k='units'", (json.dumps(out, ensure_ascii=False),))
    db().commit()
    return jsonify(ok=True, items=out)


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
    ef = effective_perms(u)
    if ef.get('request.view_all'):
        return '1=1', []
    conds, ps = [], []
    if ef.get('request.view_own'):
        conds.append('by=?')
        ps.append(u['u'])
    if ef.get('request.view_assigned'):
        conds.append("(analyst_user=? OR (COALESCE(analyst_user,'')='' AND analyst=?))")
        ps += [u['u'], u['name']]
    if not conds:
        return '1=0', []
    return '(' + ' OR '.join(conds) + ')', ps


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


def sys_no_text(x):
    no = str(x.get('sys_no') or '')
    try:
        count = int(x.get('sys_count') or 1)
        line = int(x.get('sys_line') or 1)
    except Exception:
        count, line = 1, 1
    if no and count > 1:
        no += '-' + str(line)
    return no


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
    d['unit_key'] = ((r['unit_key'] if 'unit_key' in r.keys() else '') or d.get('unit_key')
                     or unit_key_by_name(d.get('unit')))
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
    ef = effective_perms(u)
    if ef.get('request.view_all'):
        return True
    if ef.get('request.view_own') and r['by'] == u['u']:
        return True
    if ef.get('request.view_assigned'):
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
        internal = 1 if has_perm(u, 'messages.internal') else 0
        sub += f" OR id IN (SELECT request_id FROM events WHERE detail LIKE ? ESCAPE '\\' OR action LIKE ? ESCAPE '\\')"
        pp += [lp, lp]
        sub += f" OR id IN (SELECT request_id FROM messages WHERE internal<=? AND text LIKE ? ESCAPE '\\')"
        pp += [internal, lp]
        where.append('(' + sub + ')')
        ps += pp
    customer = s(args.get('customer'), 200).strip()
    if customer:
        lp = like_param(customer)
        where.append("(customer_name LIKE ? ESCAPE '\\' OR data LIKE ? ESCAPE '\\')")
        ps += [lp, lp]
    unit = s(args.get('unit'), 500).strip()
    if unit:
        vals = [s(x, 64).strip() for x in unit.split(',')]
        vals = [x for x in vals if x]
        if vals:
            where.append('unit_key IN (' + ','.join('?' * len(vals)) + ')')
            ps += vals
    status = s(args.get('status'), 200).strip()
    if status:
        sts = [x for x in status.split(',') if x in STN]
        if sts:
            where.append('st IN (' + ','.join('?' * len(sts)) + ')')
            ps += sts
    if args.get('test'):
        vals = [s(x, 200).strip() for x in s(args.get('test'), 1000).split(',')]
        vals = [x for x in vals if x]
        if vals:
            where.append('test IN (' + ','.join('?' * len(vals)) + ')')
            ps += vals
    if args.get('priority'):
        vals = [s(x, 20).strip() for x in s(args.get('priority'), 100).split(',')]
        vals = [x for x in vals if x in PRIORITIES]
        if vals:
            where.append('prio IN (' + ','.join('?' * len(vals)) + ')')
            ps += vals
    if args.get('analyst'):
        vals = [s(x, 64).strip() for x in s(args.get('analyst'), 500).split(',')]
        vals = [x for x in vals if x]
        if vals:
            where.append('analyst_user IN (' + ','.join('?' * len(vals)) + ')')
            ps += vals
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
    events = [{'id': e['id'], 'actor': e['actor'], 'role': e['role'],
               'roleName': role_name(e['role']), 'action': e['action'],
               'detail': e['detail'], 'at': e['at']} for e in ev]
    mq = 'select * from messages where request_id=?'
    mp = [i]
    if not has_perm(u, 'messages.internal'):
        mq += ' and internal=0'
    mq += ' order by id'
    msgs = [{'id': m['id'], 'author': m['author'], 'role': m['role'], 'text': m['text'],
             'internal': bool(m['internal']), 'at': m['created_at']}
            for m in db().execute(mq, mp).fetchall()]
    files = [{'id': f['id'], 'orig': f['orig'], 'size': f['size'], 'mime': f['mime'],
              'by': f['by'], 'at': f['created_at']}
             for f in db().execute('select * from files where request_id=? order by id desc', (i,)).fetchall()]
    inv = []
    if has_perm(u, 'invoices.view') and can_view(u, r):
        inv = [dict(v) for v in db().execute('select * from invoices where request_id=? order by id desc', (i,)).fetchall()]
    return jsonify(request=x, events=events, messages=msgs, files=files, invoices=inv)


@app.post('/api/requests')
def rq_new():
    u = g.u
    d = jbody()
    st = d.get('st')
    role = u['role']
    base = base_of(u)
    raw_tests = d.get('tests')
    tests = []
    if base in CUST:
        if not has_perm(u, 'request.create'):
            return err('اجازه ثبت درخواست برای نقش شما تعریف نشده است', 403)
        if st not in ('draft', 'sup'):
            return err('وضعیت نامعتبر')
        data = clean(d, CF)
        data['kind'] = data.get('kind') if data.get('kind') in ('محصولات', 'مواد اولیه') else 'محصولات'
        data['prio'] = data.get('prio') if data.get('prio') in PRIORITIES else 'عادی'
        data['byName'] = u['name']
        # نام مشتری و واحد سازمانی به‌صورت خودکار از حساب کاربر گرفته می‌شود
        data['customer'] = u['name']
        data['unit'] = unit_of(u)
        data['unit_key'] = unit_key_of(u)
        by = u['u']
        if isinstance(raw_tests, list):
            for t in raw_tests[:20]:
                tv = s(t, 200).strip()
                if tv and tv not in tests:
                    tests.append(tv)
    elif has_perm(u, 'request.external'):
        data = clean(d, SUP_EXT_FIELDS)
        ext = s(d.get('ext') or d.get('customer'), 200).strip()
        if not ext:
            return err('نام مشتری الزامی است')
        data.update(ext=ext, customer=ext, byName=ext, kind='محصولات',
                    prio='عادی', fmt='رسمی', unit='خارج از سامانه', unit_key='ext')
        st = 'off'
        by = 'ext'
    else:
        return err('دسترسی ندارید', 403)
    if not s(data.get('batch'), 200).strip():
        return err('بچ نامبر الزامی است')
    if not tests:
        tv = s(data.get('test'), 200).strip()
        if tv:
            tests = [tv]
    if not tests:
        return err('نام آزمون الزامی است')
    ts = now()
    prefix = request_prefix(u) if base in CUST else 'EXT'
    sys_no = next_sys_no(prefix)
    ids = []
    for idx, tv in enumerate(tests, 1):
        dd = dict(data)
        dd['test'] = tv
        dd['sys_no'] = sys_no
        dd['sys_count'] = len(tests)
        if len(tests) > 1:
            dd['sys_line'] = idx
        dd = apply_test_snapshot(dd)
        dd['date'] = ts
        dd['log'] = [f'{ts} — ثبت درخواست ({role_name(role)}: {u["name"]})']
        cur = db().execute(
            '''insert into requests(by,st,data,batch,test,customer_name,analyst,analyst_user,prio,
               req_no,has_result,created_at,updated_at,unit_key) values(?,?,?,?,?,?,?,?,?,?,0,?,?,?)''',
            (by, st, json.dumps(dd, ensure_ascii=False), dd.get('batch'), dd.get('test'),
             dd.get('customer') or dd.get('byName'), '', '', dd.get('prio', 'عادی'),
             s(dd.get('req_no'), 100), ts, ts,
             s(dd.get('unit_key'), 64) or unit_key_by_name(dd.get('unit'))))
        rid = cur.lastrowid
        ids.append(rid)
        add_event(rid, u['u'], role, 'ثبت درخواست', f'وضعیت: {STN[st]}')
        if has_perm(u, 'invoices.manage') and len(tests) == 1:
            amount = as_float(d.get('amount'), 0) or 0
            if amount > 0:
                ic = db().execute('insert into invoices(request_id,customer,amount,status,note,created_at) values(?,?,?,?,?,?)',
                                  (rid, dd.get('customer'), amount, 'unpaid', 'پیش‌فاکتور خودکار', ts))
                archive_invoice(ic.lastrowid)
    db().commit()
    ids_txt = '، '.join('#' + str(x) for x in ids[:6]) + (' و …' if len(ids) > 6 else '')
    if st == 'sup':
        notify(role_users('sup') + role_users('off'),
               f'درخواست جدید {ids_txt} برای بررسی ثبت شد.', ids[0], exclude=u['u'])
    elif st == 'off':
        notify(role_users('off') + role_users('sup'),
               f'درخواست مشتری خارجی {ids_txt} ثبت شد و آماده ارجاع است.', ids[0], exclude=u['u'])
    return jsonify(id=ids[0], ids=ids, ok=True)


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
    base = base_of(u)
    role = 'cust' if base in CUST else base
    if role == 'adm':
        role = {'sup': 'sup', 'off': 'off', 'an': 'an', 'offR': 'off',
                'supR': 'sup', 'draft': 'cust', 'cust': 'cust'}.get(fr, 'sup')
    if to not in STN:
        return err('وضعیت مقصد نامعتبر است')
    if (fr, to) not in TR.get(role, set()):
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
        if not has_perm(u, 'request.edit'):
            return err('اجازه ویرایش درخواست برای نقش شما تعریف نشده است', 403)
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
        if not has_perm(u, 'request.reject'):
            return err('اجازه رد نتیجه برای نقش شما تعریف نشده است', 403)
        clear_result(x, 'رد نتیجه توسط مشتری')
        # درخواست تکرار با اولویت فوری در رأس کارتابل سرپرست قرار می‌گیرد
        upd = {'repeat': True, 'res': None, 'prio': 'فوری'}
        action = 'رد نتیجه و درخواست تکرار (فوری)'
    elif role == 'cust' and (fr, to) == ('cust', 'done'):
        if not has_perm(u, 'request.approve'):
            return err('اجازه تایید نتیجه برای نقش شما تعریف نشده است', 403)
        action = 'تایید نتیجه و بایگانی'
    elif role == 'sup' and fr == 'sup':
        if not has_perm(u, 'workflow.refer'):
            return err('اجازه بررسی و ارجاع برای نقش شما تعریف نشده است', 403)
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
        if not has_perm(u, 'workflow.assign'):
            return err('اجازه ارجاع به کارشناس برای نقش شما تعریف نشده است', 403)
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
        if not has_perm(u, 'result.review'):
            return err('اجازه بررسی نتیجه برای نقش شما تعریف نشده است', 403)
        if f.get('res'):
            nr = _res_from(f, x.get('res'))
            if nr is None:
                return err('نتیجه نامعتبر است')
            upd['res'] = nr
        action = ('تایید نتیجه و ارسال به مشتری' if to == 'cust'
                  else 'عودت نتیجه به مسئول آزمون')
    elif role == 'off' and fr == 'offR':
        if not has_perm(u, 'result.review'):
            return err('اجازه بررسی نتیجه برای نقش شما تعریف نشده است', 403)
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
        if not has_perm(u, 'result.enter'):
            return err('اجازه ثبت نتیجه برای نقش شما تعریف نشده است', 403)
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
    x['log'].append(f'{now()} — {action}{(" | " + note) if note else ""} ({role_name(u["role"])}: {u["name"]})')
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
                    analyst_user=?,prio=?,req_no=?,has_result=?,result_final=?,result_date=?,updated_at=?,
                    unit_key=? where id=?''',
                 (to, json.dumps(x, ensure_ascii=False), s(x.get('batch'), 200), s(x.get('test'), 200),
                  s(customer, 200), s(analyst, 200), s(au, 64),
                  x.get('prio') if x.get('prio') in PRIORITIES else 'عادی',
                  s(x.get('req_no'), 100),
                  1 if res else 0, res.get('final'), res.get('date'), ts,
                  s(x.get('unit_key'), 64) or unit_key_by_name(x.get('unit')), i))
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
    base = base_of(u)
    if base == 'sup':
        awaiting = counts.get('sup', 0) + counts.get('supR', 0)
    elif base == 'off':
        awaiting = counts.get('off', 0) + counts.get('offR', 0)
    elif base == 'an':
        awaiting = counts.get('an', 0)
    else:
        awaiting = counts.get('cust', 0) + counts.get('draft', 0)
    recent = db().execute(
        f'''select * from requests where {clause}
            order by updated_at desc, id desc limit 6''', params).fetchall()
    return jsonify(total=total, done=counts.get('done', 0), urgent=urgent, awaiting=awaiting,
                   by_status=counts, recent=[item(r) for r in recent])


EXPORT_HEADERS = ['شماره', 'شماره درخواست سامانه', 'وضعیت', 'مشتری', 'واحد سازمانی', 'بچ', 'آزمون', 'استاندارد', 'اولویت', 'کارشناس',
                  'نتیجه نهایی', 'واحد اندازه‌گیری', 'تاریخ ثبت', 'آخرین تغییر', 'توضیحات']


def export_data(u, args):
    where, params = build_filters(u, args)
    rows = db().execute(
        f'select * from requests where {where} order by id desc limit 10000', params).fetchall()
    out = []
    for r in rows:
        x = item(r)
        res = x.get('res') or {}
        out.append([r['id'], sys_no_text(x), STN.get(r['st'], r['st']), x.get('customer', ''),
                    x.get('unit', ''), x.get('batch', ''),
                    x.get('test', ''), x.get('testStd', ''), x.get('prio', ''), x.get('analyst', ''),
                    res.get('final', ''), x.get('testUnit', ''), jdate(r['created_at']),
                    jdate(r['updated_at']), (x.get('note') or '').replace('\n', ' ')])
    # جلوگیری از تزریق فرمول در Excel/CSV (مقادیر شروع‌شده با = + - @)
    return [[("'" + v if isinstance(v, str) and v[:1] in ('=', '+', '-', '@', '\t', '\r') else v)
             for v in row] for row in out]


@app.get('/api/export')
def export_csv():
    e = require_perm('export.data')
    if e:
        return e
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
    e = require_perm('export.data')
    if e:
        return e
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
    e = require_perm('files.upload')
    if e:
        return e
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
    if not has_perm(u, 'files.delete') and f['by'] != u['u']:
        return err('فقط بارگذارنده یا دارنده دسترسی حذف پیوست می‌تواند حذف کند', 403)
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
    e = require_perm('messages.send')
    if e:
        return e
    r = get_request(i)
    if not r:
        return err('یافت نشد', 404)
    if not can_converse(u, r):
        return err('دسترسی ندارید', 403)
    d = jbody()
    text = s(d.get('text'), 3000).strip()
    if not text:
        return err('متن پیام خالی است')
    internal = 1 if (has_perm(u, 'messages.internal') and d.get('internal')) else 0
    db().execute('insert into messages(request_id,author,role,text,internal,created_at) values(?,?,?,?,?,?)',
                 (i, u['u'], u['role'], text, internal, now()))
    add_event(i, u['u'], u['role'], 'یادداشت داخلی' if internal else 'پیام در گفتگو',
              text[:200])
    db().commit()
    if not internal:
        if base_of(u) in CUST:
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
    e = require_perm('invoices.view')
    if e:
        return e
    if base_of(u) in CUST:
        rows = db().execute('''select i.*,r.batch,r.test from invoices i
                               join requests r on r.id=i.request_id
                               where r.by=? order by i.id desc''', (u['u'],)).fetchall()
    else:
        rows = db().execute('''select i.*,r.batch,r.test from invoices i
                               left join requests r on r.id=i.request_id order by i.id desc''').fetchall()
    return jsonify(items=[dict(r) for r in rows])


@app.post('/api/invoices')
def invoice_add():
    e = require_perm('invoices.manage')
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
    e = require_perm('invoices.manage')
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
    e = require_perm('invoices.manage')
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
    if not effective_perms(u).get('print.report'):
        return Response('دسترسی به گزارش چاپی ندارید', 403, mimetype='text/plain')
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
<div><b>مشتری</b>{h(x.get("customer") or x.get("byName"))}</div>
<div><b>واحد سازمانی</b>{h(x.get("unit") or "—")}</div>
<div><b>شماره درخواست سامانه</b>{h(sys_no_text(x) or "—")}</div>
<div><b>شماره درخواست واحد</b>{h(x.get("req_no") or "—")}</div>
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
    if not effective_perms(u).get('invoices.view'):
        return Response('دسترسی ندارید', 403, mimetype='text/plain')
    if effective_perms(u).get('request.view_all'):
        pass
    elif r and r['by'] == u['u']:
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
