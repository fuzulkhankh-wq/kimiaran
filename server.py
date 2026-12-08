import os, re, json, math, sqlite3, smtplib, secrets, time, threading
from email.message import EmailMessage
from datetime import datetime
from flask import Flask, request, jsonify, session, g
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get('DB_PATH', os.path.join(BASE, 'lims.db'))

def secret():
    if os.environ.get('SECRET_KEY'): return os.environ['SECRET_KEY']
    p = os.path.join(BASE, '.secret_key')
    if not os.path.exists(p):
        with open(p, 'w') as f: f.write(secrets.token_hex(32))
        os.chmod(p, 0o600)
    return open(p).read().strip()

app = Flask(__name__, static_folder=os.path.join(BASE, 'static'), static_url_path='')
app.config.update(SECRET_KEY=secret(), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=os.environ.get('HTTPS', '0') == '1', MAX_CONTENT_LENGTH=1 << 20)

CUST = {'qc', 'rd', 'se'}
ALL_ROLES = CUST | {'sup', 'off', 'an'}
LABEL = {'qc': 'QC', 'rd': 'R&D', 'se': 'مهندسی فروش', 'sup': 'سرپرست', 'off': 'مسئول آزمون', 'an': 'کارشناس'}
DEFAULT_CAT = [
    {'n': 'رئومتری', 'std': 'ASTM D5099', 'unit': 'dNm', 'params': ['F.T', 'S.T', 'Torq max'], 'env': '23±2°C', 'cost': 1200000, 'iso': True},
    {'n': 'سختی', 'std': 'ISO 868', 'unit': 'Shore A', 'params': [], 'env': '23°C', 'cost': 300000, 'iso': False},
    {'n': 'کشش', 'std': 'ISO 37', 'unit': 'MPa', 'params': ['T1', 'T2', 'T3'], 'env': '23°C', 'cost': 800000, 'iso': True}]

def db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH); g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close(_):
    d = g.pop('db', None)
    if d: d.close()

def init():
    c = sqlite3.connect(DB_PATH)
    c.executescript('''create table if not exists users(u text primary key,name text,email text,role text,h text,must int default 0);
    create table if not exists requests(id integer primary key autoincrement,by text,st text,data text);
    create table if not exists kv(k text primary key,v text);''')
    if not c.execute('select 1 from users').fetchone():
        pw = os.environ.get('ADMIN_PASSWORD') or secrets.token_urlsafe(9)
        c.execute('insert into users values(?,?,?,?,?,1)', ('admin', 'سرپرست آزمایشگاه', os.environ.get('ADMIN_EMAIL', ''), 'sup', generate_password_hash(pw)))
        print(f'*** First run: user "admin", temporary password: {pw} (must be changed at first login)')
    if not c.execute("select 1 from kv where k='cat'").fetchone():
        c.execute("insert into kv values('cat',?)", (json.dumps(DEFAULT_CAT, ensure_ascii=False),))
    c.commit(); c.close()

def mail(to, subj, body):
    if not to: return
    host = os.environ.get('SMTP_HOST')
    if not host:
        print(f'[MAIL not configured] to={to} subject={subj}\n{body}\n'); return
    def run():
        try:
            m = EmailMessage(); m['From'] = os.environ.get('SMTP_FROM') or os.environ.get('SMTP_USER'); m['To'] = to; m['Subject'] = subj; m.set_content(body)
            with smtplib.SMTP(host, int(os.environ.get('SMTP_PORT', 587)), timeout=15) as s:
                s.starttls()
                if os.environ.get('SMTP_USER'): s.login(os.environ['SMTP_USER'], os.environ.get('SMTP_PASS', ''))
                s.send_message(m)
        except Exception as e: print('mail error:', e)
    threading.Thread(target=run, daemon=True).start()

FAILS = {}
def throttled(key, limit=5, window=300):
    now = time.time(); L = [t for t in FAILS.get(key, []) if now - t < window]; FAILS[key] = L
    return len(L) >= limit
def fail(key): FAILS.setdefault(key, []).append(time.time())

def me():
    u = session.get('u')
    return db().execute('select * from users where u=?', (u,)).fetchone() if u else None
def pub(u): return {'u': u['u'], 'name': u['name'], 'email': u['email'], 'role': u['role'], 'must_change': bool(u['must'])}
def err(m, c=400): return jsonify(error=m), c
def okpw(p): return isinstance(p, str) and 8 <= len(p) <= 128
def j(): return request.get_json(silent=True) or {}
def stamp(): return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

