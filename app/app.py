
import os
import pymysql
from flask import Flask, request, redirect, url_for, send_from_directory
from werkzeug.utils import secure_filename

app = Flask(__name__)

DB_HOST = os.environ.get("DB_HOST")
DB_USER = os.environ.get("DB_USER", "admin")
DB_PASSWORD = os.environ.get("DB_PASSWORD")
DB_NAME = os.environ.get("DB_NAME", "studentdb")
EFS_MOUNT = os.environ.get("EFS_MOUNT", "/mnt/efs")

app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024


def get_db():
    return pymysql.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        connect_timeout=10,
        cursorclass=pymysql.cursors.DictCursor
    )


@app.route("/health")
def health():
    try:
        conn = get_db()
        conn.close()
        db_status = "connected"
    except Exception:
        db_status = "NOT connected"

    efs_status = (
        "mounted" if os.path.ismount(EFS_MOUNT)
        else "NOT mounted"
    )

    result = f"Database: {db_status}\nEFS: {efs_status}\n"
    code = 200 if db_status == "connected" and efs_status == "mounted" else 503

    return result, code, {"Content-Type": "text/plain"}


@app.route("/")
def home():
    try:
        conn = get_db()

        with conn.cursor() as cursor:
            cursor.execute("SHOW TABLES")
            tables = [
                list(row.values())[0]
                for row in cursor.fetchall()
                if list(row.values())[0] != "campusconnect_profiles"
            ]

            students = []
            table_name = None

            for table in tables:
                safe_table = table.replace("`", "``")
                cursor.execute(f"SELECT * FROM `{safe_table}` LIMIT 100")
                records = cursor.fetchall()

                if records:
                    students = records
                    table_name = table
                    break

        conn.close()

        return """
        <html>
        <head>
            <title>CampusConnect</title>
            <style>
                body { font-family: Arial; background:#f1f5f9;
                       margin:40px; color:#1e293b; }
                .card { background:white; padding:25px;
                        border-radius:12px; margin-bottom:20px; }
                h1 { color:#1d4ed8; }
                table { width:100%; border-collapse:collapse; }
                th,td { padding:12px; border:1px solid #ddd;
                        text-align:left; }
                th { background:#dbeafe; }
            </style>
        </head>
        <body>
            <div class="card">
                <h1>CampusConnect</h1>
                <h3>Student Directory</h3>
                <p>Welcome to CampusConnect Student Management Portal.</p>
                <p>Database: Connected</p>
                <p>EFS: {}</p>
            </div>
            <div class="card">
                <h2>Student Records</h2>
                {}
            </div>
            <div class="card">
                <h2>Add Your Profile</h2>
                <form action="/add" method="POST" enctype="multipart/form-data">
                    <input name="name" placeholder="Your name" required>
                    <input name="roll_no" placeholder="Roll number" required>
                    <input type="file" name="photo" accept="image/*">
                    <button type="submit">Add Profile</button>
                </form>
            </div>
        </body>
        </html>
        """.format(
            "Mounted" if os.path.ismount(EFS_MOUNT) else "Not mounted",
            render_students(students, table_name)
        )

    except Exception as error:
        return f"Application error: {str(error)}", 500


def render_students(students, table_name):
    if not students:
        return "<p>No migrated student records found yet.</p>"

    columns = list(students[0].keys())
    html = "<p>Source table: " + str(table_name) + "</p><table><tr>"

    for col in columns:
        html += "<th>" + str(col) + "</th>"

    html += "</tr>"

    for student in students:
        html += "<tr>"
        for col in columns:
            html += "<td>" + str(student[col] or "") + "</td>"
        html += "</tr>"

    return html + "</table>"


@app.route("/add", methods=["POST"])
def add_profile():
    name = request.form.get("name", "").strip()
    roll_no = request.form.get("roll_no", "").strip()

    if not name or not roll_no:
        return "Name and roll number are required.", 400

    try:
        photo = request.files.get("photo")
        photo_name = ""

        if photo and photo.filename:
            filename = secure_filename(photo.filename)
            os.makedirs(EFS_MOUNT, exist_ok=True)
            photo_name = secure_filename(roll_no + "_" + filename)
            photo.save(os.path.join(EFS_MOUNT, photo_name))

        conn = get_db()

        with conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS campusconnect_profiles (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(150) NOT NULL,
                    roll_no VARCHAR(50) NOT NULL,
                    photo_name VARCHAR(255)
                )
            """)

            cursor.execute("""
                INSERT INTO campusconnect_profiles
                (name, roll_no, photo_name)
                VALUES (%s, %s, %s)
            """, (name, roll_no, photo_name))

        conn.commit()
        conn.close()

        return redirect(url_for("home"))

    except Exception as error:
        return f"Profile error: {str(error)}", 500


@app.route("/photos/<filename>")
def photos(filename):
    return send_from_directory(EFS_MOUNT, filename)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
