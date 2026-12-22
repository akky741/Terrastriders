import os, json, sqlite3, secrets
from pathlib import Path
from functools import wraps
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import pyotp, qrcode, io, base64

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / 'terrastriders.db'
UPLOAD_DIR = BASE_DIR / 'static' / 'uploads'
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}
app = Flask(__name__)
# Keep the session signing key stable between restarts so admin sessions and
# security settings behave consistently on a local installation. Set SECRET_KEY
# in the environment when deploying to a hosted server.
def load_secret_key():
    env_key = os.environ.get('SECRET_KEY')
    if env_key:
        return env_key
    key_file = BASE_DIR / '.flask_secret_key'
    if key_file.exists():
        return key_file.read_text(encoding='utf-8').strip()
    key = secrets.token_urlsafe(48)
    key_file.write_text(key, encoding='utf-8')
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return key

app.config.update(SECRET_KEY=load_secret_key(), MAX_CONTENT_LENGTH=8*1024*1024)


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS admins (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, totp_secret TEXT);
        CREATE TABLE IF NOT EXISTS expeditions (id TEXT PRIMARY KEY, data TEXT NOT NULL, sort_order INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS enquiries (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT NOT NULL, hub TEXT, group_size TEXT, preferred_date TEXT, expedition TEXT, source TEXT, message TEXT, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS page_content (content_key TEXT PRIMARY KEY, content_value TEXT NOT NULL, content_type TEXT NOT NULL DEFAULT 'text');
        ''')
        # Upgrade databases created by the previous version.
        cols=[r['name'] for r in con.execute('PRAGMA table_info(admins)')]
        if 'totp_secret' not in cols: con.execute('ALTER TABLE admins ADD COLUMN totp_secret TEXT')
        if not con.execute('SELECT id FROM admins LIMIT 1').fetchone():
            username = os.environ.get('ADMIN_USERNAME', 'admin')
            password = os.environ.get('ADMIN_PASSWORD', 'TerraChangeMe123!')
            con.execute('INSERT INTO admins(username,password_hash) VALUES(?,?)', (username, generate_password_hash(password)))
        if not con.execute('SELECT id FROM expeditions LIMIT 1').fetchone():
            seed = json.loads((BASE_DIR/'data_seed.json').read_text(encoding='utf-8'))
            for i, item in enumerate(seed):
                con.execute('INSERT INTO expeditions(id,data,sort_order) VALUES(?,?,?)', (item['id'], json.dumps(item,ensure_ascii=False), i))
        defaults = {'brand_name':'TerraStriders','contact_email':'dispatch@terrastriders.in','contact_phone':'+91 98204 71920','tagline':'Stride Beyond Boundaries','logo_filename':'','background_filename':''}
        for k,v in defaults.items(): con.execute('INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)',(k,v))


def get_settings():
    with db() as con:
        return {r['key']:r['value'] for r in con.execute('SELECT key,value FROM settings')}


def get_expeditions():
    with db() as con:
        return [json.loads(r['data']) for r in con.execute('SELECT data FROM expeditions ORDER BY sort_order,id')]


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get('admin_id'):
            return redirect(url_for('login', next=request.path))
        return fn(*args, **kwargs)
    return wrapper


@app.context_processor
def inject_settings():
    return {'settings': get_settings()}


@app.route('/')
def home():
    return render_template('index.html', expeditions=get_expeditions())


@app.route('/admin/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        code = ''.join(ch for ch in request.form.get('otp', '') if ch.isdigit())

        with db() as con:
            user = con.execute('SELECT * FROM admins WHERE username=?', (username,)).fetchone()

        if not user or not check_password_hash(user['password_hash'], password):
            flash('Incorrect username or password.', 'error')
            return render_template('login.html', authenticator_enabled=bool(user and user['totp_secret']))

        # First successful password login starts one-time authenticator enrollment.
        if not user['totp_secret']:
            session.clear()
            session['setup_admin_id'] = user['id']
            session['setup_admin_username'] = user['username']
            return redirect(url_for('authenticator_setup'))

        if len(code) != 6 or not pyotp.TOTP(user['totp_secret']).verify(code, valid_window=1):
            flash('Authenticator code is incorrect or expired. Check your phone and try the current 6-digit code.', 'error')
            return render_template('login.html', authenticator_enabled=True)

        session.clear()
        session['admin_id'] = user['id']
        session['admin_username'] = user['username']
        session.permanent = True
        return redirect(request.args.get('next') or url_for('dashboard'))

    with db() as con:
        user = con.execute('SELECT totp_secret FROM admins ORDER BY id LIMIT 1').fetchone()
    return render_template('login.html', authenticator_enabled=bool(user and user['totp_secret']))

@app.route('/admin/authenticator-setup', methods=['GET','POST'])
def authenticator_setup():
    uid=session.get('setup_admin_id')
    if not uid: return redirect(url_for('login'))
    with db() as con: user=con.execute('SELECT * FROM admins WHERE id=?',(uid,)).fetchone()
    if not user: session.clear(); return redirect(url_for('login'))
    secret=session.get('pending_totp_secret')
    if not secret:
        secret = pyotp.random_base32()
        session['pending_totp_secret'] = secret
    uri=pyotp.TOTP(secret).provisioning_uri(name=user['username'],issuer_name='TerraStriders Admin')
    qr=qrcode.QRCode(box_size=7,border=3); qr.add_data(uri); qr.make(fit=True)
    image=qr.make_image(fill_color='black',back_color='white'); buf=io.BytesIO(); image.save(buf,format='PNG')
    qr_data='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
    if request.method=='POST':
        code=request.form.get('otp','').replace(' ','')
        if pyotp.TOTP(secret).verify(code,valid_window=1):
            with db() as con:
                con.execute('UPDATE admins SET totp_secret=? WHERE id=?', (secret, uid))
            session.clear()
            flash('Authenticator setup completed. Sign in again with your password and the 6-digit code.', 'success')
            return redirect(url_for('login'))
        flash('That code did not verify. Try the current code from your authenticator app.','error')
    return render_template('authenticator_setup.html',qr_data=qr_data,secret=secret)


@app.route('/admin/logout')
def logout():
    session.clear(); return redirect(url_for('login'))


@app.route('/admin')
@admin_required
def dashboard():
    with db() as con:
        trek_count=con.execute('SELECT COUNT(*) FROM expeditions').fetchone()[0]
        enquiry_count=con.execute('SELECT COUNT(*) FROM enquiries').fetchone()[0]
        recent=con.execute('SELECT * FROM enquiries ORDER BY id DESC LIMIT 8').fetchall()
    return render_template('dashboard.html', trek_count=trek_count, enquiry_count=enquiry_count, recent=recent)


@app.route('/admin/expeditions')
@admin_required
def expedition_list():
    return render_template('expeditions.html', expeditions=get_expeditions())


@app.route('/admin/expeditions/new', methods=['GET','POST'])
@app.route('/admin/expeditions/<item_id>/edit', methods=['GET','POST'])
@admin_required
def expedition_edit(item_id=None):
    item=next((x for x in get_expeditions() if x['id']==item_id), {}) if item_id else {}
    if request.method=='POST':
        data={
          'id':request.form.get('id','').strip().lower().replace(' ','-'), 'shortName':request.form.get('shortName','').strip(),
          'title':request.form.get('title','').strip(), 'region':request.form.get('region','sahyadri'), 'terrain':request.form.get('terrain','fort'),
          'terrainLabel':request.form.get('terrainLabel','').strip(), 'difficulty':request.form.get('difficulty','Moderate'),
          'altitude':request.form.get('altitude','').strip(), 'distance':request.form.get('distance','').strip(), 'duration':request.form.get('duration','').strip(),
          'hubs':[x.strip() for x in request.form.get('hubs','Mumbai, Pune').split(',') if x.strip()], 'nextDeparture':request.form.get('nextDeparture','').strip(),
          'seatsLeft':int(request.form.get('seatsLeft') or 0), 'price':request.form.get('price','').strip(), 'coordinates':request.form.get('coordinates','').strip(),
          'sparklinePoints':item.get('sparklinePoints','0,60 80,40 160,20 240,35 320,15'), 'image':request.form.get('image','').strip(),
          'summary':request.form.get('summary','').strip(), 'itinerary':[x.strip() for x in request.form.get('itinerary','').splitlines() if x.strip()],
          'gear':[x.strip() for x in request.form.get('gear','').splitlines() if x.strip()]}
        if not data['id'] or not data['title']:
            flash('ID and title are required.','error')
        else:
            with db() as con:
                exists=con.execute('SELECT id FROM expeditions WHERE id=?',(data['id'],)).fetchone()
                if item_id and item_id != data['id']:
                    con.execute('DELETE FROM expeditions WHERE id=?',(item_id,)); exists=None
                if exists:
                    con.execute('UPDATE expeditions SET data=? WHERE id=?',(json.dumps(data,ensure_ascii=False),data['id']))
                else:
                    order=con.execute('SELECT COALESCE(MAX(sort_order),0)+1 FROM expeditions').fetchone()[0]
                    con.execute('INSERT INTO expeditions(id,data,sort_order) VALUES(?,?,?)',(data['id'],json.dumps(data,ensure_ascii=False),order))
            flash('Expedition saved.','success'); return redirect(url_for('expedition_list'))
        item=data
    return render_template('expedition_form.html', item=item, is_new=not bool(item_id))


@app.post('/admin/expeditions/<item_id>/delete')
@admin_required
def expedition_delete(item_id):
    with db() as con: con.execute('DELETE FROM expeditions WHERE id=?',(item_id,))
    flash('Expedition deleted.','success'); return redirect(url_for('expedition_list'))


@app.route('/admin/enquiries')
@admin_required
def enquiries():
    with db() as con: rows=con.execute('SELECT * FROM enquiries ORDER BY id DESC').fetchall()
    return render_template('enquiries.html', rows=rows)


@app.route('/admin/enquiries/<int:enquiry_id>/edit', methods=['GET', 'POST'])
@admin_required
def enquiry_edit(enquiry_id):
    with db() as con:
        row = con.execute('SELECT * FROM enquiries WHERE id=?', (enquiry_id,)).fetchone()
        if not row:
            abort(404)
        if request.method == 'POST':
            fields = ('name','phone','hub','group_size','preferred_date','expedition','source','message')
            values = [request.form.get(k, '').strip() for k in fields]
            if not values[0] or not values[1]:
                flash('Customer name and phone are required.', 'error')
            else:
                con.execute('UPDATE enquiries SET name=?,phone=?,hub=?,group_size=?,preferred_date=?,expedition=?,source=?,message=? WHERE id=?', (*values, enquiry_id))
                flash('Enquiry updated.', 'success')
                return redirect(url_for('enquiries'))
            row = dict(row) | dict(zip(fields, values))
    return render_template('enquiry_edit.html', enquiry=row)


@app.post('/admin/enquiries/<int:enquiry_id>/delete')
@admin_required
def enquiry_delete(enquiry_id):
    with db() as con: con.execute('DELETE FROM enquiries WHERE id=?',(enquiry_id,))
    flash('Enquiry deleted.','success'); return redirect(url_for('enquiries'))


@app.route('/admin/settings', methods=['GET','POST'])
@admin_required
def admin_settings():
    if request.method=='POST':
        with db() as con:
            for key in ['brand_name','contact_email','contact_phone','tagline']:
                con.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,request.form.get(key,'').strip()))
            for key in ['logo','background']:
                f=request.files.get(key)
                if f and f.filename:
                    ext=Path(f.filename).suffix.lower().lstrip('.')
                    if ext not in ALLOWED_EXTENSIONS: flash(f'Unsupported {key} image type.','error'); continue
                    filename=secure_filename(f'{key}_{secrets.token_hex(8)}.{ext}')
                    f.save(UPLOAD_DIR/filename)
                    setting_key='logo_filename' if key=='logo' else 'background_filename'
                    con.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(setting_key,filename))
        flash('Website settings saved.','success'); return redirect(url_for('admin_settings'))
    return render_template('settings.html', settings=get_settings())


@app.route('/admin/change-password', methods=['GET','POST'])
@admin_required
def change_password():
    if request.method=='POST':
        old=request.form.get('old_password',''); new=request.form.get('new_password','')
        with db() as con: user=con.execute('SELECT * FROM admins WHERE id=?',(session['admin_id'],)).fetchone()
        if not check_password_hash(user['password_hash'],old): flash('Current password is incorrect.','error')
        elif len(new)<12: flash('Use at least 12 characters for the new password.','error')
        else:
            with db() as con: con.execute('UPDATE admins SET password_hash=? WHERE id=?',(generate_password_hash(new),session['admin_id']))
            flash('Password changed successfully.','success'); return redirect(url_for('dashboard'))
    return render_template('change_password.html')


@app.route('/admin/site-content', methods=['GET','POST'])
@admin_required
def site_content():
    if request.method=='POST':
        payload=request.form
        with db() as con:
            reset_key = payload.get('reset_key', '').strip()
            if reset_key:
                con.execute('DELETE FROM page_content WHERE content_key=?', (reset_key,))
                flash('This field has been restored to its original website content.', 'success')
                return redirect(url_for('site_content'))
            for key,value in payload.items():
                if key.startswith('text__') or key.startswith('image__'):
                    typ='image' if key.startswith('image__') else 'text'
                    clean=value.strip()
                    con.execute('INSERT INTO page_content(content_key,content_value,content_type) VALUES(?,?,?) ON CONFLICT(content_key) DO UPDATE SET content_value=excluded.content_value,content_type=excluded.content_type',(key,clean,typ))
            for key,upload in request.files.items():
                if key.startswith('upload__') and upload and upload.filename:
                    ext=Path(upload.filename).suffix.lower().lstrip('.')
                    if ext not in ALLOWED_EXTENSIONS: continue
                    filename=secure_filename(f'page_{secrets.token_hex(10)}.{ext}')
                    upload.save(UPLOAD_DIR/filename)
                    content_key='image__'+key[len('upload__'):]
                    con.execute('INSERT INTO page_content(content_key,content_value,content_type) VALUES(?,?,?) ON CONFLICT(content_key) DO UPDATE SET content_value=excluded.content_value,content_type=excluded.content_type',(content_key,'/static/uploads/'+filename,'image'))
        flash('Website content saved and published.','success')
        return redirect(url_for('site_content'))
    with db() as con: overrides={r['content_key']:r['content_value'] for r in con.execute('SELECT * FROM page_content')}
    manifest=json.loads((BASE_DIR/'content_manifest.json').read_text(encoding='utf-8'))
    return render_template('site_content.html',manifest=manifest,overrides=overrides)

@app.get('/api/site-settings')
def public_site_settings():
    st=get_settings()
    return jsonify(logo_url=(url_for('static',filename='uploads/'+st['logo_filename']) if st.get('logo_filename') else None), background_url=(url_for('static',filename='uploads/'+st['background_filename']) if st.get('background_filename') else None))

@app.get('/api/site-content')
def public_site_content():
    with db() as con: rows=con.execute('SELECT content_key,content_value,content_type FROM page_content').fetchall()
    return jsonify({r['content_key']:{'value':r['content_value'],'type':r['content_type']} for r in rows})

@app.post('/api/enquiries')
def create_enquiry():
    data=request.get_json(silent=True) or {}
    name=str(data.get('name','')).strip(); phone=str(data.get('phone','')).strip()
    if not name or not phone: return jsonify(error='Name and phone are required'),400
    with db() as con:
        con.execute('''INSERT INTO enquiries(name,phone,hub,group_size,preferred_date,expedition,source,message,created_at) VALUES(?,?,?,?,?,?,?,?,?)''',
          (name[:120],phone[:40],str(data.get('hub',''))[:100],str(data.get('group_size',''))[:100],str(data.get('preferred_date',''))[:30],str(data.get('expedition',''))[:200],str(data.get('source','Website'))[:100],str(data.get('message',''))[:1000],datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
    return jsonify(ok=True),201


@app.errorhandler(413)
def too_large(_): return 'File is too large. Maximum upload size is 8 MB.',413


init_db()
if __name__ == '__main__':
    app.run(host='127.0.0.1', port=int(os.environ.get('PORT',5000)), debug=False)
