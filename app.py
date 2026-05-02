"""
Dinesh Chilka - Trainer Portfolio
Flask single-file application with full CMS admin panel.

Run:   python3 app.py
Then:  open http://localhost:5000
Admin: http://localhost:5000/admin/login
       email: admin@portfolio.com  |  password: admin123
"""
import os
import secrets
import sqlite3
from datetime import datetime
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask import (
    Flask, g, request, session, redirect, url_for,
    render_template, flash, abort, jsonify, send_from_directory
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "portfolio.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")

ALLOWED_IMG  = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
ALLOWED_VID  = {'mp4', 'webm', 'mov', 'avi'}
ALLOWED_DOC  = {'pdf', 'doc', 'docx'}
ALLOWED_ANY  = ALLOWED_IMG | ALLOWED_VID | ALLOWED_DOC

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dinesh-portfolio-secret-key-2025")
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100 MB

for folder in ['photos', 'videos', 'documents', 'cv', 'logos']:
    os.makedirs(os.path.join(UPLOAD_FOLDER, folder), exist_ok=True)


# ---------- helpers ----------
def allowed(filename, exts):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in exts


def save_upload(file, subfolder, allowed_exts):
    if not file or file.filename == '':
        return None
    if not allowed(file.filename, allowed_exts):
        return None
    fname = secure_filename(file.filename)
    # prepend timestamp to avoid collisions
    fname = f"{int(datetime.utcnow().timestamp())}_{fname}"
    path = os.path.join(UPLOAD_FOLDER, subfolder, fname)
    file.save(path)
    return f"/static/uploads/{subfolder}/{fname}"