@app.before_request
def guard():
    if not request.path.startswith('/api/'): return
    if request.method != 'GET' and not request.is_json and request.content_length: return err('bad content type', 415)
    if request.path in ('/api/login', '/api/register', '/api/forgot', '/api/me', '/api/logout'): return
    u = me()
    if not u: return err('ابتدا وارد شوید', 401)
    if u['must'] and request.path != '/api/password': return err('ابتدا رمز عبور جدید را تعیین کنید', 403)
    g.u = u

@app.after_request
def hdr(r):
    r.headers['X-Content-Type-Options'] = 'nosniff'; r.headers['X-Frame-Options'] = 'DENY'
    r.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; script-src 'self' 'unsafe-inline'"
    if request.path.startswith('/api/'): r.headers['Cache-Control'] = 'no-store'
    return r

def need(*roles):
    if g.u['role'] not in roles: return err('دسترسی ندارید', 403)

@app.route('/')
def index(): return app.send_static_file('index.html')

# ---------------- auth ----------------
@app.post('/api/register')
def register():
    d = j(); u = str(d.get('u', '')).strip(); name = str(d.get('name', '')).strip(); em = str(d.get('email', '')).strip(); rl = d.get('role')
    if rl not in CUST: return err('واحد نامعتبر است')
    if not re.fullmatch(r'[A-Za-z0-9_.-]{3,32}', u): return err('نام کاربری باید ۳ تا ۳۲ کاراکتر انگلیسی/عدد باشد')
    if not name or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', em): return err('نام و ایمیل معتبر لازم است')
    if not okpw(d.get('p')): return err('رمز عبور حداقل ۸ کاراکتر باشد')
    if db().execute('select 1 from users where u=?', (u,)).fetchone(): return err('این نام کاربری قبلاً ثبت شده است')
    db().execute('insert into users values(?,?,?,?,?,0)', (u, name, em, rl, generate_password_hash(d['p']))); db().commit()
    mail(em, 'ثبت‌نام در سامانه آزمایشگاه کیمیاآران', f'{name} عزیز،\nحساب شما با نام کاربری «{u}» ساخته شد. در صورت فراموشی رمز، از گزینه «فراموشی رمز» در صفحه ورود استفاده کنید.')
    return jsonify(ok=True)

@app.post('/api/login')
def login():
    d = j(); u = str(d.get('u', '')).strip(); k = (request.remote_addr, u)
    if throttled(k): return err('تلاش‌های ناموفق زیاد بود؛ چند دقیقه بعد دوباره تلاش کنید', 429)
    row = db().execute('select * from users where u=?', (u,)).fetchone()
    if not row or not check_password_hash(row['h'], str(d.get('p', ''))):
        fail(k); return err('نام کاربری یا رمز عبور اشتباه است', 401)
    session.clear(); session['u'] = u; session.permanent = False
    return jsonify(user=pub(row))

@app.post('/api/logout')
def logout(): session.clear(); return jsonify(ok=True)

@app.get('/api/me')
def whoami():
    u = me(); return jsonify(user=pub(u) if u else None)

@app.post('/api/password')
def password():
    d = j()
    if not check_password_hash(g.u['h'], str(d.get('old', ''))): return err('رمز فعلی اشتباه است')
    if not okpw(d.get('new')): return err('رمز جدید حداقل ۸ کاراکتر باشد')
    db().execute('update users set h=?,must=0 where u=?', (generate_password_hash(d['new']), g.u['u'])); db().commit()
    return jsonify(ok=True)

@app.post('/api/forgot')
def forgot():
    i = str(j().get('id', '')).strip(); k = ('forgot', i.lower())
    if i and not throttled(k, 3, 3600):
        fail(k)
        row = db().execute('select * from users where u=? or lower(email)=lower(?)', (i, i)).fetchone()
        if row and row['email']:
            t = secrets.token_urlsafe(9)
            db().execute('update users set h=?,must=1 where u=?', (generate_password_hash(t), row['u'])); db().commit()
            mail(row['email'], 'رمز موقت سامانه آزمایشگاه', f'نام کاربری: {row["u"]}\nرمز موقت: {t}\nپس از ورود باید رمز جدید تعیین کنید.')
    return jsonify(ok=True)

# ---------------- users (supervisor) ----------------
@app.get('/api/users')
def users():
    e = need('sup')
    if e: return e
    return jsonify(items=[pub(u) for u in db().execute('select * from users order by u')])

