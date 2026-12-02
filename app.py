from flask import Flask, render_template, request, redirect, session, send_file
import mysql.connector

import os
from werkzeug.utils import secure_filename

import pandas as pd
from io import BytesIO

from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib.styles import getSampleStyleSheet

app = Flask(__name__)

app.secret_key = "manufacturing_secret"

UPLOAD_FOLDER = "static/uploads"

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


os.makedirs(UPLOAD_FOLDER, exist_ok=True)
# =========================
# MySQL Connection
# =========================

db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="",
    database="manufacturing_db",
    port=3307
)

cursor = db.cursor()

# =========================
# Home Page
# =========================

@app.route("/")
def home():
    return render_template("login.html")

# =========================
# Register
# =========================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form["username"]
        email = request.form["email"]
        password = request.form["password"]

        cursor.execute(
            """
            INSERT INTO users(username,email,password)
            VALUES(%s,%s,%s)
            """,
            (username, email, password)
        )

        db.commit()

        return redirect("/")

    return render_template("register.html")

# =========================
# Login
# =========================

@app.route("/login", methods=["POST"])
def login():

    email = request.form["email"]
    password = request.form["password"]

    cursor.execute(
        """
        SELECT * FROM users
        WHERE email=%s AND password=%s
        """,
        (email, password)
    )

    user = cursor.fetchone()

    if user:
        session["username"] = user[1]
        return redirect("/dashboard")

    return "Invalid Login"

# =========================
# Logout
# =========================

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/")

# =========================
# Dashboard
# =========================

@app.route("/dashboard")
def dashboard():

    if "username" not in session:
        return redirect("/")

    cursor.execute("SELECT COUNT(*) FROM machines")
    total_machines = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*)
        FROM machines
        WHERE status='Running'
    """)
    running = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*)
        FROM machines
        WHERE status='Maintenance'
    """)
    maintenance = cursor.fetchone()[0]

        # =========================
    # Machine Search + Pagination
    # =========================

    search = request.args.get("search", "")
    page = request.args.get("page", 1, type=int)

    per_page = 5
    offset = (page - 1) * per_page

    cursor.execute(
        """
        SELECT *
        FROM machines
        WHERE machine_name LIKE %s
        LIMIT %s OFFSET %s
        """,
        (
            "%" + search + "%",
            per_page,
            offset
        )
    )

    machines = cursor.fetchall()

    cursor.execute(
        """
        SELECT COUNT(*)
        FROM machines
        WHERE machine_name LIKE %s
        """,
        (
            "%" + search + "%",
        )
    )

    total = cursor.fetchone()[0]

    total_pages = (total + per_page - 1) // per_page


    # =========================
    # AI Accuracy
    # =========================

    cursor.execute(
        "SELECT AVG(accuracy) FROM predictions"
    )

    accuracy = cursor.fetchone()[0]

    if accuracy is None:
        accuracy = 0


    # =========================
    # Predictions
    # =========================

    cursor.execute(
        "SELECT * FROM predictions"
    )

    predictions = cursor.fetchall()


    # =========================
    # Sensor Data
    # =========================

    cursor.execute(
        """
        SELECT temperature,
               vibration,
               pressure
        FROM sensor_data
        ORDER BY id
        """
    )

    sensor_data = cursor.fetchall()


    # =========================
    # Alerts
    # =========================

    alerts = []

    for row in sensor_data:

        temperature = row[0]
        vibration = row[1]
        pressure = row[2]

        if temperature > 80:
            alerts.append("🔴 High Temperature Detected")

        if vibration > 2.5:
            alerts.append("🟡 High Vibration Detected")

        if pressure < 95:
            alerts.append("🔵 Low Pressure Detected")

    if not alerts:
        alerts.append("🟢 System Operating Normally")


    return render_template(

        "dashboard.html",

        username=session["username"],

        total_machines=total_machines,

        running=running,

        maintenance=maintenance,

        accuracy=round(accuracy, 2),

        machines=machines,

        page=page,

        total_pages=total_pages,

        search=search,

        predictions=predictions,

        sensor_data=sensor_data,

        alerts=alerts
    )

# =========================
# Add Machine
# =========================

