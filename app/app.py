
import os
import pymysql
from flask import Flask, request, redirect, url_for, send_from_directory
from werkzeug.utils import secure_filename

app = Flask(__name__)

DB_HOST = os.environ.get("DB_HOST", "")
DB_USER = os.environ.get("DB_USER", "admin")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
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


def efs_mounted():
    return os.path.ismount(EFS_MOUNT)


@app.route("/health")
def health():
    try:
        conn = get_db()
        conn.close()
        db_status = "connected"
    except Exception:
        db_status = "NOT connected"

    efs_status = "mounted" if efs_mounted() else "NOT mounted"

    result = f"Database: {db_status}\nEFS: {efs_status}\n"

    status_code = (
        200 if db_status == "connected" and efs_status == "mounted"
        else 503
    )

    return result, status_code, {"Content-Type": "text/plain"}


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

            for table in tables:
                safe_table = table.replace("`", "``")
                cursor.execute(f"SELECT * FROM `{safe_table}` LIMIT 100")
                records = cursor.fetchall()

                if records:
                    students = records
                    break

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS campusconnect_profiles (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(150) NOT NULL,
                    roll_no VARCHAR(50) NOT NULL,
                    photo_name VARCHAR(255),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                SELECT name, roll_no, photo_name
                FROM campusconnect_profiles
                ORDER BY id DESC
            """)

            profiles = cursor.fetchall()

        conn.close()

        student_rows = ""

        for student in students:
            student_rows += "<tr>"
            for value in student.values():
                student_rows += f"<td>{value if value is not None else ''}</td>"
            student_rows += "</tr>"

        student_headers = ""

        if students:
            for column in students[0].keys():
                student_headers += f"<th>{column}</th>"

        profile_cards = ""

        for profile in profiles:
            photo = ""

            if profile["photo_name"]:
                photo = (
                    f'<img src="/photos/{profile["photo_name"]}" '
                    'width="100" height="100" '
                    'style="object-fit:cover;border-radius:10px;">'
                )

            profile_cards += f"""
                <div class="profile">
                    {photo}
                    <h3>{profile['name']}</h3>
                    <p>Roll No: {profile['roll_no']}</p>
                </div>
            """

        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>CampusConnect</title>
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <style>
                body {{
                    margin: 0;
                    background: #f1f5f9;
                    font-family: Arial, sans-serif;
                    color: #1e293b;
                }}
                header {{
                    background: #1e3a8a;
                    color: white;
                    padding: 25px 8%;
                }}
                main {{
                    max-width: 1100px;
                    margin: 30px auto;
                    padding: 0 20px;
                }}
                .card {{
                    background: white;
                    padding: 25px;
                    margin-bottom: 25px;
                    border-radius: 12px;
                    box-shadow: 0 2px 8px #00000010;
                }}
                h1, h2 {{ color: #1d4ed8; }}
                header h1 {{ color: white; }}
                table {{
                    width: 100%;
                    border-collapse: collapse;
                    overflow-x: auto;
                }}
                th, td {{
                    padding: 12px;
                    border: 1px solid #ddd;
                    text-align: left;
                }}
                th {{ background: #dbeafe; }}
                input, button {{
                    padding: 12px;
                    margin: 7px 0;
                    border-radius: 6px;
                    border: 1px solid #cbd5e1;
                }}
                button {{
                    background: #2563eb;
                    color: white;
                    cursor: pointer;
                }}
                .profiles {{
                    display: flex;
                    flex-wrap: wrap;
                    gap: 20px;
                }}
                .profile {{
                    background: #eff6ff;
                    padding: 15px;
                    border-radius: 10px;
                }}
            </style>
        </head>
        <body>
            <header>
                <h1>CampusConnect</h1>
                <p>Student Management Portal</p>
            </header>
            <main>
                <section class="card">
                    <h2>Welcome to CampusConnect</h2>
                    <p>Your student directory and profile management portal.</p>
                    <p>Database: Connected</p>
                    <p>EFS: {"Mounted" if efs_mounted() else "Not mounted"}</p>
                </section>

                <section class="card">
                    <h2>Student Directory</h2>
                    <div style="overflow-x:auto">
                        <table>
                            <tr>{student_headers}</tr>
                            {student_rows if students else
                            '<tr><td>No migrated records found.</td></tr>'}
                        </table>
                    </div>
                </section>

                <section class="card">
                    <h2>Add Your Profile</h2>
                    <form action="/add" method="POST"
                          enctype="multipart/form-data">
                        <input name="name" placeholder="Your name" required>
                        <br>
                        <input name="roll_no" placeholder="Roll number" required>
                        <br>
                        <input type="file" name="photo" accept="image/*">
                        <br>
                        <button type="submit">Save Profile</button>
                    </form>
                </section>

                <section class="card">
                    <h2>Student Profiles</h2>
                    <div class="profiles">
                        {profile_cards if profile_cards else
                        '<p>No profiles added yet.</p>'}
                    </div>
                </section>
            </main>
        </body>
        </html>
        """

    except Exception as error:
        return f"Application error: {error}", 500


@app.route("/add", methods=["POST"])
def add_profile():
    name = request.form.get("name", "").strip()
    roll_no = request.form.get("roll_no", "").strip()

    if not name or not roll_no:
        return "Name and roll number are required.", 400

    if not efs_mounted():
        return "EFS is not mounted. Photo cannot be uploaded.", 503

    photo = request.files.get("photo")
    photo_name = ""

    try:
        if photo and photo.filename:
            filename = secure_filename(photo.filename)

            if not filename:
                return "Invalid photo filename.", 400

            photo_name = secure_filename(roll_no + "_" + filename)
            os.makedirs(EFS_MOUNT, exist_ok=True)
            photo.save(os.path.join(EFS_MOUNT, photo_name))

        conn = get_db()

        with conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS campusconnect_profiles (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(150) NOT NULL,
                    roll_no VARCHAR(50) NOT NULL,
                    photo_name VARCHAR(255),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
        return f"Profile error: {error}", 500


@app.route("/photos/<path:filename>")
def photos(filename):
    return send_from_directory(EFS_MOUNT, filename)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)