@app.get('/api/analysts')
def analysts():
    e = need('sup', 'off')
    if e: return e
    return jsonify(items=[u['name'] for u in db().execute("select name from users where role='an' order by name")])

@app.post('/api/users')
def user_add():
    e = need('sup')
    if e: return e
    d = j(); u = str(d.get('u', '')).strip(); name = str(d.get('name', '')).strip()
    if d.get('role') not in ALL_ROLES or not name or not re.fullmatch(r'[A-Za-z0-9_.-]{3,32}', u): return err('مشخصات نامعتبر (نام کاربری انگلیسی ۳ تا ۳۲ کاراکتر)')
    if not okpw(d.get('p')): return err('رمز اولیه حداقل ۸ کاراکتر باشد')
    if db().execute('select 1 from users where u=? or name=?', (u, name)).fetchone(): return err('نام یا نام کاربری تکراری است')
    em = str(d.get('email', '')).strip()
    db().execute('insert into users values(?,?,?,?,?,1)', (u, name, em, d['role'], generate_password_hash(d['p']))); db().commit()
    mail(em, 'حساب شما در سامانه آزمایشگاه کیمیاآران', f'{name} عزیز،\nنام کاربری: {u}\nرمز موقت: {d["p"]}\nنقش: {LABEL[d["role"]]}\nپس از اولین ورود باید رمز جدید تعیین کنید.')
    return jsonify(ok=True)

@app.put('/api/users/<u>')
def user_pw(u):
    e = need('sup')
    if e: return e
    p = j().get('p'); row = db().execute('select * from users where u=?', (u,)).fetchone()
    if not row or not okpw(p): return err('درخواست نامعتبر')
    db().execute('update users set h=?,must=? where u=?', (generate_password_hash(p), 0 if u == g.u['u'] else 1, u)); db().commit()
    mail(row['email'], 'تغییر رمز عبور', f'رمز موقت جدید شما: {p}\nپس از ورود باید رمز جدید تعیین کنید.') if u != g.u['u'] else None
    return jsonify(ok=True)

@app.delete('/api/users/<u>')
def user_del(u):
    e = need('sup')
    if e: return e
    if u == g.u['u']: return err('حساب خودتان را نمی‌توانید حذف کنید')
    db().execute('delete from users where u=?', (u,)); db().commit(); return jsonify(ok=True)

# ---------------- catalog ----------------
@app.get('/api/catalog')
def cat_get(): return jsonify(items=json.loads(db().execute("select v from kv where k='cat'").fetchone()[0]))

@app.route('/api/catalog', methods=['PUT'])
def cat_put():
    e = need('sup')
    if e: return e
    out = []
    for c in (j().get('items') or [])[:200]:
        try:
            out.append({'n': str(c['n'])[:80], 'std': str(c.get('std', ''))[:80], 'unit': str(c.get('unit', ''))[:30], 'params': [str(x)[:40] for x in c.get('params', [])][:20],
                        'env': str(c.get('env', ''))[:80], 'cost': float(c.get('cost') or 0), 'iso': bool(c.get('iso'))})
        except Exception: return err('داده آزمون نامعتبر')
    db().execute("update kv set v=? where k='cat'", (json.dumps(out, ensure_ascii=False),)); db().commit(); return jsonify(ok=True)

# ---------------- requests ----------------
CF = ['kind', 'salon', 'grade', 'batch', 'nb', 'ns', 'test', 'form', 'ctl', 'prio', 'due', 'need', 'fmt', 'cond', 'note']
TR = {'cust': {('draft', 'draft'), ('draft', 'sup'), ('sup', 'sup'), ('sup', 'draft'), ('cust', 'done'), ('cust', 'sup')},
      'sup': {('sup', 'off'), ('sup', 'draft'), ('sup', 'sup'), ('supR', 'cust'), ('supR', 'offR')},
      'off': {('off', 'an'), ('off', 'draft'), ('offR', 'supR'), ('offR', 'an')},
      'an': {('an', 'offR')}}

def item(r): d = json.loads(r['data']); d.update(id=r['id'], st=r['st'], by=r['by']); return d
def clean(d, keys): return {k: str(d[k])[:2000] for k in keys if k in d and d[k] is not None}
def notify_sup(r, title):
    for s in db().execute("select email from users where role='sup' and email!=''"): mail(s['email'], title, f'درخواست شماره {r} در انتظار بررسی است.')