@app.route("/add_machine", methods=["GET", "POST"])
def add_machine():

    if "username" not in session:
        return redirect("/")

    if request.method == "POST":

        machine_name = request.form["machine_name"]
        machine_type = request.form["machine_type"]
        status = request.form["status"]

        image = request.files["image"]

        filename = ""

        if image and image.filename != "":
            filename = secure_filename(image.filename)
            image.save(
                os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    filename
                )
            )

        cursor.execute("""
            INSERT INTO machines
            (machine_name, machine_type, status, image)
            VALUES(%s,%s,%s,%s)
        """, (
            machine_name,
            machine_type,
            status,
            filename
        ))

        db.commit()

        return redirect("/dashboard")

    return render_template("add_machine.html")

# =========================
# Analytics Page
# =========================

@app.route("/analytics")
def analytics():

    if "username" not in session:
        return redirect("/")

    cursor.execute(
        """
        SELECT
        AVG(temperature),
        AVG(vibration),
        AVG(pressure)
        FROM sensor_data
        """
    )

    result = cursor.fetchone()

    return render_template(
        "analytics.html",
        username=session["username"],
        avg_temp=round(result[0], 2),
        avg_vibration=round(result[1], 2),
        avg_pressure=round(result[2], 2)
    )


# =========================
# AI Prediction Page
# =========================

@app.route("/prediction")
def prediction():

    if "username" not in session:
        return redirect("/")

    cursor.execute(
        """
        SELECT
        machines.machine_name,
        predictions.prediction,
        predictions.accuracy,
        predictions.prediction_time

        FROM predictions

        INNER JOIN machines

        ON machines.machine_id = predictions.machine_id
        """
    )

    prediction_data = cursor.fetchall()

    return render_template(
        "prediction.html",
        username=session["username"],
        predictions=prediction_data
    )


# =========================
# Alerts Page
# =========================

@app.route("/alerts")
def alerts_page():

    if "username" not in session:
        return redirect("/")

    cursor.execute(
        """
        SELECT temperature,
               vibration,
               pressure
        FROM sensor_data
        ORDER BY id DESC
        """
    )

    sensor_data = cursor.fetchall()

    alert_list = []

    for row in sensor_data:

        temperature = row[0]
        vibration = row[1]
        pressure = row[2]

        if temperature > 80:
            alert_list.append("🔴 High Temperature Detected")

        if vibration > 2.5:
            alert_list.append("🟡 High Vibration Detected")

        if pressure < 95:
            alert_list.append("🔵 Low Pressure Detected")

    if not alert_list:
        alert_list.append("🟢 System Operating Normally")

    return render_template(
        "alerts.html",
        username=session["username"],
        alerts=alert_list
    )

# =========================
# Export Excel
# =========================
# =========================
# Export Excel
# =========================

