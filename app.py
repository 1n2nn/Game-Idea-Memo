from flask import Flask, render_template, request, redirect, session
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from datetime import datetime
import os
import uuid
from flask_wtf.csrf import CSRFProtect


app = Flask(__name__)
app.secret_key = "aa33f2dc492ebdbff80381c78cfb916953e37fab6701e6211d35f8d5730020e8"


csrf = CSRFProtect(app)


os.makedirs(
    "static/uploads",
    exist_ok=True
)

ALLOWED_EXTENSIONS = {
    "png",
    "jpg",
    "jpeg",
    "gif",
    "webp"
}

def allowed_file(filename):

    return (
        "." in filename and
        filename.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS
    )

@app.context_processor
def inject_theme():
    return {
        "theme": session.get(
            "theme",
            "light"
        )
    }



def init_db():
    conn = sqlite3.connect("ideas.db")
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS ideas(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        content TEXT NOT NULL,
        category TEXT NOT NULL,
        created_at TEXT NOT NULL,
        image TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
        
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS idea_images (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        idea_id INTEGER NOT NULL,
        filename TEXT NOT NULL,
        FOREIGN KEY(idea_id) REFERENCES ideas(id)
    )
    """)



    conn.commit()
    conn.close()


def cleanup_orphan_files():

    upload_folder = "static/uploads"

    conn = sqlite3.connect("ideas.db")
    cur = conn.cursor()

    cur.execute("""
        SELECT filename
        FROM idea_images
    """)

    db_files = {
        row[0]
        for row in cur.fetchall()
    }

    conn.close()

    if not os.path.exists(upload_folder):
        return

    for filename in os.listdir(upload_folder):

        if filename not in db_files:

            path = os.path.join(
                upload_folder,
                filename
            )

            if os.path.isfile(path):
                os.remove(path)

                print(
                    f"削除: {filename}"
                )


@app.route("/")
def index():

    if "user_id" not in session:
        return redirect("/login")

    search = request.args.get("search", "")

    conn = sqlite3.connect("ideas.db")
    cur = conn.cursor()

    cur.execute("""
    SELECT idea_id, filename
    FROM idea_images
    JOIN ideas ON ideas.id = idea_images.idea_id
    WHERE ideas.user_id = ?
    """, (session["user_id"],))

    rows = cur.fetchall()

    idea_images = {}

    for idea_id, filename in rows:
        idea_images.setdefault(int(idea_id), []).append(filename)

    if search:

        cur.execute("""
        SELECT id,title,content,category,created_at
        FROM ideas
        WHERE user_id=?
        AND (
            title LIKE ?
            OR content LIKE ?
        )
        ORDER BY id DESC
        """,
        (
            session["user_id"],
            f"%{search}%",
            f"%{search}%"
        ))

    else:

        cur.execute("""
        SELECT id,title,content,category,created_at
        FROM ideas
        WHERE user_id=?
        ORDER BY id DESC
        """,
        (session["user_id"],))

    ideas = cur.fetchall()

    conn.close()

    return render_template(
        "index.html",
        ideas=ideas,
        idea_images=idea_images,
        username=session["username"],
        search=search,
    )

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        hashed_password = generate_password_hash(password)

        conn = sqlite3.connect("ideas.db")
        cur = conn.cursor()

        try:
            cur.execute(
                """
                INSERT INTO users(username,password)
                VALUES(?,?)
                """,
                (username, hashed_password)
            )

            conn.commit()

            user_id = cur.lastrowid

            conn.close()

            session["user_id"] = user_id
            session["username"] = username

            return redirect("/")

        except:
            conn.close()
            return render_template(
                "register.html",
                error="このユーザー名は既に使用されています"
            )

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if "user_id" in session:
        return redirect("/")

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        conn = sqlite3.connect("ideas.db")
        cur = conn.cursor()

        cur.execute(
            """
            SELECT id,username,password
            FROM users
            WHERE username=?
            """,
            (username,)
        )

        user = cur.fetchone()

        conn.close()

        if user and check_password_hash(user[2], password):

            session["user_id"] = user[0]
            session["username"] = user[1]

            return redirect("/")

        return render_template(
            "login.html",
            error="ユーザー名またはパスワードが違います"
        )

    return render_template("login.html")


@app.route("/logout")
def logout():

    session.pop("user_id", None)
    session.pop("username", None)

    return redirect("/login")

@app.route("/change_password", methods=["GET", "POST"])
def change_password():

    if "user_id" not in session:
        return redirect("/login")

    if request.method == "POST":

        current_password = request.form["current_password"]
        new_password = request.form["new_password"]

        conn = sqlite3.connect("ideas.db")
        cur = conn.cursor()

        cur.execute(
            """
            SELECT password
            FROM users
            WHERE id=?
            """,
            (session["user_id"],)
        )

        user = cur.fetchone()

        if not user:
            conn.close()

            return render_template(
                "change_password.html",
                error="ユーザーが見つかりません"
            )

        if not check_password_hash(
            user[0],
            current_password
        ):
            conn.close()

            return render_template(
                "change_password.html",
                error="現在のパスワードが違います"
            )

        hashed_password = generate_password_hash(
            new_password
        )

        cur.execute(
            """
            UPDATE users
            SET password=?
            WHERE id=?
            """,
            (
                hashed_password,
                session["user_id"]
            )
        )

        conn.commit()
        conn.close()

        return render_template(
            "change_password.html",
            success="パスワードを変更しました"
        )

    return render_template(
        "change_password.html"
    )


@app.route("/add", methods=["GET","POST"])
def add():

    if "user_id" not in session:
        return redirect("/login")
    
    if request.method == "GET":
        return render_template("add.html")

    title = request.form["title"]
    content = request.form["content"]
    category = request.form["category"]
    images = request.files.getlist("images")  # ←ここ重要（複数）

    conn = sqlite3.connect("ideas.db")
    cur = conn.cursor()

    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ① ideasテーブルにまず保存（imageは使わない）
    cur.execute("""
        INSERT INTO ideas(
            user_id,
            title,
            content,
            category,
            created_at
        )
        VALUES(?,?,?,?,?)
    """, (
        session["user_id"],
        title,
        content,
        category,
        created_at
    ))

    idea_id = cur.lastrowid  # ←超重要（これが画像と紐づく）

    # ② 複数画像を保存
    for image in images:
        if image and image.filename != "" and allowed_file(image.filename):

            filename = str(uuid.uuid4()) + "_" + image.filename
            image.save(f"static/uploads/{filename}")


            cur.execute("""
                INSERT INTO idea_images (
                    idea_id,
                    filename
                ) VALUES (?, ?)
            """, (idea_id, filename))

    conn.commit()
    conn.close()

    return redirect("/")


@app.route("/delete/<int:id>", methods=["POST"])
def delete(id):

    if "user_id" not in session:
        return redirect("/login")

    conn = sqlite3.connect("ideas.db")
    cur = conn.cursor()

    # ① 削除対象の画像を取得
    cur.execute("""
        SELECT filename
        FROM idea_images
        WHERE idea_id=?
    """, (id,))

    images = cur.fetchall()

    # ② ファイル削除
    for (filename,) in images:
        path = f"static/uploads/{filename}"
        if os.path.exists(path):
            os.remove(path)

    # ③ idea_images削除
    cur.execute("""
        DELETE FROM idea_images
        WHERE idea_id=?
    """, (id,))

    # ④ ideas削除
    # ① idea存在チェック
    cur.execute("SELECT id FROM ideas WHERE id=? AND user_id=?", (id, session["user_id"]))
    idea = cur.fetchone()

    if not idea:
        conn.close()
        return redirect("/")
    

    cur.execute("""
    DELETE FROM ideas
    WHERE id=? AND user_id=?
    """, (id, session["user_id"]))
    
    conn.commit()
    conn.close()
    
    return redirect("/")
    

@app.route("/edit/<int:id>", methods=["GET", "POST"])
def edit(id):

    if "user_id" not in session:
        return redirect("/login")

    conn = sqlite3.connect("ideas.db")
    cur = conn.cursor()

    # =====================
    # POST
    # =====================
    if request.method == "POST":

            title = request.form["title"]
            content = request.form["content"]
            category = request.form["category"]
            new_images = request.files.getlist("images")

            # ideas更新
            cur.execute("""
                UPDATE ideas
                SET title=?, content=?, category=?
                WHERE id=? AND user_id=?
            """, (
                title,
                content,
                category,
                id,
                session["user_id"]
            ))

            # 有効な画像が選択された場合のみ画像更新
            if any(
                img.filename != "" and allowed_file(img.filename)
                for img in new_images
            ):

                # 古い画像取得
                cur.execute(
                    "SELECT filename FROM idea_images WHERE idea_id=?",
                    (id,)
                )
                old_images = cur.fetchall()

                # ファイル削除
                for (fname,) in old_images:
                    path = f"static/uploads/{fname}"

                    if os.path.exists(path):
                        os.remove(path)

                # DB削除
                cur.execute(
                    "DELETE FROM idea_images WHERE idea_id=?",
                    (id,)
                )

                # 新規保存
                for img in new_images:

                    if (
                        img.filename != ""
                        and allowed_file(img.filename)
                    ):

                        filename = (
                            str(uuid.uuid4())
                            + "_"
                            + img.filename
                        )

                        img.save(
                            f"static/uploads/{filename}"
                        )

                        cur.execute("""
                            INSERT INTO idea_images(
                                idea_id,
                                filename
                            )
                            VALUES(?,?)
                        """, (
                            id,
                            filename
                        ))

            conn.commit()
            conn.close()

            return redirect("/")

    # =====================
    # GET
    # =====================
    cur.execute("""
        SELECT id,title,content,category,created_at
        FROM ideas
        WHERE id=? AND user_id=?
    """, (id, session["user_id"]))
    idea = cur.fetchone()

    cur.execute("""
        SELECT filename FROM idea_images WHERE idea_id=?
    """, (id,))
    images = cur.fetchall()

    conn.close()

    if idea is None:
        return "データが見つかりません"

    return render_template("edit.html", idea=idea, images=images)

@app.route("/theme/<mode>")
def change_theme(mode):

    if mode in ["light", "dark"]:
        session["theme"] = mode

    return redirect("/")

@app.route("/idea/<int:id>")
def idea_detail(id):

    if "user_id" not in session:
        return redirect("/login")

    conn = sqlite3.connect("ideas.db")
    cur = conn.cursor()

    # アイデア本体
    cur.execute("""
        SELECT id,title,content,category,created_at
        FROM ideas
        WHERE id=? AND user_id=?
    """, (id, session["user_id"]))
    idea = cur.fetchone()

    # 画像一覧
    cur.execute("""
        SELECT filename
        FROM idea_images
        WHERE idea_id=?
    """, (id,))
    images = cur.fetchall()

    conn.close()

    if idea is None:
        return "データが見つかりません"

    return render_template(
        "detail.html",
        idea=idea,
        images=images
    )


if __name__ == "__main__":
    init_db()
    cleanup_orphan_files()

    app.run(debug=True)