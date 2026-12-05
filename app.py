import os
import time
import sqlite3
from flask import Flask, request, jsonify, send_file, Response, render_template_string
from werkzeug.utils import secure_filename

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "realestate.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


def db_exec(query, params=(), fetch=False):
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(query, params)
        conn.commit()
        return [dict(row) for row in cur.fetchall()] if fetch else cur.lastrowid


def init_db():
    db_exec("""CREATE TABLE IF NOT EXISTS properties (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        prop_type TEXT, offer_type TEXT, location TEXT,
        area TEXT, price TEXT, phone TEXT)""")

    profile_table = db_exec(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='user_profile'",
        fetch=True,
    )
    if profile_table:
        cols_info = db_exec("PRAGMA table_info(user_profile)", fetch=True)
        profile_columns = {row["name"] for row in cols_info}
        compact_schema = "".join((profile_table[0]["sql"] or "").upper().split())
        if (
            "identity_number" not in profile_columns
            or "gender" not in profile_columns
            or "CHECK(ID=1)" in compact_schema
        ):
            identity_col = "identity_number" if "identity_number" in profile_columns else "''"
            gender_col = "gender" if "gender" in profile_columns else "''"
            photo_col = "photo_path" if "photo_path" in profile_columns else "NULL"
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("""CREATE TABLE user_profile_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_name TEXT NOT NULL,
                    governorate TEXT NOT NULL,
                    personal_number TEXT NOT NULL,
                    identity_number TEXT NOT NULL DEFAULT '',
                    gender TEXT NOT NULL DEFAULT '',
                    photo_path TEXT)""")
                conn.execute(
                    "INSERT INTO user_profile_new "
                    "(id, full_name, governorate, personal_number, identity_number, gender, photo_path) "
                    "SELECT id, full_name, governorate, personal_number, "
                    f"{identity_col}, {gender_col}, {photo_col} FROM user_profile"
                )
                conn.execute("DROP TABLE user_profile")
                conn.execute("ALTER TABLE user_profile_new RENAME TO user_profile")

    db_exec("""CREATE TABLE IF NOT EXISTS user_profile (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        governorate TEXT NOT NULL,
        personal_number TEXT NOT NULL,
        identity_number TEXT NOT NULL DEFAULT '',
        gender TEXT NOT NULL DEFAULT '',
        photo_path TEXT)""")


init_db()


def find_image_path(prefixes):
    search_dirs = [BASE_DIR, os.getcwd()]
    valid_exts = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
    for folder in search_dirs:
        if not os.path.isdir(folder):
            continue
        files = os.listdir(folder)
        for prefix in prefixes:
            p_low = prefix.lower()
            for fname in sorted(files, key=len):
                f_low = fname.lower()
                if f_low.endswith(valid_exts) and (
                    os.path.splitext(f_low)[0] == p_low or f_low.startswith(p_low)
                ):
                    return os.path.join(folder, fname)
    return None


@app.route("/manifest.json")
def manifest():
    return jsonify({
        "name": "نظام سَلـس - إدارة العقارات",
        "short_name": "سَلـس",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#f7f2e7",
        "theme_color": "#286d86",
        "icons": [
            {
                "src": "/media/sals_logo",
                "sizes": "512x512",
                "type": "image/png"
            }
        ]
    })