@app.get('/api/requests')
def rq_list():
    u = g.u; q = db().execute('select * from requests order by id').fetchall()
    out = [item(r) for r in q]
    if u['role'] in CUST: out = [x for x in out if x['by'] == u['u']]
    elif u['role'] == 'an': out = [x for x in out if x['st'] == 'an' and x.get('analyst') == u['name']]
    return jsonify(items=out)

@app.post('/api/requests')
def rq_new():
    u = g.u; d = j(); st = d.get('st')
    if u['role'] in CUST:
        if st not in ('draft', 'sup'): return err('وضعیت نامعتبر')
        data = clean(d, CF); by = u['u']; data['byName'] = u['name']
    elif u['role'] == 'sup':
        st = 'off'; by = 'ext'; data = clean(d, ['batch', 'test', 'ext']); data['byName'] = data.get('ext', ''); data.update(prio='عادی', kind='محصولات')
    else: return err('دسترسی ندارید', 403)
    if not str(data.get('batch', '')).strip(): return err('بچ نامبر الزامی است')
    data.setdefault('prio', 'عادی'); data['prio'] = data['prio'] if data['prio'] in ('عادی', 'فوری') else 'عادی'
    data['date'] = stamp(); data['log'] = [f'{stamp()} — ثبت درخواست ({LABEL[u["role"]]}: {u["name"]})']
    cur = db().execute('insert into requests(by,st,data) values(?,?,?)', (by, st, json.dumps(data, ensure_ascii=False))); db().commit()
    if st == 'sup': notify_sup(cur.lastrowid, 'درخواست جدید ثبت شد')
    return jsonify(id=cur.lastrowid)

@app.put('/api/requests/<int:i>')
def rq_upd(i):
    u = g.u; role = 'cust' if u['role'] in CUST else u['role']; d = j(); to = d.get('to'); f = d.get('fields') or {}
    r = db().execute('select * from requests where id=?', (i,)).fetchone()
    if not r: return err('یافت نشد', 404)
    x = item(r); fr = r['st']
    if (fr, to) not in TR[role]: return err('این تغییر وضعیت برای نقش شما مجاز نیست', 403)
    if role == 'cust' and x['by'] != u['u']: return err('دسترسی ندارید', 403)
    if role == 'an' and x.get('analyst') != u['name']: return err('این کار به شما ارجاع نشده است', 403)
    upd = {}
    if role == 'cust' and fr in ('draft', 'sup') and to in ('draft', 'sup'):
        upd = clean(f, CF)
        if upd.get('prio') not in (None, 'عادی', 'فوری'): upd.pop('prio')
    elif role == 'cust' and (fr, to) == ('cust', 'sup'): upd = {'repeat': True, 'res': None}
    elif role == 'sup' and fr == 'sup':
        upd = clean(f, ['snote', 'prio'])
        if upd.get('prio') not in (None, 'عادی', 'فوری'): upd.pop('prio')
    elif role == 'off' and to == 'an':
        a = str(f.get('analyst', ''))
        if not db().execute("select 1 from users where role='an' and name=?", (a,)).fetchone(): return err('کارشناس نامعتبر است')
        upd = {'analyst': a, 'onote': str(f.get('onote', ''))[:2000], 'res': None, 'refDate': stamp()}
    elif role == 'an':
        try:
            res = f['res']; fin = float(res['final']); assert math.isfinite(fin)
            ps = [{'n': str(p['n'])[:40], 'v': float(p['v'])} for p in res.get('params', [])][:20]
        except Exception: return err('نتیجه نامعتبر است')
        upd = {'res': {'final': fin, 'params': ps, 'env': str(res.get('env', ''))[:100], 'date': stamp()}}
    x.update(upd); x.pop('id'); x.pop('st'); x.pop('by')
    x['log'].append(f'{stamp()} — {str(d.get("note", ""))[:120] or "تغییر وضعیت"} ({LABEL[u["role"]]}: {u["name"]})')
    db().execute('update requests set st=?,data=? where id=?', (to, json.dumps(x, ensure_ascii=False), i)); db().commit()
    if to == 'sup' and fr != 'sup': notify_sup(i, 'درخواست جدید/تکرار برای بررسی')
    if to == 'cust':
        cu = db().execute('select email from users where u=?', (r['by'],)).fetchone()
        if cu: mail(cu['email'], 'نتیجه آزمون شما آماده است', f'نتیجه درخواست شماره {i} در سامانه قابل مشاهده است.')
    return jsonify(ok=True)

init()
if __name__ == '__main__':
    app.run(host=os.environ.get('HOST', '127.0.0.1'), port=int(os.environ.get('PORT', 8000)))