@app.route("/export_excel")
def export_excel():

    if "username" not in session:
        return redirect("/")

    cursor.execute("""
        SELECT
            machine_id,
            machine_name,
            machine_type,
            status,
            image
        FROM machines
    """)

    machines = cursor.fetchall()

    df = pd.DataFrame(
        machines,
        columns=[
            "Machine ID",
            "Machine Name",
            "Machine Type",
            "Status",
            "Image"
        ]
    )

    output = BytesIO()

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(
            writer,
            index=False,
            sheet_name="Machines"
        )

    output.seek(0)

    return send_file(
        output,
        download_name="Machine_Report.xlsx",
        as_attachment=True,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

# =========================
# PDF Report
# =========================

@app.route("/download_pdf")
def download_pdf():

    if "username" not in session:
        return redirect("/")

    cursor.execute("""
        SELECT machine_name,
               machine_type,
               status
        FROM machines
    """)

    machines = cursor.fetchall()

    output = BytesIO()

    pdf = SimpleDocTemplate(output)

    elements = []

    styles = getSampleStyleSheet()

    elements.append(
        Paragraph(
            "AI Manufacturing Intelligence Report",
            styles["Title"]
        )
    )

    data = [["Machine", "Type", "Status"]]

    for machine in machines:
        data.append(list(machine))

    table = Table(data)

    table.setStyle(
        TableStyle([
            ("GRID", (0,0), (-1,-1), 1, None)
        ])
    )

    elements.append(table)

    pdf.build(elements)

    output.seek(0)

    return send_file(
        output,
        download_name="AI_Manufacturing_Report.pdf",
        as_attachment=True
    )


# =========================
# AI Chat Assistant
# =========================

@app.route("/ai_chat", methods=["POST"])
def ai_chat():

    if "username" not in session:
        return {"answer": "Please login first"}

    question = request.form["question"].lower()

    answer = ""

    # Total Machines
    if "machine" in question and ("how many" in question or "total" in question):

        cursor.execute("SELECT COUNT(*) FROM machines")
        count = cursor.fetchone()[0]

        answer = f"🏭 Total Machines : {count}"

    # Running Machines
    elif "running" in question:

        cursor.execute("""
            SELECT machine_name
            FROM machines
            WHERE status='Running'
        """)

        data = cursor.fetchall()

        if data:
            answer = "🟢 Running Machines : "
            answer += ", ".join([x[0] for x in data])
        else:
            answer = "No Running Machines"

    # Maintenance
    elif "maintenance" in question:

        cursor.execute("""
            SELECT machine_name
            FROM machines
            WHERE status='Maintenance'
        """)

        data = cursor.fetchall()

        if data:
            answer = "🔧 Maintenance Machines : "
            answer += ", ".join([x[0] for x in data])
        else:
            answer = "No Maintenance Required"

    # Accuracy
    elif "accuracy" in question:

        cursor.execute("SELECT AVG(accuracy) FROM predictions")

        acc = cursor.fetchone()[0]

        if acc:
            answer = f"🤖 AI Accuracy : {round(acc,2)}%"
        else:
            answer = "No Accuracy Data"

    # Temperature
    elif "temperature" in question:

        cursor.execute("SELECT MAX(temperature) FROM sensor_data")

        temp = cursor.fetchone()[0]

        answer = f"🌡 Maximum Temperature : {temp} °C"

    # Average Temperature
    elif "average temperature" in question:

        cursor.execute("SELECT AVG(temperature) FROM sensor_data")

        temp = cursor.fetchone()[0]

        answer = f"🌡 Average Temperature : {round(temp,2)} °C"

    # Pressure
    elif "pressure" in question:

        cursor.execute("SELECT AVG(pressure) FROM sensor_data")

        p = cursor.fetchone()[0]

        answer = f"🔵 Average Pressure : {round(p,2)}"

    # Vibration
    elif "vibration" in question:

        cursor.execute("SELECT MAX(vibration) FROM sensor_data")

        v = cursor.fetchone()[0]

        answer = f"⚙ Maximum Vibration : {v}"

    # Alerts
    elif "alert" in question or "problem" in question:

        cursor.execute("""
            SELECT machine_name
            FROM machines
            WHERE machine_id IN(
                SELECT machine_id
                FROM sensor_data
                WHERE temperature > 80
            )
        """)

        data = cursor.fetchall()

        if data:
            answer = "🔴 High Temperature Machines : "
            answer += ", ".join([x[0] for x in data])
        else:
            answer = "🟢 No High Temperature"

    # Best Machine
    elif "best machine" in question:

        cursor.execute("""
            SELECT machines.machine_name
            FROM predictions
            INNER JOIN machines
            ON machines.machine_id = predictions.machine_id
            ORDER BY accuracy DESC
            LIMIT 1
        """)

        row = cursor.fetchone()

        if row:
            answer = f"🏆 Best Machine : {row[0]}"
        else:
            answer = "No Prediction Data"

    else:

        answer = """
🤖 AI Assistant

You can ask:

• How many machines?
• Running machines
• Maintenance machines
• AI Accuracy
• Temperature
• Average Temperature
• Pressure
• Vibration
• Best Machine
• Alerts
"""

    return {
         "reply": answer
    }

# =========================
# Delete Machine
# =========================

@app.route("/delete_machine/<int:id>")
def delete_machine(id):

    if "username" not in session:
        return redirect("/")

    cursor.execute(
        "DELETE FROM machines WHERE machine_id=%s",
        (id,)
    )

    db.commit()

    return redirect("/dashboard")

# =========================
# Edit Machine
# =========================

@app.route("/edit_machine/<int:id>", methods=["GET", "POST"])
def edit_machine(id):

    if "username" not in session:
        return redirect("/")

    if request.method == "POST":

        machine_name = request.form["machine_name"]
        machine_type = request.form["machine_type"]
        status = request.form["status"]

        cursor.execute("""
            UPDATE machines
            SET machine_name=%s,
                machine_type=%s,
                status=%s
            WHERE machine_id=%s
        """, (
            machine_name,
            machine_type,
            status,
            id
        ))

        db.commit()

        return redirect("/dashboard")

    cursor.execute(
        "SELECT * FROM machines WHERE machine_id=%s",
        (id,)
    )

    machine = cursor.fetchone()

    return render_template(
        "edit_machine.html",
        machine=machine
    )


# =========================
# Run App
# =========================

if __name__ == "__main__":

    app.run(debug=True)