@app.route("/media/<name>")
def serve_media(name):
    aliases = {
        "bg": ["bg", "cover", "house_bg"],
        "bg_screen2": ["bg_screen2", "bg"],
        "sals_logo": ["sals_logo"],
        "logo": ["logo"],
        "apartement": ["apartement", "apartment"],
        "shop": ["shop"],
        "house1": ["house1", "home1"],
        "house2": ["house2", "home2"],
        "house3": ["house3", "home3"],
    }
    prefixes = aliases.get(name, [name])
    path = find_image_path(prefixes)
    if path and os.path.isfile(path):
        return send_file(path)

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="400" height="240">
        <rect width="100%" height="100%" fill="#eef8fb"/>
        <text x="50%" y="50%" dominant-baseline="middle" text-anchor="middle"
              fill="#286d86" font-family="sans-serif" font-size="18">{name}</text>
    </svg>"""
    return Response(svg, mimetype="image/svg+xml")


@app.route("/uploads/<filename>")
def serve_upload(filename):
    safe_name = os.path.basename(filename)
    path = os.path.join(UPLOAD_DIR, safe_name)
    if os.path.isfile(path):
        return send_file(path)
    return ("", 404)


# ================= API: العقارات =================
@app.route("/api/properties", methods=["GET"])
def get_properties():
    keyword = request.args.get("q", "").strip()
    q = f"%{keyword}%"
    rows = db_exec(
        "SELECT id, prop_type, offer_type, location, area, price, phone FROM properties "
        "WHERE location LIKE ? OR prop_type LIKE ? OR offer_type LIKE ? ORDER BY id DESC",
        (q, q, q),
        fetch=True,
    )
    return jsonify(rows)


@app.route("/api/properties", methods=["POST"])
def add_property():
    data = request.json or {}
    vals = [
        str(data.get("prop_type", "")).strip(),
        str(data.get("offer_type", "")).strip(),
        str(data.get("location", "")).strip(),
        str(data.get("area", "")).strip(),
        str(data.get("price", "")).strip(),
        str(data.get("phone", "")).strip(),
    ]
    if not all(vals):
        return jsonify({"ok": False, "error": "يرجى ملء جميع الحقول"}), 400
    db_exec(
        "INSERT INTO properties (prop_type, offer_type, location, area, price, phone) VALUES (?,?,?,?,?,?)",
        vals,
    )
    return jsonify({"ok": True})


@app.route("/api/properties/<int:prop_id>", methods=["PUT"])
def update_property(prop_id):
    data = request.json or {}
    vals = [
        str(data.get("prop_type", "")).strip(),
        str(data.get("offer_type", "")).strip(),
        str(data.get("location", "")).strip(),
        str(data.get("area", "")).strip(),
        str(data.get("price", "")).strip(),
        str(data.get("phone", "")).strip(),
    ]
    if not all(vals):
        return jsonify({"ok": False, "error": "يرجى ملء جميع الحقول"}), 400
    db_exec(
        "UPDATE properties SET prop_type=?, offer_type=?, location=?, area=?, price=?, phone=? WHERE id=?",
        vals + [prop_id],
    )
    return jsonify({"ok": True})


@app.route("/api/properties/<int:prop_id>", methods=["DELETE"])
def delete_property(prop_id):
    db_exec("DELETE FROM properties WHERE id=?", (prop_id,))
    return jsonify({"ok": True})


# ================= API: الملف الشخصي =================
def format_profile(row):
    photo_val = row.get("photo_path") or ""
    photo_url = ""
    if photo_val:
        if photo_val.startswith("/uploads/"):
            photo_url = photo_val
        elif os.path.isfile(os.path.join(UPLOAD_DIR, os.path.basename(photo_val))):
            photo_url = f"/uploads/{os.path.basename(photo_val)}"
        elif os.path.isfile(photo_val):
            photo_url = f"/api/profile_photo/{row['id']}"
    row["photo_url"] = photo_url
    return row


@app.route("/api/profile_photo/<int:profile_id>")
def legacy_profile_photo(profile_id):
    rows = db_exec("SELECT photo_path FROM user_profile WHERE id=?", (profile_id,), fetch=True)
    if rows and rows[0]["photo_path"] and os.path.isfile(rows[0]["photo_path"]):
        return send_file(rows[0]["photo_path"])
    return ("", 404)


@app.route("/api/profiles", methods=["GET"])
def list_profiles():
    rows = db_exec(
        "SELECT id, full_name, governorate, personal_number, identity_number, gender, photo_path "
        "FROM user_profile ORDER BY id DESC",
        fetch=True,
    )
    return jsonify([format_profile(r) for r in rows])


@app.route("/api/profiles", methods=["POST"])
def save_profile():
    profile_id = request.form.get("id", "").strip()
    full_name = request.form.get("full_name", "").strip()
    governorate = request.form.get("governorate", "").strip()
    gender = request.form.get("gender", "").strip()
    personal_number = request.form.get("personal_number", "").strip()
    identity_number = request.form.get("identity_number", "").strip()
    existing_photo = request.form.get("existing_photo", "").strip()

    if len(full_name.split()) != 3:
        return jsonify({"ok": False, "error": "يجب إدخال الاسم الثلاثي مكوّنًا من ثلاثة أسماء."}), 400
    if not governorate or not gender or not personal_number or not identity_number:
        return jsonify({"ok": False, "error": "يرجى ملء جميع الحقول واختيار المحافظة والجنس."}), 400
    if len(identity_number) != 12 or not identity_number.isdecimal():
        return jsonify({"ok": False, "error": "يجب أن يتكون رقم الهوية الشخصية من 12 رقمًا."}), 400

    photo_path = existing_photo
    if "photo" in request.files:
        f = request.files["photo"]
        if f and f.filename:
            clean = secure_filename(f.filename) or "avatar.png"
            saved_name = f"profile_{int(time.time() * 1000)}_{clean}"
            f.save(os.path.join(UPLOAD_DIR, saved_name))
            photo_path = f"/uploads/{saved_name}"

    if not profile_id:
        count = db_exec("SELECT COUNT(*) AS c FROM user_profile", fetch=True)[0]["c"]
        if count >= 3:
            return jsonify({"ok": False, "error": "يمكن إنشاء ثلاثة حسابات كحد أقصى."}), 400
        new_id = db_exec(
            "INSERT INTO user_profile (full_name, governorate, personal_number, identity_number, gender, photo_path) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (full_name, governorate, personal_number, identity_number, gender, photo_path),
        )
        return jsonify({"ok": True, "id": new_id, "created": True})
    else:
        db_exec(
            "UPDATE user_profile SET full_name=?, governorate=?, personal_number=?, identity_number=?, gender=?, photo_path=? WHERE id=?",
            (full_name, governorate, personal_number, identity_number, gender, photo_path, int(profile_id)),
        )
        return jsonify({"ok": True, "id": int(profile_id), "created": False})


@app.route("/api/profiles/<int:profile_id>", methods=["DELETE"])
def delete_profile(profile_id):
    db_exec("DELETE FROM user_profile WHERE id=?", (profile_id,))
    return jsonify({"ok": True})


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>نظام سَلـس - إدارة وبيع وشراء العقارات</title>
<link rel="manifest" href="/manifest.json">
<link rel="apple-touch-icon" href="/media/sals_logo">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="apple-mobile-web-app-title" content="سَلـس">
<meta name="theme-color" content="#286d86">
<style>
  :root {
    --bg: #f7f2e7;
    --surface: #fffdf7;
    --sky-light: #eef8fb;
    --sky: #d9eff6;
    --sky-medium: #c5e5ef;
    --primary: #286d86;
    --primary-dark: #123b5d;
    --text: #344950;
    --muted: #53666c;
  }
  * { box-sizing: border-box; font-family: "Segoe UI", Tahoma, -apple-system, BlinkMacSystemFont, sans-serif; }
  html, body {
    margin: 0; padding: 0; height: 100%; background: var(--bg); color: var(--text);
    -webkit-tap-highlight-color: transparent;
  }
  body { display: flex; flex-direction: column; min-height: 100dvh; }
  .screen { display: none; flex: 1; flex-direction: column; overflow-y: auto; position: relative; }
  .screen.active { display: flex; }

  /* خلفية باهتة مطابقة للتطبيق */
  .faded-bg {
    position: relative; flex: 1; display: flex; flex-direction: column;
    background-size: cover; background-position: center;
  }
  .faded-bg::before {
    content: ""; position: absolute; inset: 0;
    background: rgba(247, 242, 231, 0.74); z-index: 0;
  }
  .faded-bg > * { position: relative; z-index: 1; }

  /* شريط التنقل السفلي */
  .nav-bar {
    background: var(--sky); padding: 10px 18px; display: flex;
    justify-content: space-between; align-items: center; gap: 10px;
    border-top: 1px solid var(--sky-medium);
    padding-bottom: calc(10px + env(safe-area-inset-bottom));
  }
  .btn {
    border: none; border-radius: 8px; padding: 9px 18px; font-size: 15px;
    font-weight: bold; cursor: pointer; transition: 0.15s;
  }
  .btn:active { transform: scale(0.98); }
  .btn-prev { background: var(--primary); color: #fff; }
  .btn-next { background: var(--primary-dark); color: #fff; }
  .btn-sky { background: var(--sky); color: var(--primary); }
  .btn-sky:hover { background: var(--sky-medium); }
  .btn-add { background: #dcefe1; color: #28583a; }
  .btn-upd { background: var(--sky-medium); color: var(--primary); }
  .btn-del { background: #f3ded8; color: #783b30; }
  .btn-clr { background: #eee7d8; color: #594f3c; font-weight: normal; }

  /* 1. الواجهة الرئيسية */
  .welcome-wrap {
    flex: 1; display: flex; align-items: center; justify-content: center; padding: 20px;
  }
  .welcome-border {
    background: var(--sky); padding: 9px; border-radius: 14px;
    box-shadow: 0 8px 25px rgba(40, 109, 134, 0.15); max-width: 650px; width: 100%;
  }
  .welcome-box {
    background: var(--surface); padding: 28px 24px; border-radius: 10px; text-align: center;
  }
  .logos-row { display: flex; justify-content: center; align-items: center; gap: 22px; flex-wrap: wrap; margin-bottom: 14px; }
  .logo-frame { background: var(--sky); padding: 4px; border-radius: 10px; display: inline-flex; }
  .logos-row img { width: 135px; height: 135px; object-fit: cover; border-radius: 8px; background: var(--surface); }
  .credits-row {
    display: flex; justify-content: space-between; align-items: flex-start;
    gap: 16px; margin-top: 18px; padding-top: 12px; border-top: 1px solid var(--sky);
    font-size: 15px; color: #111; line-height: 1.7;
  }

  /* 2. الواجهة التعريفية */
  .intro-layout { display: flex; flex: 1; }
  .sidebar {
    width: 285px; background: var(--sky); padding: 20px 16px;
    display: flex; flex-direction: column; gap: 12px; flex-shrink: 0;
  }
  .sidebar h2 { margin: 0 0 6px; color: var(--primary); text-align: center; font-size: 21px; }
  .menu-card { background: var(--surface); padding: 10px; border-radius: 10px; }
  .menu-card button {
    width: 100%; background: var(--sky); color: var(--primary); border: none;
    padding: 9px; border-radius: 7px; font-size: 16px; font-weight: bold; cursor: pointer;
  }
  .menu-card button:hover { background: var(--sky-medium); }
  .menu-card p { margin: 8px 0 0; font-size: 13px; color: var(--text); line-height: 1.5; }
  .intro-main { flex: 1; padding: 24px; }
  .banner-strip {
    background: var(--sky); color: var(--primary); text-align: center;
    font-size: 18px; font-weight: bold; padding: 12px; border-radius: 10px; margin: 14px 0 18px;
  }
  .samples-grid {
    display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-top: 14px;
  }
  .sample-card {
    background: var(--surface); border: 1px solid #cbd5e1; border-radius: 10px;
    padding: 10px; text-align: center;
  }
  .sample-card .img-box { background: #BAE6FD; padding: 3px; border-radius: 8px; }
  .sample-card img { width: 100%; height: 145px; object-fit: contain; background: var(--surface); border-radius: 6px; display: block; }
  .sample-card h3 { margin: 10px 0 4px; color: var(--primary); font-size: 19px; }
  .sample-card p { margin: 0; font-size: 14px; color: var(--text); }

  /* 2B. الملف الشخصي */
  .page-header {
    background: var(--primary); color: #fff; text-align: center;
    padding: 12px; font-size: 21px; font-weight: bold;
    padding-top: calc(12px + env(safe-area-inset-top));
  }
  .page-header.sky { background: var(--sky); color: var(--primary); }
  .profile-card {
    background: var(--surface); border: 1px solid #94a3b8; border-radius: 14px;
    padding: 24px 28px; max-width: 540px; width: 94%; margin: auto; position: relative;
    box-shadow: 0 6px 20px rgba(0,0,0,0.08);
  }
  .card-top-btns { display: flex; justify-content: space-between; margin-bottom: 6px; }
  .avatar-wrap {
    width: 140px; height: 140px; margin: 0 auto 8px; border-radius: 50%;
    background: var(--sky); border: 3px solid var(--sky-medium);
    display: flex; align-items: center; justify-content: center;
    overflow: hidden; cursor: pointer; position: relative;
  }
  .avatar-wrap img { width: 100%; height: 100%; object-fit: cover; }
  .avatar-placeholder { text-align: center; color: var(--primary); font-weight: bold; font-size: 28px; }
  .form-row { display: flex; flex-direction: column; gap: 5px; margin-bottom: 12px; }
  .form-row label { font-weight: bold; font-size: 14px; color: var(--text); }
  .form-row input, .form-row select {
    padding: 10px 12px; border: 1px solid var(--sky-medium); border-radius: 8px;
    font-size: 15px; background: var(--surface); color: var(--text); width: 100%;
  }
  .form-row select { background: var(--sky); color: var(--primary); font-weight: bold; }
  .id-slots-wrap { position: relative; }
  .id-slots {
    display: grid; grid-template-columns: repeat(12, 1fr); gap: 4px; direction: ltr;
    background: var(--surface); padding: 6px; border: 1px solid var(--sky-medium);
    border-radius: 8px; cursor: text;
  }
  .id-slot {
    background: var(--bg); border: 1px solid var(--sky-medium); border-radius: 5px;
    height: 36px; display: flex; align-items: center; justify-content: center;
    font-weight: bold; font-size: 15px; color: var(--text);
  }
  .id-real-input {
    position: absolute; inset: 0; opacity: 0; width: 100%; height: 100%; cursor: text;
  }

  /* 3. إدارة العقارات */
  .manage-wrap { padding: 14px 18px; max-width: 1150px; width: 100%; margin: 0 auto; flex: 1; }
  .sub-strip {
    background: var(--sky); border: 1px solid #94a3b8; border-radius: 8px;
    text-align: center; padding: 9px; font-weight: bold; font-size: 16px; margin-bottom: 12px;
  }
  .prop-form-grid {
    display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 12px;
  }
  .unit-group { display: flex; align-items: center; gap: 6px; }
  .unit-badge {
    background: var(--sky); color: var(--primary); padding: 10px 10px;
    border-radius: 8px; font-weight: bold; font-size: 14px;
  }
  .action-btns { display: flex; justify-content: center; gap: 10px; flex-wrap: wrap; margin-bottom: 14px; }
  .table-box {
    background: var(--surface); border-radius: 10px; overflow-x: auto;
    border: 1px solid var(--sky-medium);
  }
  table { width: 100%; border-collapse: collapse; min-width: 620px; }
  th { background: var(--sky); color: var(--text); padding: 10px; font-size: 14px; }
  td { padding: 10px; text-align: center; border-top: 1px solid #eee; font-size: 14px; cursor: pointer; }
  tr.selected { background: var(--primary) !important; color: #fff !important; }

  /* 4. البحث ومعرض البيوت */
  .houses-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-bottom: 14px; }
  .house-card {
    background: var(--surface); border: 1px solid #cbd5e1; border-radius: 10px;
    padding: 8px; text-align: center;
  }
  .house-card img { width: 100%; height: 135px; object-fit: cover; border-radius: 7px; }
  .house-card h4 { margin: 6px 0 2px; color: var(--primary); font-size: 17px; }
  .search-row {
    display: flex; align-items: center; justify-content: center; gap: 10px;
    margin-bottom: 12px; flex-wrap: wrap;
  }
  .search-row input {
    padding: 9px 14px; border-radius: 8px; border: 1px solid var(--sky-medium);
    width: 300px; max-width: 100%; font-size: 15px; background: var(--surface);
  }
  .chosen-banner {
    background: var(--sky-light); color: var(--muted); border: 1px solid #94a3b8;
    border-radius: 8px; padding: 11px; text-align: center; margin-top: 12px; font-size: 14px;
  }
  .chosen-banner.active { background: #dcefe1; color: #28583a; font-weight: bold; }

  /* 5. الواجهة الختامية */
  .thanks-card {
    background: var(--surface); border: 2px solid var(--sky-medium); border-radius: 14px;
    padding: 40px 32px; max-width: 480px; width: 92%; margin: auto; text-align: center;
  }
  .thanks-card img { width: 95px; height: 95px; object-fit: contain; margin-bottom: 12px; }
  .divider { height: 3px; width: 220px; background: var(--sky-medium); margin: 12px auto; border-radius: 2px; }

  /* استجابة للشاشات الصغيرة (آيفون) والآيباد */
  @media (max-width: 820px) {
    .intro-layout { flex-direction: column; }
    .sidebar { width: 100%; }
    .samples-grid, .prop-form-grid, .houses-grid { grid-template-columns: 1fr; }
    .credits-row { flex-direction: column; text-align: center; align-items: center; }
  }
</style>
</head>
<body>

<!-- ================= 1. الواجهة الرئيسية ================= -->
<section id="screen-welcome" class="screen active">
  <div class="faded-bg" style="background-image: url('/media/bg');">
    <div class="welcome-wrap">
      <div class="welcome-border">
        <div class="welcome-box">
          <div class="logos-row">
            <div class="logo-frame"><img src="/media/sals_logo" alt="شعار سلس"></div>
            <img src="/media/logo" alt="شعار الكلية">
          </div>
          <h1 style="margin:0; font-size:32px; color:var(--primary);">سَلـس</h1>
          <h2 style="margin:6px 0 0; font-size:20px; color:var(--text);">لبيع وشراء العقار</h2>
          <div class="credits-row">
            <div style="text-align:right;">
              <strong>جامعة واسط</strong><br>
              كلية علوم الحاسوب وتكنولوجيا المعلومات<br>
              برمجة الأجهزة الطبية
            </div>
            <div style="text-align:left;">
              <strong>إعداد الطالبة</strong><br>
              لميس عماد يوسف
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
  <div class="nav-bar">
    <span></span>
    <button class="btn btn-next" onclick="showScreen('intro')">الصفحة التالية ⬅</button>
  </div>
</section>

<!-- ================= 2. الواجهة التعريفية ================= -->
<section id="screen-intro" class="screen">
  <div class="intro-layout">
    <aside class="sidebar">
      <h2>قائمة التطبيق</h2>
      <div class="menu-card">
        <button onclick="openProfileScreen()">الملف الشخصي</button>
        <p>إضافة الاسم والمحافظة والأرقام الشخصية والصورة.</p>
      </div>
      <div class="menu-card">
        <button onclick="showScreen('manage')">إدارة العقارات</button>
        <p>إضافة العقارات وتعديلها أو حذفها، مع تسجيل نوع العرض والسعر.</p>
      </div>
      <div class="menu-card">
        <button onclick="showScreen('search')">البحث ومعرض البيوت</button>
        <p>استعراض صور البيوت والبحث حسب الموقع أو نوع العقار.</p>
      </div>
      <div class="menu-card">
        <button onclick="showScreen('thankyou')">الواجهة الختامية</button>
        <p>ختام بسيط لتجربتك مع سَلـس.</p>
      </div>
    </aside>

    <main class="faded-bg intro-main" style="background-image: url('/media/bg_screen2');">
      <h1 style="text-align:center; color:var(--primary); font-size:25px; margin-top:0;">
        نظام سَلـس لإدارة العقار (بيع وشراء وإيجار)
      </h1>
      <div class="banner-strip">خلي رحلتكم باختيار عقاركم تكون سلسة مع نظام سَلـس</div>
      <h2 style="margin:0 0 6px; font-size:22px;">عقارك المناسب أصبح أقرب إليك</h2>
      <p style="margin:0; color:var(--muted); font-size:16px; line-height:1.6;">
        اختر بسهولة، قارن الخيارات، واتخذ قرارك بثقة.<br>
        تصفّح العقارات المتاحة للبيع أو الشراء أو الإيجار.
      </p>

      <div class="samples-grid">
        <div class="sample-card">
          <div class="img-box"><img src="/media/apartement" alt="شقة"></div>
          <h3>شقة</h3>
          <p>مساحات مريحة تناسب احتياجاتك</p>
        </div>
        <div class="sample-card">
          <div class="img-box"><img src="/media/shop" alt="محل تجاري"></div>
          <h3>محل تجاري</h3>
          <p>موقع مناسب لمشروعك التجاري</p>
        </div>
        <div class="sample-card">
          <div class="img-box"><img src="/media/house3" alt="بيت"></div>
          <h3>بيت</h3>
          <p>بيت مناسب لك ولعائلتك</p>
        </div>
      </div>
    </main>
  </div>
  <div class="nav-bar">
    <button class="btn btn-prev" onclick="showScreen('welcome')">➡ السابق (الواجهة الرئيسية)</button>
    <button class="btn btn-next" onclick="showScreen('manage')">التالي (إدارة العقارات) ⬅</button>
  </div>
</section>

<!-- ================= 2B. الملف الشخصي ================= -->
<section id="screen-profile" class="screen">
  <div class="page-header sky">الملف الشخصي</div>

  <div id="account-picker-bar" style="display:none; background:var(--bg); padding:10px 18px; text-align:center;">
    <label style="font-weight:bold; margin-left:8px;">اختيار الحساب المستخدم:</label>
    <select id="account-picker-select" onchange="switchAccount(this.value)"
            style="padding:7px 12px; border-radius:8px; background:var(--sky); color:var(--primary); font-weight:bold; border:1px solid var(--sky-medium);">
    </select>
  </div>

  <div class="faded-bg" style="background-image: url('/media/bg'); padding: 18px 0;">
    <div id="profile-form-card" class="profile-card">
      <div class="card-top-btns">
        <button class="btn btn-sky" style="padding:4px 10px; font-size:13px;" onclick="profileGoBack()">← رجوع</button>
        <button class="btn btn-sky" style="padding:4px 10px; font-size:14px;" onclick="showScreen('intro')">×</button>
      </div>

      <div class="avatar-wrap" onclick="triggerPhotoPick()">
        <img id="avatar-img" style="display:none;" alt="الصورة الشخصية">
        <div id="avatar-placeholder" class="avatar-placeholder">👤<br>+</div>
      </div>
      <input type="file" id="profile-photo-input" accept="image/*" style="display:none;" onchange="previewPhoto(event)">
      <div id="photo-hint" style="text-align:center; font-size:13px; color:var(--muted); margin-bottom:10px;">
        إضافة صورة شخصية (اختياري)
      </div>

      <div id="profile-view-actions" style="display:none; text-align:center; margin-bottom:14px;">
        <button class="btn btn-sky" onclick="enableProfileEdit()">تعديل المعلومات</button>
        <button class="btn btn-del" onclick="deleteCurrentProfile()">حذف الحساب</button>
        <div id="add-extra-account-wrap" style="margin-top:8px;">
          <button class="btn btn-sky" onclick="startCreateProfile()">إنشاء حساب إضافي</button>
        </div>
      </div>

      <div class="form-row">
        <label>الاسم الثلاثي</label>
        <input type="text" id="prof-name" placeholder="أدخل الاسم الثلاثي">
      </div>
      <div class="form-row">
        <label>المحافظة</label>
        <select id="prof-gov">
          <option value="">اختر المحافظة</option>
          <option>بغداد</option><option>البصرة</option><option>نينوى</option><option>أربيل</option>
          <option>السليمانية</option><option>دهوك</option><option>كركوك</option><option>صلاح الدين</option>
          <option>ديالى</option><option>الأنبار</option><option>بابل</option><option>كربلاء</option>
          <option>النجف الأشرف</option><option>القادسية</option><option>المثنى</option><option>ذي قار</option>
          <option>ميسان</option><option>واسط</option><option>حلبجة</option>
        </select>
      </div>
      <div class="form-row">
        <label>الجنس</label>
        <select id="prof-gender">
          <option value="">اختر الجنس</option>
          <option>ذكر</option>
          <option>أنثى</option>
        </select>
      </div>
      <div class="form-row">
        <label>الرقم الشخصي</label>
        <input type="text" id="prof-phone" placeholder="أدخل الرقم الشخصي">
      </div>
      <div class="form-row">
        <label>رقم الهوية الشخصية (12 رقمًا)</label>
        <div class="id-slots-wrap">
          <div class="id-slots" id="id-slots-visual"></div>
          <input type="text" id="prof-identity" class="id-real-input" maxlength="12" inputmode="numeric" oninput="syncIdentitySlots()">
        </div>
      </div>

      <div id="profile-save-wrap" style="text-align:center; margin-top:14px;">
        <button class="btn btn-sky" id="profile-save-btn" style="padding:10px 28px; font-size:16px;" onclick="submitProfile()">
          إنشاء الحساب
        </button>
      </div>
    </div>

    <div id="profile-success-card" class="profile-card" style="display:none; text-align:center; padding:36px 24px;">
      <h2 style="color:var(--primary); margin-top:0;">تم إنشاء الحساب بنجاح</h2>
      <div style="display:flex; flex-direction:column; gap:10px; max-width:280px; margin:20px auto 0;">
        <button class="btn btn-sky" onclick="showScreen('intro')">العودة إلى الصفحة الرئيسية</button>
        <button class="btn btn-sky" id="success-add-more-btn" onclick="startCreateProfile()">إنشاء حساب إضافي</button>
        <button class="btn btn-sky" id="success-switch-btn" onclick="openProfileScreen()">التبديل بين الحسابات</button>
      </div>
    </div>
  </div>

  <div class="nav-bar">
    <button class="btn btn-prev" onclick="showScreen('intro')">➡ السابق (الواجهة التعريفية)</button>
    <span></span>
  </div>
</section>

<!-- ================= 3. إدارة العقارات ================= -->
<section id="screen-manage" class="screen">
  <div class="page-header">نظام سَلـس - إدارة وبيع وشراء العقارات</div>
  <div class="manage-wrap">
    <div class="sub-strip">خلي رحلتكم باختيار عقاركم تكون سلسة</div>

    <div class="prop-form-grid">
      <div class="form-row">
        <label>نوع العقار</label>
        <select id="p-type">
          <option value="">اختر نوع العقار</option>
          <option>بيت</option><option>شقة</option><option>أرض</option><option>محل تجاري</option>
        </select>
      </div>
      <div class="form-row">
        <label>نوع العرض</label>
        <select id="p-offer">
          <option value="">اختر نوع العرض</option>
          <option>بيع</option><option>شراء</option><option>إيجار</option>
        </select>
      </div>
      <div class="form-row">
        <label>الموقع</label>
        <input type="text" id="p-loc" placeholder="مثال: الكوت - حي الزهراء">
      </div>
      <div class="form-row">
        <label>المساحة</label>
        <div class="unit-group">
          <input type="text" id="p-area" placeholder="المساحة">
          <span class="unit-badge">m</span>
        </div>
      </div>
      <div class="form-row">
        <label>السعر</label>
        <div class="unit-group">
          <input type="text" id="p-price" placeholder="السعر">
          <span class="unit-badge">IQD</span>
        </div>
      </div>
      <div class="form-row">
        <label>رقم الهاتف</label>
        <input type="text" id="p-phone" placeholder="0770...">
      </div>
    </div>

    <div class="action-btns">
      <button class="btn btn-add" onclick="addProperty()">إضافة</button>
      <button class="btn btn-upd" onclick="updateProperty()">تعديل</button>
      <button class="btn btn-del" onclick="deleteProperty()">حذف</button>
      <button class="btn btn-clr" onclick="clearPropInputs()">تفريغ</button>
    </div>

    <div class="table-box">
      <table>
        <thead>
          <tr>
            <th>ت</th><th>نوع العقار</th><th>نوع العرض</th><th>الموقع</th>
            <th>المساحة (m)</th><th>السعر (IQD)</th><th>الهاتف</th>
          </tr>
        </thead>
        <tbody id="manage-tbody"></tbody>
      </table>
    </div>
  </div>
  <div class="nav-bar">
    <button class="btn btn-prev" onclick="showScreen('intro')">➡ السابق (التعريف بالتطبيق)</button>
    <button class="btn btn-next" onclick="showScreen('search')">التالي (البحث ومعرض البيوت) ⬅</button>
  </div>
</section>

<!-- ================= 4. البحث ومعرض البيوت ================= -->
<section id="screen-search" class="screen">
  <div class="page-header">معرض البيوت والبحث عن العقارات</div>
  <div class="manage-wrap">
    <div class="houses-grid">
      <div class="house-card"><img src="/media/house1" alt="بيت 1"><h4>نموذج بيت 1</h4></div>
      <div class="house-card"><img src="/media/house2" alt="بيت 2"><h4>نموذج بيت 2</h4></div>
      <div class="house-card"><img src="/media/house3" alt="بيت 3"><h4>نموذج بيت 3</h4></div>
    </div>

    <div class="search-row">
      <label style="font-weight:bold;">بحث (الموقع / النوع / العرض):</label>
      <input type="text" id="search-input" placeholder="اكتب للبحث الفوري..." oninput="loadSearchProperties()">
    </div>

    <div class="table-box">
      <table>
        <thead>
          <tr>
            <th>ت</th><th>نوع العقار</th><th>نوع العرض</th><th>الموقع</th>
            <th>المساحة (m)</th><th>السعر (IQD)</th><th>الهاتف</th>
          </tr>
        </thead>
        <tbody id="search-tbody"></tbody>
      </table>
    </div>

    <div id="chosen-banner" class="chosen-banner">
      اختر عقاراً من الجدول أعلاه لعرض تفاصيل اختيارك
    </div>
  </div>
  <div class="nav-bar">
    <button class="btn btn-prev" onclick="showScreen('manage')">➡ السابق (إدارة العقارات)</button>
    <button class="btn btn-next" onclick="showScreen('thankyou')">التالي (الواجهة الختامية) ⬅</button>
  </div>
</section>

<!-- ================= 5. الواجهة الختامية ================= -->
<section id="screen-thankyou" class="screen">
  <div class="faded-bg" style="background-image: url('/media/bg'); padding: 20px;">
    <div class="thanks-card">
      <img src="/media/logo" alt="شعار الكلية">
      <h2 style="color:var(--primary); margin:6px 0 10px;">شكراً لاختياركم سَلـس</h2>
      <div class="divider"></div>
      <p style="color:var(--muted); font-size:15px; margin:12px 0 0;">
        نتمنى لكم تجربة موفقة ومريحة في إيجاد عقاركم المناسب
      </p>
    </div>
  </div>
  <div class="nav-bar">
    <button class="btn btn-prev" onclick="showScreen('search')">➡ السابق (البحث ومعرض البيوت)</button>
    <button class="btn btn-next" onclick="showScreen('welcome')">العودة للواجهة الرئيسية ⬅</button>
  </div>
</section>

<script>
  let selectedPropId = null;
  let allProfiles = [];
  let currentProfile = null;
  let profileMode = "create"; // create | view | edit
  let backProfileId = null;

  function showScreen(name) {
    document.querySelectorAll(".screen").forEach(s => s.classList.remove("active"));
    document.getElementById("screen-" + name).classList.add("active");
    if (name === "manage") loadManageProperties();
    if (name === "search") loadSearchProperties();
  }

  /* ---------- إدارة العقارات ---------- */
  async function loadManageProperties() {
    const res = await fetch("/api/properties");
    const rows = await res.json();
    const tbody = document.getElementById("manage-tbody");
    tbody.innerHTML = "";
    rows.forEach(r => {
      const tr = document.createElement("tr");
      if (r.id === selectedPropId) tr.classList.add("selected");
      tr.innerHTML = `<td>${r.id}</td><td>${r.prop_type}</td><td>${r.offer_type}</td>
        <td>${r.location}</td><td>${r.area} m</td><td>${r.price} IQD</td><td>${r.phone}</td>`;
      tr.onclick = () => {
        selectedPropId = r.id;
        document.getElementById("p-type").value = r.prop_type;
        document.getElementById("p-offer").value = r.offer_type;
        document.getElementById("p-loc").value = r.location;
        document.getElementById("p-area").value = r.area;
        document.getElementById("p-price").value = r.price;
        document.getElementById("p-phone").value = r.phone;
        document.querySelectorAll("#manage-tbody tr").forEach(row => row.classList.remove("selected"));
        tr.classList.add("selected");
      };
      tbody.appendChild(tr);
    });
  }

  function getPropPayload() {
    return {
      prop_type: document.getElementById("p-type").value,
      offer_type: document.getElementById("p-offer").value,
      location: document.getElementById("p-loc").value,
      area: document.getElementById("p-area").value,
      price: document.getElementById("p-price").value,
      phone: document.getElementById("p-phone").value,
    };
  }

  function clearPropInputs() {
    selectedPropId = null;
    ["p-type", "p-offer", "p-loc", "p-area", "p-price", "p-phone"].forEach(id => {
      document.getElementById(id).value = "";
    });
    document.querySelectorAll("#manage-tbody tr").forEach(row => row.classList.remove("selected"));
  }

  async function addProperty() {
    const res = await fetch("/api/properties", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(getPropPayload())
    });
    const data = await res.json();
    if (!data.ok) return alert(data.error);
    clearPropInputs();
    loadManageProperties();
  }

  async function updateProperty() {
    if (!selectedPropId) return alert("اختر عقاراً من الجدول للتعديل");
    const res = await fetch("/api/properties/" + selectedPropId, {
      method: "PUT", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(getPropPayload())
    });
    const data = await res.json();
    if (!data.ok) return alert(data.error);
    clearPropInputs();
    loadManageProperties();
  }

  async function deleteProperty() {
    if (!selectedPropId) return alert("اختر عقاراً من الجدول للحذف");
    await fetch("/api/properties/" + selectedPropId, { method: "DELETE" });
    clearPropInputs();
    loadManageProperties();
  }

  /* ---------- البحث ومعرض البيوت ---------- */
  async function loadSearchProperties() {
    const q = document.getElementById("search-input").value;
    const res = await fetch("/api/properties?q=" + encodeURIComponent(q));
    const rows = await res.json();
    const tbody = document.getElementById("search-tbody");
    tbody.innerHTML = "";
    rows.forEach(r => {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${r.id}</td><td>${r.prop_type}</td><td>${r.offer_type}</td>
        <td>${r.location}</td><td>${r.area} m</td><td>${r.price} IQD</td><td>${r.phone}</td>`;
      tr.onclick = () => {
        document.querySelectorAll("#search-tbody tr").forEach(row => row.classList.remove("selected"));
        tr.classList.add("selected");
        const banner = document.getElementById("chosen-banner");
        banner.classList.add("active");
        banner.textContent = `تم اختيار ( رقم العقار: ${r.id} | نوع العقار: ${r.prop_type} | نوع العرض: ${r.offer_type} | الموقع: ${r.location} | المساحة: ${r.area} m | السعر: ${r.price} IQD | الهاتف: ${r.phone} )`;
      };
      tbody.appendChild(tr);
    });
  }

  /* ---------- الملف الشخصي ---------- */
  function syncIdentitySlots() {
    const inp = document.getElementById("prof-identity");
    inp.value = inp.value.replace(/\D/g, "").slice(0, 12);
    const val = inp.value;
    const wrap = document.getElementById("id-slots-visual");
    wrap.innerHTML = "";
    for (let i = 0; i < 12; i++) {
      const div = document.createElement("div");
      div.className = "id-slot";
      div.textContent = val[i] || "*";
      wrap.appendChild(div);
    }
  }

  async function openProfileScreen(targetId = null) {
    showScreen("profile");
    document.getElementById("profile-success-card").style.display = "none";
    document.getElementById("profile-form-card").style.display = "block";
    const res = await fetch("/api/profiles");
    allProfiles = await res.json();

    if (allProfiles.length === 0) {
      backProfileId = null;
      renderProfileForm(null, "create");
    } else {
      const chosen = allProfiles.find(p => p.id === Number(targetId)) || allProfiles[0];
      backProfileId = null;
      renderProfileForm(chosen, "view");
    }
  }

  function startCreateProfile() {
    if (allProfiles.length >= 3) return alert("يمكن إنشاء ثلاثة حسابات كحد أقصى.");
    document.getElementById("profile-success-card").style.display = "none";
    document.getElementById("profile-form-card").style.display = "block";
    backProfileId = currentProfile ? currentProfile.id : null;
    renderProfileForm(null, "create");
  }

  function enableProfileEdit() {
    backProfileId = currentProfile.id;
    renderProfileForm(currentProfile, "edit");
  }

  function profileGoBack() {
    if (backProfileId) openProfileScreen(backProfileId);
    else showScreen("intro");
  }

  function switchAccount(id) {
    const chosen = allProfiles.find(p => p.id === Number(id));
    if (chosen) renderProfileForm(chosen, "view");
  }

  function renderProfileForm(profile, mode) {
    currentProfile = profile;
    profileMode = mode;
    const disabled = mode === "view";

    const pickerBar = document.getElementById("account-picker-bar");
    if (mode === "view" && allProfiles.length > 1) {
      pickerBar.style.display = "block";
      const sel = document.getElementById("account-picker-select");
      sel.innerHTML = allProfiles.map(p =>
        `<option value="${p.id}" ${p.id === profile.id ? "selected" : ""}>${p.full_name} - حساب #${p.id}</option>`
      ).join("");
    } else {
      pickerBar.style.display = "none";
    }

    document.getElementById("prof-name").value = profile ? profile.full_name : "";
    document.getElementById("prof-gov").value = profile ? profile.governorate : "";
    document.getElementById("prof-gender").value = profile ? profile.gender : "";
    document.getElementById("prof-phone").value = profile ? profile.personal_number : "";
    document.getElementById("prof-identity").value = profile ? profile.identity_number : "";
    document.getElementById("profile-photo-input").value = "";
    syncIdentitySlots();

    ["prof-name", "prof-gov", "prof-gender", "prof-phone", "prof-identity"].forEach(id => {
      document.getElementById(id).disabled = disabled;
    });

    const avatarImg = document.getElementById("avatar-img");
    const avatarPh = document.getElementById("avatar-placeholder");
    if (profile && profile.photo_url) {
      avatarImg.src = profile.photo_url;
      avatarImg.style.display = "block";
      avatarPh.style.display = "none";
    } else {
      avatarImg.style.display = "none";
      avatarPh.style.display = "block";
    }

    document.getElementById("photo-hint").style.display = disabled ? "none" : "block";
    document.getElementById("profile-view-actions").style.display = disabled ? "block" : "none";
    document.getElementById("add-extra-account-wrap").style.display = allProfiles.length < 3 ? "block" : "none";
    document.getElementById("profile-save-wrap").style.display = disabled ? "none" : "block";
    document.getElementById("profile-save-btn").textContent = mode === "create" ? "إنشاء الحساب" : "حفظ التعديلات";
  }

  function triggerPhotoPick() {
    if (profileMode === "view") return;
    document.getElementById("profile-photo-input").click();
  }

  function previewPhoto(event) {
    const file = event.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = e => {
      const avatarImg = document.getElementById("avatar-img");
      avatarImg.src = e.target.result;
      avatarImg.style.display = "block";
      document.getElementById("avatar-placeholder").style.display = "none";
    };
    reader.readAsDataURL(file);
  }

  async function submitProfile() {
    const fd = new FormData();
    if (profileMode === "edit" && currentProfile) {
      fd.append("id", currentProfile.id);
      fd.append("existing_photo", currentProfile.photo_path || "");
    }
    fd.append("full_name", document.getElementById("prof-name").value);
    fd.append("governorate", document.getElementById("prof-gov").value);
    fd.append("gender", document.getElementById("prof-gender").value);
    fd.append("personal_number", document.getElementById("prof-phone").value);
    fd.append("identity_number", document.getElementById("prof-identity").value);

    const fileInput = document.getElementById("profile-photo-input");
    if (fileInput.files[0]) fd.append("photo", fileInput.files[0]);

    const res = await fetch("/api/profiles", { method: "POST", body: fd });
    const data = await res.json();
    if (!data.ok) return alert(data.error);

    if (data.created) {
      const listRes = await fetch("/api/profiles");
      allProfiles = await listRes.json();
      currentProfile = allProfiles.find(p => p.id === data.id) || allProfiles[0];
      document.getElementById("profile-form-card").style.display = "none";
      document.getElementById("profile-success-card").style.display = "block";
      document.getElementById("success-add-more-btn").style.display = allProfiles.length < 3 ? "block" : "none";
      document.getElementById("success-switch-btn").style.display = allProfiles.length > 1 ? "block" : "none";
    } else {
      alert("تم تحديث معلومات الحساب بنجاح.");
      openProfileScreen(data.id);
    }
  }

  async function deleteCurrentProfile() {
    if (!currentProfile) return;
    if (!confirm("هل أنت متأكد من حذف هذا الحساب؟ لا يمكن التراجع عن هذا الإجراء.")) return;
    await fetch("/api/profiles/" + currentProfile.id, { method: "DELETE" });
    alert("تم حذف الحساب بنجاح.");
    openProfileScreen();
  }

  syncIdentitySlots();
</script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