# ---------- Database ----------
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_):
    db = g.pop('db', None)
    if db:
        db.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS about (
    id               INTEGER PRIMARY KEY,
    name             TEXT    DEFAULT 'Dinesh Chilka',
    title            TEXT    DEFAULT 'Corporate & College Trainer',
    tagline          TEXT    DEFAULT '',
    bio              TEXT    DEFAULT '',
    photo_url        TEXT    DEFAULT '',
    email            TEXT    DEFAULT '',
    phone            TEXT    DEFAULT '',
    linkedin_url     TEXT    DEFAULT '',
    cv_file          TEXT    DEFAULT '',
    years_experience INTEGER DEFAULT 0,
    location         TEXT    DEFAULT 'Bangalore, India',
    students_trained INTEGER DEFAULT 0,
    colleges_trained INTEGER DEFAULT 0,
    corporates_trained INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS trainings (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    type             TEXT    NOT NULL CHECK(type IN ('corporate','college')),
    institution_name TEXT    NOT NULL,
    program_name     TEXT    NOT NULL,
    description      TEXT    DEFAULT '',
    duration         TEXT    DEFAULT '',
    date_from        TEXT    DEFAULT '',
    date_to          TEXT    DEFAULT '',
    location         TEXT    DEFAULT '',
    feedback_rating  REAL    DEFAULT 0,
    participants_count INTEGER DEFAULT 0,
    thumbnail_url    TEXT    DEFAULT '',
    logo_url         TEXT    DEFAULT '',
    is_featured      INTEGER DEFAULT 0,
    created_at       TEXT    DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS training_media (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    training_id INTEGER NOT NULL REFERENCES trainings(id) ON DELETE CASCADE,
    media_type  TEXT    NOT NULL CHECK(media_type IN ('photo','video')),
    url         TEXT    NOT NULL,
    caption     TEXT    DEFAULT ''
);

CREATE TABLE IF NOT EXISTS training_feedback (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    training_id      INTEGER NOT NULL REFERENCES trainings(id) ON DELETE CASCADE,
    participant_name TEXT    DEFAULT 'Anonymous',
    feedback_text    TEXT    NOT NULL,
    rating           INTEGER DEFAULT 5,
    created_at       TEXT    DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS technologies (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT    NOT NULL,
    icon       TEXT    DEFAULT '💻',
    category   TEXT    DEFAULT 'General',
    color      TEXT    DEFAULT '#4F46E5',
    sort_order INTEGER DEFAULT 0,
    is_active  INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS skills (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL,
    category         TEXT    DEFAULT 'Technical',
    icon             TEXT    DEFAULT '⚡',
    experience_years REAL    DEFAULT 0,
    proficiency      INTEGER DEFAULT 80,
    sort_order       INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS languages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    proficiency TEXT    DEFAULT 'Fluent',
    flag_emoji  TEXT    DEFAULT ''
);

CREATE TABLE IF NOT EXISTS experience (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    company     TEXT    NOT NULL,
    role        TEXT    NOT NULL,
    description TEXT    DEFAULT '',
    start_date  TEXT    DEFAULT '',
    end_date    TEXT    DEFAULT '',
    location    TEXT    DEFAULT '',
    logo_url    TEXT    DEFAULT '',
    is_current  INTEGER DEFAULT 0,
    sort_order  INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS experience_media (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    experience_id INTEGER NOT NULL REFERENCES experience(id) ON DELETE CASCADE,
    media_type    TEXT    NOT NULL CHECK(media_type IN ('photo','document')),
    url           TEXT    NOT NULL,
    caption       TEXT    DEFAULT ''
);

CREATE TABLE IF NOT EXISTS certifications (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT    NOT NULL,
    issuer      TEXT    NOT NULL,
    issue_date  TEXT    DEFAULT '',
    credential_url TEXT DEFAULT '',
    badge_color TEXT    DEFAULT '#1e3a8a',
    icon        TEXT    DEFAULT '🏆',
    sort_order  INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS trusted_by (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    logo_url    TEXT    DEFAULT '',
    type        TEXT    DEFAULT 'college',
    sort_order  INTEGER DEFAULT 0,
    is_active   INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS admin_users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT    UNIQUE NOT NULL,
    password_hash TEXT    NOT NULL,
    name          TEXT    NOT NULL
);
"""


def init_db():
    first_time = not os.path.exists(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    # Add columns introduced after initial release (safe to run every time)
    for stmt in [
        "ALTER TABLE certifications ADD COLUMN badge_url TEXT DEFAULT ''",
        "ALTER TABLE trusted_by ADD COLUMN website_url TEXT DEFAULT ''",
    ]:
        try:
            conn.execute(stmt)
        except Exception:
            pass
    conn.commit()
    if first_time:
        _seed(conn)
    conn.close()


def _hash(password):
    return generate_password_hash(password, method='pbkdf2:sha256')


def _seed(conn):
    conn.execute(
        "INSERT OR IGNORE INTO admin_users (email, password_hash, name) VALUES (?,?,?)",
        ("admin@portfolio.com", _hash("admin123"), "Dinesh Chilka"),
    )

    conn.execute("""
        INSERT OR IGNORE INTO about (id, name, title, tagline, bio,
            email, phone, linkedin_url, years_experience, location,
            students_trained, colleges_trained, corporates_trained)
        VALUES (1,
            'Dinesh Chilka',
            'Corporate & College Trainer | Data Analytics Expert',
            'Transforming Careers Through Practical, Industry-Focused Training',
            'I am a passionate Corporate and College Trainer with deep expertise in Data Analytics, Business Intelligence, and emerging technologies like Generative AI.\n\nOver the years I have trained 500+ students and professionals across top engineering colleges and leading corporations — helping them build real-world skills that employers actually demand.\n\nMy training philosophy is simple: hands-on, project-based learning that bridges the gap between academic knowledge and industry requirements. Every session I deliver is crafted to be engaging, practical, and career-ready.',
            'dinesh@upskillway.in', '+91-9XXXXXXXXX',
            'https://www.linkedin.com/in/dinesh-chilka/',
            5, 'Bangalore, India', 500, 10, 5)
    """)

    for t in [
        ('college','GSSS College, Mysore','Tableau & Power BI Training',
         'Comprehensive data visualization training covering Tableau and Power BI for engineering students, focusing on real-world dashboards and reports.',
         '1 Month','2025-03-25','2025-04-25','Mysore, Karnataka',4.5,120,1),
        ('college','BMS Institute of Technology & Management','Data Analyst Certificate Course',
         '15-day intensive Data Analyst certification covering Excel, SQL, Python, and Tableau with live projects.',
         '15 Days','2025-09-01','2025-09-15','Bengaluru',4.5,45,1),
        ('college','AIT College, Pune','Data Visualization Workshop',
         '2-day hands-on workshop on data visualization tools. Practical, engaging, and career-ready training.',
         '2 Days','2025-10-01','2025-10-02','Pune, Maharashtra',4.5,20,0),
        ('college','St. Claret College','Gen AI & Prompt Engineering',
         'Industry-level training on Generative AI and Prompt Engineering — from fundamentals to real-world applications.',
         '19 Days','2025-07-13','2025-07-31','Bangalore',4.5,40,1),
        ('college','AMC Engineering College','Python & AI-ML & Gen AI',
         'Comprehensive training on Python, Machine Learning, and Generative AI with hands-on projects.',
         '19 Days','2025-10-13','2025-10-31','Bangalore',4.5,35,1),
    ]:
        conn.execute("""INSERT INTO trainings
            (type,institution_name,program_name,description,duration,
             date_from,date_to,location,feedback_rating,participants_count,is_featured)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""", t)

    for tech in [
        ('Tableau','📊','Data Visualization','#E97627',1),
        ('Power BI','📈','Data Visualization','#F2C811',2),
        ('Python','🐍','Programming','#3776AB',3),
        ('AI & Machine Learning','🤖','AI / ML','#FF6B6B',4),
        ('Generative AI','✨','AI / ML','#8B5CF6',5),
        ('Prompt Engineering','💡','AI / ML','#EC4899',6),
        ('SQL','🗄️','Database','#336791',7),
        ('Excel & Power Query','📋','Data Analytics','#217346',8),
        ('Data Analytics','🔍','Analytics','#0EA5E9',9),
        ('Business Intelligence','💼','Analytics','#F59E0B',10),
    ]:
        conn.execute("""INSERT INTO technologies (name,icon,category,color,sort_order,is_active)
            VALUES (?,?,?,?,?,1)""", tech)

    for sk in [
        ('Excel & Power Query','Data Analytics','📋',6,95,1),
        ('Tableau','Data Visualization','📊',4,92,2),
        ('Data Analytics','Analytics','🔍',5,92,3),
        ('SQL','Database','🗄️',5,90,4),
        ('Power BI','Data Visualization','📈',4,90,5),
        ('Python','Programming','🐍',5,88,6),
        ('Prompt Engineering','AI / ML','💡',2,87,7),
        ('Generative AI','AI / ML','🤖',3,85,8),
        ('Machine Learning','AI / ML','🧠',3,80,9),
        ('Training & Facilitation','Soft Skills','🎓',5,95,10),
    ]:
        conn.execute("""INSERT INTO skills (name,category,icon,experience_years,proficiency,sort_order)
            VALUES (?,?,?,?,?,?)""", sk)

    for lang in [
        ('English','Fluent','🇬🇧'),
        ('Hindi','Native','🇮🇳'),
        ('Kannada','Native','🇮🇳'),
        ('Telugu','Native','🇮🇳'),
    ]:
        conn.execute("INSERT INTO languages (name,proficiency,flag_emoji) VALUES (?,?,?)", lang)

    for cert in [
        ('Certified Data Analytics Trainer','Upskillway','2023','#1e3a8a','📊',1),
        ('Power BI & Tableau Specialist','Microsoft Learn','2022','#F2C811','📈',2),
        ('Python for Data Science','Coursera','2022','#3776AB','🐍',3),
        ('Generative AI & Prompt Engineering','Google','2024','#8B5CF6','🤖',4),
    ]:
        conn.execute("""INSERT INTO certifications (title,issuer,issue_date,badge_color,icon,sort_order)
            VALUES (?,?,?,?,?,?)""", cert)

    for inst in [
        ('GSSS College, Mysore','college',1),
        ('BMS Institute of Technology','college',2),
        ('AIT College, Pune','college',3),
        ('St. Claret College','college',4),
        ('AMC Engineering College','college',5),
    ]:
        conn.execute("INSERT INTO trusted_by (name,type,sort_order,is_active) VALUES (?,?,?,1)", inst)

    conn.commit()


# ---------- Auth ----------
def current_admin():
    uid = session.get('admin_id')
    if not uid:
        return None
    return get_db().execute("SELECT * FROM admin_users WHERE id=?", (uid,)).fetchone()


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not current_admin():
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return wrapper


# ---------- Public routes ----------
@app.route('/')
def index():
    db = get_db()
    about        = db.execute("SELECT * FROM about WHERE id=1").fetchone()
    corp_tr      = db.execute("SELECT * FROM trainings WHERE type='corporate' ORDER BY created_at DESC").fetchall()
    college_tr   = db.execute("SELECT * FROM trainings WHERE type='college'  ORDER BY created_at DESC").fetchall()
    techs        = db.execute("SELECT * FROM technologies WHERE is_active=1 ORDER BY sort_order").fetchall()
    skills       = db.execute("SELECT * FROM skills ORDER BY sort_order").fetchall()
    langs        = db.execute("SELECT * FROM languages").fetchall()
    experience   = db.execute("SELECT * FROM experience ORDER BY sort_order, start_date DESC").fetchall()
    certs        = db.execute("SELECT * FROM certifications ORDER BY sort_order").fetchall()
    trusted      = db.execute("SELECT * FROM trusted_by WHERE is_active=1 ORDER BY sort_order").fetchall()

    # media for each training
    def enrich_trainings(trlist):
        result = []
        for t in trlist:
            photos = db.execute(
                "SELECT * FROM training_media WHERE training_id=? AND media_type='photo'", (t['id'],)
            ).fetchall()
            videos = db.execute(
                "SELECT * FROM training_media WHERE training_id=? AND media_type='video'", (t['id'],)
            ).fetchall()
            feedback = db.execute(
                "SELECT * FROM training_feedback WHERE training_id=? ORDER BY created_at DESC LIMIT 3", (t['id'],)
            ).fetchall()
            result.append({'t': t, 'photos': photos, 'videos': videos, 'feedback': feedback})
        return result

    return render_template('index.html',
        about=about,
        corp_trainings=enrich_trainings(corp_tr),
        college_trainings=enrich_trainings(college_tr),
        techs=techs,
        skills=skills,
        langs=langs,
        experience=experience,
        certs=certs,
        trusted=trusted,
    )


@app.route('/download-cv')
def download_cv():
    db = get_db()
    about = db.execute("SELECT cv_file FROM about WHERE id=1").fetchone()
    if not about or not about['cv_file']:
        flash("CV not uploaded yet.", "info")
        return redirect(url_for('index'))
    # cv_file is like /static/uploads/cv/filename.pdf
    parts = about['cv_file'].lstrip('/').split('/', 2)  # ['static','uploads','cv/file.pdf']
    filepath = os.path.join(BASE_DIR, *parts)
    directory = os.path.dirname(filepath)
    filename  = os.path.basename(filepath)
    return send_from_directory(directory, filename, as_attachment=True)


# ---------- Admin auth ----------
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if current_admin():
        return redirect(url_for('admin_dashboard'))
    if request.method == 'POST':
        email    = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        user = get_db().execute("SELECT * FROM admin_users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user['password_hash'], password):
            session['admin_id'] = user['id']
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for('admin_dashboard'))
        flash("Invalid email or password.", "error")
    return render_template('admin/login.html')


@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_id', None)
    return redirect(url_for('admin_login'))


# ---------- Admin dashboard ----------
@app.route('/admin/')
@app.route('/admin')
@admin_required
def admin_dashboard():
    db = get_db()
    stats = {
        'trainings':   db.execute("SELECT COUNT(*) AS c FROM trainings").fetchone()['c'],
        'corporate':   db.execute("SELECT COUNT(*) AS c FROM trainings WHERE type='corporate'").fetchone()['c'],
        'college':     db.execute("SELECT COUNT(*) AS c FROM trainings WHERE type='college'").fetchone()['c'],
        'skills':      db.execute("SELECT COUNT(*) AS c FROM skills").fetchone()['c'],
        'techs':       db.execute("SELECT COUNT(*) AS c FROM technologies WHERE is_active=1").fetchone()['c'],
        'students':    db.execute("SELECT COALESCE(SUM(participants_count),0) AS s FROM trainings").fetchone()['s'],
    }
    recent = db.execute("SELECT * FROM trainings ORDER BY created_at DESC LIMIT 5").fetchall()
    return render_template('admin/dashboard.html', stats=stats, recent=recent, admin=current_admin())


# ---------- Admin: About ----------
@app.route('/admin/about', methods=['GET', 'POST'])
@admin_required
def admin_about():
    db = get_db()
    about = db.execute("SELECT * FROM about WHERE id=1").fetchone()
    if request.method == 'POST':
        f = request.form
        photo_url = about['photo_url'] if about else ''
        cv_file   = about['cv_file']   if about else ''

        photo = request.files.get('photo')
        if photo and photo.filename:
            url = save_upload(photo, 'photos', ALLOWED_IMG)
            if url:
                photo_url = url

        cv = request.files.get('cv')
        if cv and cv.filename:
            url = save_upload(cv, 'cv', ALLOWED_DOC)
            if url:
                cv_file = url

        db.execute("""
            INSERT INTO about (id,name,title,tagline,bio,photo_url,email,phone,
                linkedin_url,cv_file,years_experience,location,
                students_trained,colleges_trained,corporates_trained)
            VALUES (1,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name, title=excluded.title,
                tagline=excluded.tagline, bio=excluded.bio,
                photo_url=CASE WHEN excluded.photo_url != '' THEN excluded.photo_url ELSE photo_url END,
                email=excluded.email, phone=excluded.phone,
                linkedin_url=excluded.linkedin_url,
                cv_file=CASE WHEN excluded.cv_file != '' THEN excluded.cv_file ELSE cv_file END,
                years_experience=excluded.years_experience,
                location=excluded.location,
                students_trained=excluded.students_trained,
                colleges_trained=excluded.colleges_trained,
                corporates_trained=excluded.corporates_trained
        """, (
            f.get('name',''), f.get('title',''), f.get('tagline',''), f.get('bio',''),
            photo_url, f.get('email',''), f.get('phone',''), f.get('linkedin_url',''),
            cv_file, int(f.get('years_experience') or 0), f.get('location',''),
            int(f.get('students_trained') or 0), int(f.get('colleges_trained') or 0),
            int(f.get('corporates_trained') or 0),
        ))
        db.commit()
        flash("About section updated!", "success")
        return redirect(url_for('admin_about'))
    return render_template('admin/about.html', about=about, admin=current_admin())


# ---------- Admin: Trainings ----------
@app.route('/admin/trainings')
@admin_required
def admin_trainings():
    db = get_db()
    trainings = db.execute("SELECT * FROM trainings ORDER BY type, created_at DESC").fetchall()
    return render_template('admin/trainings.html', trainings=trainings, admin=current_admin())


@app.route('/admin/training/new', methods=['GET', 'POST'])
@app.route('/admin/training/<int:tid>', methods=['GET', 'POST'])
@admin_required
def admin_training_form(tid=None):
    db = get_db()
    training = None
    media    = []
    feedback = []
    if tid:
        training = db.execute("SELECT * FROM trainings WHERE id=?", (tid,)).fetchone()
        if not training:
            abort(404)
        media    = db.execute("SELECT * FROM training_media WHERE training_id=?", (tid,)).fetchall()
        feedback = db.execute("SELECT * FROM training_feedback WHERE training_id=? ORDER BY created_at DESC", (tid,)).fetchall()

    if request.method == 'POST':
        f = request.form
        thumb_url = training['thumbnail_url'] if training else ''
        logo_url  = training['logo_url']  if training else ''

        thumb = request.files.get('thumbnail')
        if thumb and thumb.filename:
            url = save_upload(thumb, 'photos', ALLOWED_IMG)
            if url:
                thumb_url = url

        logo = request.files.get('logo')
        if logo and logo.filename:
            url = save_upload(logo, 'logos', ALLOWED_IMG)
            if url:
                logo_url = url

        params = (
            f.get('type'), f.get('institution_name',''), f.get('program_name',''),
            f.get('description',''), f.get('duration',''),
            f.get('date_from',''), f.get('date_to',''),
            f.get('location',''), float(f.get('feedback_rating') or 0),
            int(f.get('participants_count') or 0),
            thumb_url, logo_url,
            1 if f.get('is_featured') else 0,
        )
        if tid:
            db.execute("""UPDATE trainings SET
                type=?,institution_name=?,program_name=?,description=?,duration=?,
                date_from=?,date_to=?,location=?,feedback_rating=?,participants_count=?,
                thumbnail_url=?,logo_url=?,is_featured=? WHERE id=?""",
                params + (tid,))
            flash("Training updated!", "success")
        else:
            db.execute("""INSERT INTO trainings
                (type,institution_name,program_name,description,duration,
                 date_from,date_to,location,feedback_rating,participants_count,
                 thumbnail_url,logo_url,is_featured)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", params)
            tid = db.execute("SELECT last_insert_rowid() AS id").fetchone()['id']
            flash("Training added!", "success")
        db.commit()
        return redirect(url_for('admin_training_form', tid=tid))

    return render_template('admin/training_form.html',
        training=training, media=media, feedback=feedback, admin=current_admin())


@app.route('/admin/training/<int:tid>/delete', methods=['POST'])
@admin_required
def admin_training_delete(tid):
    db = get_db()
    db.execute("DELETE FROM trainings WHERE id=?", (tid,))
    db.commit()
    flash("Training deleted.", "info")
    return redirect(url_for('admin_trainings'))


@app.route('/admin/training/<int:tid>/media/add', methods=['POST'])
@admin_required
def admin_training_media_add(tid):
    db = get_db()
    media_type = request.form.get('media_type', 'photo')
    caption    = request.form.get('caption', '')
    file = request.files.get('file')
    if media_type == 'photo':
        url = save_upload(file, 'photos', ALLOWED_IMG)
    else:
        url = save_upload(file, 'videos', ALLOWED_VID)
    if url:
        db.execute("INSERT INTO training_media (training_id,media_type,url,caption) VALUES (?,?,?,?)",
                   (tid, media_type, url, caption))
        db.commit()
        flash("Media added!", "success")
    else:
        flash("Invalid file type.", "error")
    return redirect(url_for('admin_training_form', tid=tid))


@app.route('/admin/training/media/<int:mid>/delete', methods=['POST'])
@admin_required
def admin_training_media_delete(mid):
    db = get_db()
    row = db.execute("SELECT training_id FROM training_media WHERE id=?", (mid,)).fetchone()
    db.execute("DELETE FROM training_media WHERE id=?", (mid,))
    db.commit()
    flash("Media removed.", "info")
    return redirect(url_for('admin_training_form', tid=row['training_id'] if row else 0))


@app.route('/admin/training/<int:tid>/feedback/add', methods=['POST'])
@admin_required
def admin_training_feedback_add(tid):
    db = get_db()
    db.execute("""INSERT INTO training_feedback (training_id,participant_name,feedback_text,rating)
        VALUES (?,?,?,?)""",
        (tid, request.form.get('participant_name','Anonymous'),
         request.form.get('feedback_text',''),
         int(request.form.get('rating') or 5)))
    db.commit()
    flash("Feedback added!", "success")
    return redirect(url_for('admin_training_form', tid=tid))


@app.route('/admin/training/feedback/<int:fid>/delete', methods=['POST'])
@admin_required
def admin_training_feedback_delete(fid):
    db = get_db()
    row = db.execute("SELECT training_id FROM training_feedback WHERE id=?", (fid,)).fetchone()
    db.execute("DELETE FROM training_feedback WHERE id=?", (fid,))
    db.commit()
    flash("Feedback removed.", "info")
    return redirect(url_for('admin_training_form', tid=row['training_id'] if row else 0))


# ---------- Admin: Skills ----------
@app.route('/admin/skills', methods=['GET', 'POST'])
@admin_required
def admin_skills():
    db = get_db()
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add':
            db.execute("""INSERT INTO skills (name,category,icon,experience_years,proficiency,sort_order)
                VALUES (?,?,?,?,?,?)""",
                (request.form.get('name'), request.form.get('category','Technical'),
                 request.form.get('icon','⚡'),
                 float(request.form.get('experience_years') or 0),
                 int(request.form.get('proficiency') or 80),
                 int(request.form.get('sort_order') or 0)))
            flash("Skill added!", "success")
        elif action == 'delete':
            db.execute("DELETE FROM skills WHERE id=?", (request.form.get('id'),))
            flash("Skill deleted.", "info")
        elif action == 'edit':
            db.execute("""UPDATE skills SET name=?,category=?,icon=?,experience_years=?,
                proficiency=?,sort_order=? WHERE id=?""",
                (request.form.get('name'), request.form.get('category'),
                 request.form.get('icon'), float(request.form.get('experience_years') or 0),
                 int(request.form.get('proficiency') or 80),
                 int(request.form.get('sort_order') or 0),
                 request.form.get('id')))
            flash("Skill updated!", "success")
        db.commit()
        return redirect(url_for('admin_skills'))
    skills = db.execute("SELECT * FROM skills ORDER BY sort_order").fetchall()
    return render_template('admin/skills.html', skills=skills, admin=current_admin())


# ---------- Admin: Technologies ----------
@app.route('/admin/technologies', methods=['GET', 'POST'])
@admin_required
def admin_technologies():
    db = get_db()
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add':
            db.execute("""INSERT INTO technologies (name,icon,category,color,sort_order,is_active)
                VALUES (?,?,?,?,?,1)""",
                (request.form.get('name'), request.form.get('icon','💻'),
                 request.form.get('category','General'), request.form.get('color','#4F46E5'),
                 int(request.form.get('sort_order') or 0)))
            flash("Technology added!", "success")
        elif action == 'delete':
            db.execute("DELETE FROM technologies WHERE id=?", (request.form.get('id'),))
            flash("Technology deleted.", "info")
        elif action == 'toggle':
            db.execute("UPDATE technologies SET is_active = 1 - is_active WHERE id=?",
                       (request.form.get('id'),))
        elif action == 'edit':
            db.execute("""UPDATE technologies SET name=?,icon=?,category=?,color=?,sort_order=?
                WHERE id=?""",
                (request.form.get('name'), request.form.get('icon'),
                 request.form.get('category'), request.form.get('color'),
                 int(request.form.get('sort_order') or 0), request.form.get('id')))
            flash("Technology updated!", "success")
        db.commit()
        return redirect(url_for('admin_technologies'))
    techs = db.execute("SELECT * FROM technologies ORDER BY sort_order").fetchall()
    return render_template('admin/technologies.html', techs=techs, admin=current_admin())


# ---------- Admin: Experience ----------
@app.route('/admin/experience', methods=['GET', 'POST'])
@admin_required
def admin_experience():
    db = get_db()
    if request.method == 'POST':
        action = request.form.get('action')
        f = request.form
        if action == 'add':
            logo_url = ''
            logo = request.files.get('logo')
            if logo and logo.filename:
                url = save_upload(logo, 'logos', ALLOWED_IMG)
                if url:
                    logo_url = url
            db.execute("""INSERT INTO experience
                (company,role,description,start_date,end_date,location,logo_url,is_current,sort_order)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (f.get('company'), f.get('role'), f.get('description',''),
                 f.get('start_date',''), f.get('end_date',''),
                 f.get('location',''), logo_url,
                 1 if f.get('is_current') else 0,
                 int(f.get('sort_order') or 0)))
            flash("Experience added!", "success")
        elif action == 'delete':
            db.execute("DELETE FROM experience WHERE id=?", (f.get('id'),))
            flash("Experience deleted.", "info")
        db.commit()
        return redirect(url_for('admin_experience'))
    exp = db.execute("SELECT * FROM experience ORDER BY sort_order, start_date DESC").fetchall()
    return render_template('admin/experience.html', experience=exp, admin=current_admin())


@app.route('/admin/experience/<int:eid>/media/add', methods=['POST'])
@admin_required
def admin_exp_media_add(eid):
    db = get_db()
    media_type = request.form.get('media_type', 'photo')
    caption    = request.form.get('caption', '')
    file = request.files.get('file')
    if media_type == 'photo':
        url = save_upload(file, 'photos', ALLOWED_IMG)
    else:
        url = save_upload(file, 'documents', ALLOWED_DOC)
    if url:
        db.execute("INSERT INTO experience_media (experience_id,media_type,url,caption) VALUES (?,?,?,?)",
                   (eid, media_type, url, caption))
        db.commit()
        flash("Media added!", "success")
    return redirect(url_for('admin_experience'))


# ---------- Admin: Languages ----------
@app.route('/admin/languages', methods=['GET', 'POST'])
@admin_required
def admin_languages():
    db = get_db()
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add':
            db.execute("INSERT INTO languages (name,proficiency,flag_emoji) VALUES (?,?,?)",
                (request.form.get('name'), request.form.get('proficiency','Fluent'),
                 request.form.get('flag_emoji','')))
            flash("Language added!", "success")
        elif action == 'delete':
            db.execute("DELETE FROM languages WHERE id=?", (request.form.get('id'),))
            flash("Language deleted.", "info")
        db.commit()
        return redirect(url_for('admin_languages'))
    langs = db.execute("SELECT * FROM languages").fetchall()
    return render_template('admin/languages.html', langs=langs, admin=current_admin())


# ---------- Admin: Certifications ----------
@app.route('/admin/certifications', methods=['GET', 'POST'])
@admin_required
def admin_certifications():
    db = get_db()
    if request.method == 'POST':
        action = request.form.get('action')
        f = request.form
        if action == 'add':
            db.execute("""INSERT INTO certifications (title,issuer,issue_date,credential_url,badge_color,icon,sort_order)
                VALUES (?,?,?,?,?,?,?)""",
                (f.get('title'), f.get('issuer'), f.get('issue_date',''),
                 f.get('credential_url',''), f.get('badge_color','#1e3a8a'),
                 f.get('icon','🏆'), int(f.get('sort_order') or 0)))
            flash("Certification added!", "success")
        elif action == 'edit':
            db.execute("""UPDATE certifications SET title=?,issuer=?,issue_date=?,
                credential_url=?,badge_url=?,sort_order=? WHERE id=?""",
                (f.get('title'), f.get('issuer'), f.get('issue_date',''),
                 f.get('credential_url',''), f.get('badge_url',''),
                 int(f.get('sort_order') or 0), f.get('id')))
            flash("Certification updated!", "success")
        elif action == 'delete':
            db.execute("DELETE FROM certifications WHERE id=?", (f.get('id'),))
            flash("Certification deleted.", "info")
        db.commit()
        return redirect(url_for('admin_certifications'))
    certs = db.execute("SELECT * FROM certifications ORDER BY sort_order").fetchall()
    return render_template('admin/certifications.html', certs=certs, admin=current_admin())


# ---------- Admin: Trusted By ----------
@app.route('/admin/trusted', methods=['GET', 'POST'])
@admin_required
def admin_trusted():
    db = get_db()
    if request.method == 'POST':
        action = request.form.get('action')
        f = request.form
        if action == 'add':
            db.execute("INSERT INTO trusted_by (name,logo_url,website_url,type,sort_order,is_active) VALUES (?,?,?,?,?,?)",
                (f.get('name'), f.get('logo_url',''), f.get('website_url',''),
                 f.get('type','college'), int(f.get('sort_order') or 0),
                 1 if f.get('is_active') else 0))
            flash("Institution added!", "success")
        elif action == 'edit':
            db.execute("""UPDATE trusted_by SET name=?,logo_url=?,website_url=?,
                sort_order=?,is_active=? WHERE id=?""",
                (f.get('name'), f.get('logo_url',''), f.get('website_url',''),
                 int(f.get('sort_order') or 0),
                 1 if f.get('is_active') else 0, f.get('id')))
            flash("Institution updated!", "success")
        elif action == 'delete':
            db.execute("DELETE FROM trusted_by WHERE id=?", (f.get('id'),))
            flash("Deleted.", "info")
        elif action == 'toggle':
            db.execute("UPDATE trusted_by SET is_active=1-is_active WHERE id=?", (f.get('id'),))
        db.commit()
        return redirect(url_for('admin_trusted'))
    trusted = db.execute("SELECT * FROM trusted_by ORDER BY sort_order").fetchall()
    return render_template('admin/trusted.html', trusted=trusted, admin=current_admin())


# ---------- Admin: Settings ----------
@app.route('/admin/settings', methods=['GET', 'POST'])
@admin_required
def admin_settings():
    db = get_db()
    admin = current_admin()
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'change_password':
            current_pw = request.form.get('current_password', '')
            new_pw     = request.form.get('new_password', '')
            if len(new_pw) < 6:
                flash("New password must be at least 6 characters.", "error")
            elif not check_password_hash(admin['password_hash'], current_pw):
                flash("Current password is incorrect.", "error")
            else:
                db.execute("UPDATE admin_users SET password_hash=? WHERE id=?",
                           (_hash(new_pw), admin['id']))
                db.commit()
                flash("Password updated successfully!", "success")
        elif action == 'change_email':
            new_email = request.form.get('new_email', '').strip().lower()
            if new_email:
                db.execute("UPDATE admin_users SET email=? WHERE id=?", (new_email, admin['id']))
                db.commit()
                flash("Email updated!", "success")
        return redirect(url_for('admin_settings'))
    return render_template('admin/settings.html', admin=admin)


@app.errorhandler(404)
def not_found(_):
    return render_template('error.html', code=404, msg="Page not found"), 404


@app.errorhandler(413)
def too_large(_):
    flash("File too large. Maximum size is 100 MB.", "error")
    return redirect(request.referrer or url_for('index'))


if __name__ == '__main__':
    init_db()
    print("\n" + "="*60)
    print("  Dinesh Chilka Portfolio")
    print("  Public:  http://localhost:5001")
    print("  Admin:   http://localhost:5001/admin/login")
    print("  Login:   admin@portfolio.com / admin123")
    print("="*60 + "\n")
    app.run(debug=True, host='0.0.0.0', port=5001)
