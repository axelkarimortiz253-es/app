from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime

app = Flask(__name__)
app.secret_key = "clave_secreta_cambiar"

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "pou"

DATABASE_URL = os.environ.get("DATABASE_URL")


preguntas = [
    "El docente explica claramente los temas de la asignatura.",
    "El docente demuestra dominio de los contenidos.",
    "El docente utiliza ejemplos para facilitar el aprendizaje.",
    "El docente cumple con el programa de la asignatura.",
    "El docente inicia y termina sus clases puntualmente.",
    "El docente promueve la participación de los estudiantes.",
    "El docente utiliza materiales didácticos adecuados.",
    "El docente resuelve las dudas de los estudiantes.",
    "El docente evalúa de manera justa y objetiva.",
    "El docente muestra respeto y disposición hacia los estudiantes."
]


preguntas_abiertas = [
    "¿Qué aspectos positivos destacas del docente?",
    "¿Qué aspectos consideras que podría mejorar?",
    "¿Cómo describirías la forma en que imparte sus clases?",
    "¿Qué actividades te gustaría que incorporara?",
    "¿Algún comentario o sugerencia adicional?"
]


def conectar():
    if not DATABASE_URL:
        raise RuntimeError("Configura la variable de entorno DATABASE_URL para PostgreSQL.")
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def crear_tabla():
    conn = conectar()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS docentes (
                id SERIAL PRIMARY KEY,
                nombre TEXT NOT NULL,
                semestre TEXT NOT NULL,
                UNIQUE(nombre, semestre)
            )
            """)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS evaluaciones (
                id SERIAL PRIMARY KEY,
                docente_id INTEGER REFERENCES docentes(id),
                nombre_docente TEXT NOT NULL,
                grupo TEXT NOT NULL,
                semestre TEXT,
                fecha TEXT NOT NULL,
                p1 INTEGER NOT NULL,
                p2 INTEGER NOT NULL,
                p3 INTEGER NOT NULL,
                p4 INTEGER NOT NULL,
                p5 INTEGER NOT NULL,
                p6 INTEGER NOT NULL,
                p7 INTEGER NOT NULL,
                p8 INTEGER NOT NULL,
                p9 INTEGER NOT NULL,
                p10 INTEGER NOT NULL,
                abierta1 TEXT,
                abierta2 TEXT,
                abierta3 TEXT,
                abierta4 TEXT,
                abierta5 TEXT
            )
            """)
            cursor.execute("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = current_schema()
                  AND table_name = 'evaluaciones'
            """)
            columnas = {fila["column_name"] for fila in cursor.fetchall()}
            if "docente_id" not in columnas:
                cursor.execute(
                    "ALTER TABLE evaluaciones ADD COLUMN docente_id INTEGER REFERENCES docentes(id)"
                )
            if "semestre" not in columnas:
                cursor.execute("ALTER TABLE evaluaciones ADD COLUMN semestre TEXT")
        conn.commit()
    finally:
        conn.close()


def guardar_evaluacion(docente_id, nombre_docente, grupo, respuestas, abiertas):
    conn = conectar()
    try:
        with conn:
            with conn.cursor() as cursor:
                cursor.execute("""
                INSERT INTO evaluaciones (
                    docente_id, nombre_docente, semestre, grupo, fecha,
                    p1, p2, p3, p4, p5,
                    p6, p7, p8, p9, p10,
                    abierta1, abierta2, abierta3,
                    abierta4, abierta5
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """, (
                    docente_id,
                    nombre_docente,
                    grupo,
                    grupo,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    *respuestas,
                    *abiertas
                ))
                return cursor.fetchone()["id"]
    finally:
        conn.close()


def requiere_admin(funcion):
    @wraps(funcion)
    def envoltura(*args, **kwargs):
        if not session.get("admin_autenticado"):
            return redirect(url_for("admin"))
        return funcion(*args, **kwargs)
    return envoltura


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        docente_id = request.form.get("docente_id", "").strip()
        grupo = request.form.get("grupo", "").strip()

        if not docente_id or not grupo:
            flash("Debes seleccionar un docente e indicar el grupo.")
            return redirect(url_for("index"))

        conn = conectar()
        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT id, nombre, semestre FROM docentes WHERE id = %s AND semestre = %s",
                    (docente_id, grupo)
                )
                docente = cursor.fetchone()
        finally:
            conn.close()

        if docente is None:
            flash("El docente no pertenece al grupo seleccionado. Elige uno de la lista.")
            return redirect(url_for("index"))

        respuestas = []
        for i in range(1, 11):
            respuesta = request.form.get(f"p{i}")

            if respuesta not in ["1", "2", "3", "4", "5"]:
                flash(f"Debes responder la pregunta {i}.")
                return redirect(url_for("index"))

            respuestas.append(int(respuesta))

        # Recuperar preguntas abiertas opcionales
        abiertas = [
            request.form.get(f"abierta{i}", "").strip()
            for i in range(1, 6)
        ]

        guardar_evaluacion(
            docente["id"],
            docente["nombre"],
            grupo,
            respuestas,
            abiertas
        )
        return redirect(url_for("gracias"))

    conn = conectar()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, nombre, semestre AS grupo FROM docentes ORDER BY nombre, semestre"
            )
            docentes = cursor.fetchall()
            cursor.execute(
                "SELECT DISTINCT semestre AS grupo FROM docentes ORDER BY semestre"
            )
            grupos = cursor.fetchall()
    finally:
        conn.close()

    return render_template(
        "index.html",
        docentes=docentes,
        grupos=grupos,
        preguntas=preguntas,
        preguntas_abiertas=preguntas_abiertas
    )


@app.route("/admin", methods=["GET", "POST"])
def admin():
    if session.get("admin_autenticado"):
        return render_template("admin.html")

    if request.method == "POST":
        usuario = request.form.get("usuario", "")
        contrasena = request.form.get("contrasena", "")
        if usuario == ADMIN_USERNAME and contrasena == ADMIN_PASSWORD:
            session.clear()
            session["admin_autenticado"] = True
            return redirect(url_for("admin"))
        flash("Usuario o contraseña incorrectos.")

    return render_template("login.html")


@app.route("/admin/cerrar-sesion", methods=["POST"])
def cerrar_sesion():
    session.clear()
    return redirect(url_for("admin"))


@app.route("/docentes", methods=["GET", "POST"])
@requiere_admin
def administrar_docentes():
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        grupo = request.form.get("grupo", "").strip()
        if not nombre or not grupo:
            flash("Debes indicar el nombre del docente y su grupo.")
        else:
            conn = conectar()
            try:
                with conn:
                    with conn.cursor() as cursor:
                        cursor.execute(
                            "INSERT INTO docentes (nombre, semestre) VALUES (%s, %s)",
                            (nombre, grupo)
                        )
                flash("El docente se agregó correctamente.")
            except psycopg2.IntegrityError:
                flash("Ese docente ya está registrado en ese grupo.")
            finally:
                conn.close()
        return redirect(url_for("administrar_docentes"))

    conn = conectar()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, nombre, semestre AS grupo FROM docentes ORDER BY nombre, semestre"
            )
            docentes = cursor.fetchall()
    finally:
        conn.close()
    return render_template("docentes.html", docentes=docentes)


@app.route("/docentes/<int:docente_id>/eliminar", methods=["POST"])
@requiere_admin
def eliminar_docente(docente_id):
    conn = conectar()
    try:
        try:
            with conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "DELETE FROM docentes WHERE id = %s",
                        (docente_id,)
                    )
                    eliminadas = cursor.rowcount
            if eliminadas:
                flash("El docente se eliminó correctamente.")
            else:
                flash("No se encontró el docente.")
        except psycopg2.IntegrityError:
            flash("No se puede eliminar el docente porque tiene evaluaciones. Elimina primero sus registros.")
    finally:
        conn.close()
    return redirect(url_for("administrar_docentes"))


@app.route("/registros/<int:evaluacion_id>/eliminar", methods=["POST"])
@requiere_admin
def eliminar_evaluacion(evaluacion_id):
    conn = conectar()
    try:
        with conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM evaluaciones WHERE id = %s",
                    (evaluacion_id,)
                )
                eliminadas = cursor.rowcount
        if eliminadas:
            flash("El registro se eliminó correctamente.")
        else:
            flash("No se encontró el registro.")
    finally:
        conn.close()
    return redirect(url_for("registros"))


@app.route("/gracias")
def gracias():
    return render_template("gracias.html")


@app.route("/registros")
@requiere_admin
def registros():
    conn = conectar()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT *,
                       (p1+p2+p3+p4+p5+p6+p7+p8+p9+p10) / 10.0 AS promedio
                FROM evaluaciones
                ORDER BY id DESC
            """)
            evaluaciones = cursor.fetchall()
    finally:
        conn.close()

    return render_template("registros.html", evaluaciones=evaluaciones)


crear_tabla()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
