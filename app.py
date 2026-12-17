"""
AI-Based Disease Prediction & Doctor Appointment Booking System
----------------------------------------------------------------
Main Flask backend application (`app.py`) with:
- SQLite database initialization and sample data seeding
- Secure user registration & login (Werkzeug password hashing)
- Clearly documented demonstration rule-based Disease Prediction engine
- Doctor directory & specialty search
- Doctor appointment booking with unique ID generation & duplicate-slot prevention
- Patient dashboard with appointment history, status updates, and prediction history
- Contact form submission storage

Note for beginners:
- Always use parameterized SQL queries (`?`) to prevent SQL injection.
- Never store plain-text passwords; always hash them before saving.
- The disease prediction engine here uses sample weighted symptom rules for
  educational demonstration only and is NOT a clinically validated AI model.
"""

from datetime import date, datetime
from functools import wraps
import json
import os
import re
import sqlite3
import uuid

from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
import razorpay
from werkzeug.security import check_password_hash, generate_password_hash

# Load environment variables from .env if present (keeps API keys out of source code)
load_dotenv()

# ---------------------------------------------------------------------------
# Application Configuration
# ---------------------------------------------------------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "database.db")

app = Flask(__name__)
# Use environment variable in production; fallback key provided for local student project use
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "carepulse-hospital-dev-secret-key-2026")


def get_razorpay_keys():
    """Read Razorpay Test/Live API keys from environment variables safely."""
    key_id = os.environ.get("RAZORPAY_KEY_ID", "").strip()
    key_secret = os.environ.get("RAZORPAY_KEY_SECRET", "").strip()
    if "your_key_id" in key_id or "your_razorpay" in key_secret:
        return "", ""
    return key_id, key_secret


def get_razorpay_client():
    """Return an authenticated Razorpay client if API keys are configured, else None."""
    key_id, key_secret = get_razorpay_keys()
    if not key_id or not key_secret:
        return None
    return razorpay.Client(auth=(key_id, key_secret))

# Standard clinic time slots available for doctor appointments
TIME_SLOTS = [
    "09:00 AM",
    "10:00 AM",
    "11:00 AM",
    "12:00 PM",
    "02:00 PM",
    "03:00 PM",
    "04:00 PM",
    "05:00 PM",
]

# Symptom catalog shown on the Disease Prediction page
SYMPTOM_CATALOG = [
    {"key": "fever", "label": "Fever", "icon": "bi-thermometer-high"},
    {"key": "headache", "label": "Headache", "icon": "bi-lightning-charge"},
    {"key": "cough", "label": "Cough", "icon": "bi-lungs"},
    {"key": "fatigue", "label": "Fatigue", "icon": "bi-battery-half"},
    {"key": "vomiting", "label": "Vomiting", "icon": "bi-droplet-half"},
    {"key": "chest_pain", "label": "Chest Pain", "icon": "bi-heart-pulse"},
    {"key": "stomach_pain", "label": "Stomach Pain", "icon": "bi-bandaid"},
    {"key": "body_pain", "label": "Body Pain", "icon": "bi-person-exclamation"},
    {"key": "breathing_difficulty", "label": "Breathing Difficulty", "icon": "bi-wind"},
]

# Sample rule-based knowledge base for demonstration disease prediction.
# Each entry maps symptom weights (higher weight = stronger indicator)
# along with educational description, precautions, and matching hospital specialty.
DISEASE_RULES = [
    {
        "disease": "Acute Cardiac Stress / Angina Alert",
        "weights": {
            "chest_pain": 5,
            "breathing_difficulty": 4,
            "fatigue": 2,
            "body_pain": 1,
        },
        "min_required": {"chest_pain"},
        "urgency": "High Priority Evaluation",
        "description": (
            "Chest discomfort combined with shortness of breath or fatigue can be associated "
            "with cardiovascular strain or angina. Immediate medical evaluation is strongly advised."
        ),
        "precautions": [
            "Stop physical exertion immediately and sit or rest upright calmly.",
            "Seek urgent emergency medical attention if chest pain spreads or persists.",
            "Avoid caffeine, smoking, or heavy meals until evaluated by a doctor.",
            "Keep any prior cardiac prescriptions or blood pressure logs ready.",
        ],
        "recommended_specialty": "Cardiology",
    },
    {
        "disease": "Lower Respiratory Infection / Bronchitis",
        "weights": {
            "cough": 4,
            "breathing_difficulty": 4,
            "fever": 3,
            "fatigue": 2,
            "chest_pain": 2,
        },
        "min_required": {"cough"},
        "urgency": "Prompt Consultation Recommended",
        "description": (
            "Persistent cough paired with breathing difficulty, fever, or chest tightness "
            "often points toward acute bronchitis or a lower respiratory tract infection."
        ),
        "precautions": [
            "Stay hydrated with warm fluids and get adequate rest.",
            "Use steam inhalation or a clean humidifier to ease airway irritation.",
            "Avoid smoke, dust, and cold polluted air.",
            "Monitor oxygen saturation and breathing rate; seek urgent care if breathing worsens.",
        ],
        "recommended_specialty": "Pulmonology",
    },
    {
        "disease": "Acute Gastroenteritis",
        "weights": {
            "stomach_pain": 5,
            "vomiting": 5,
            "fever": 2,
            "fatigue": 2,
            "body_pain": 1,
        },
        "min_required": {"stomach_pain"},
        "urgency": "Moderate Care Needed",
        "description": (
            "Abdominal pain alongside vomiting and mild fever is commonly seen in viral or "
            "bacterial gastroenteritis (stomach infection) or foodborne irritation."
        ),
        "precautions": [
            "Take small, frequent sips of Oral Rehydration Solution (ORS) or clear fluids.",
            "Eat bland, easily digestible foods (toast, rice, bananas) once vomiting settles.",
            "Avoid spicy, oily, dairy, and caffeinated foods for 48 hours.",
            "Consult a doctor promptly if dehydration, high fever, or severe cramps persist.",
        ],
        "recommended_specialty": "Gastroenterology",
    },
    {
        "disease": "Migraine / Severe Tension Headache",
        "weights": {
            "headache": 5,
            "vomiting": 2,
            "fatigue": 2,
            "body_pain": 1,
        },
        "min_required": {"headache"},
        "urgency": "Routine Specialist Review",
        "description": (
            "Throbbing or persistent headache accompanied by nausea/vomiting or fatigue "
            "is frequently consistent with migraine episodes or stress-induced tension headaches."
        ),
        "precautions": [
            "Rest in a quiet, dimly lit room and reduce screen brightness.",
            "Apply a cool compress to your forehead or a warm pack on neck muscles.",
            "Maintain regular hydration and consistent sleep schedules.",
            "Keep a brief log of headache triggers and frequency for your neurologist.",
        ],
        "recommended_specialty": "Neurology",
    },
    {
        "disease": "Seasonal Influenza (Viral Flu)",
        "weights": {
            "fever": 4,
            "cough": 3,
            "body_pain": 4,
            "headache": 3,
            "fatigue": 3,
        },
        "min_required": {"fever"},
        "urgency": "Standard Medical Consultation",
        "description": (
            "A combination of fever, generalized body aches, headache, cough, and tiredness "
            "is characteristic of seasonal influenza or a systemic viral upper respiratory infection."
        ),
        "precautions": [
            "Isolate from vulnerable family members and wear a mask if coughing.",
            "Rest well and drink plenty of water, herbal teas, or clear broths.",
            "Monitor temperature regularly and avoid self-medicating with antibiotics.",
            "Visit a general physician if fever remains high beyond 3 days.",
        ],
        "recommended_specialty": "General Medicine",
    },
    {
        "disease": "Gastritis / Acid Reflux Irritation",
        "weights": {
            "stomach_pain": 4,
            "chest_pain": 2,
            "vomiting": 2,
            "fatigue": 1,
        },
        "min_required": {"stomach_pain"},
        "urgency": "Routine Consultation",
        "description": (
            "Upper abdominal discomfort or burning sensation occasionally accompanied by mild "
            "chest tightness or nausea may indicate gastritis or acid reflux."
        ),
        "precautions": [
            "Eat smaller, balanced meals and avoid lying down right after eating.",
            "Limit acidic, fried, or heavily spiced foods.",
            "Elevate your head slightly while sleeping if nighttime reflux occurs.",
            "Do not ignore chest pain—confirm with a physician to rule out cardiac causes.",
        ],
        "recommended_specialty": "Gastroenterology",
    },
    {
        "disease": "Viral Fatigue & Myalgia Syndrome",
        "weights": {
            "fatigue": 4,
            "body_pain": 4,
            "headache": 2,
            "fever": 2,
        },
        "min_required": {"fatigue"},
        "urgency": "Routine Checkup Recommended",
        "description": (
            "Pronounced tiredness paired with muscle/body aches and mild fever or headache "
            "can occur during early viral recovery, dehydration, or nutritional deficiencies."
        ),
        "precautions": [
            "Prioritize 7-9 hours of restful sleep and avoid strenuous workouts.",
            "Maintain balanced nutrition rich in electrolytes, vitamins, and fluids.",
            "Schedule basic blood work (CBC, Vitamin D/B12) if fatigue lasts over a week.",
        ],
        "recommended_specialty": "Family Medicine",
    },
]


# ---------------------------------------------------------------------------
# Database Helper Functions
# ---------------------------------------------------------------------------
def get_db_connection():
    """Create and return a SQLite database connection with Row factory enabled."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    """Create database tables, unique indexes, and seed initial sample data if empty."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Users table for registered patients
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            phone TEXT NOT NULL,
            age INTEGER NOT NULL,
            gender TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )

    # 2. Doctors table
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS doctors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            specialty TEXT NOT NULL,
            department TEXT NOT NULL,
            qualification TEXT NOT NULL,
            experience_years INTEGER NOT NULL,
            consultation_fee INTEGER NOT NULL,
            available_days TEXT NOT NULL,
            image_filename TEXT NOT NULL,
            bio TEXT NOT NULL,
            rating REAL NOT NULL DEFAULT 4.8
        );
        """
    )

    # 3. Appointments table
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            appointment_uid TEXT NOT NULL UNIQUE,
            user_id INTEGER,
            patient_name TEXT NOT NULL,
            age INTEGER NOT NULL,
            gender TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT NOT NULL,
            department TEXT NOT NULL,
            doctor_id INTEGER NOT NULL,
            appointment_date TEXT NOT NULL,
            time_slot TEXT NOT NULL,
            problem_description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL,
            FOREIGN KEY (doctor_id) REFERENCES doctors (id) ON DELETE CASCADE
        );
        """
    )

    # Partial unique index ensures no two non-cancelled appointments share the same doctor, date, and slot
    cursor.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_active_appointment
        ON appointments (doctor_id, appointment_date, time_slot)
        WHERE status != 'Cancelled';
        """
    )

    # 4. Disease prediction history table
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            patient_name TEXT NOT NULL,
            age INTEGER NOT NULL,
            gender TEXT NOT NULL,
            symptoms TEXT NOT NULL,
            predicted_disease TEXT NOT NULL,
            match_score INTEGER NOT NULL,
            urgency TEXT NOT NULL,
            description TEXT NOT NULL,
            precautions TEXT NOT NULL,
            recommended_specialty TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
        );
        """
    )

    # 5. Contact messages table
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT,
            subject TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )

    # 6. Payments table (stores Razorpay & Pay-at-Hospital transactions safely — no card/CVV/UPI PIN)
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            payment_uid TEXT NOT NULL UNIQUE,
            appointment_id INTEGER NOT NULL,
            appointment_uid TEXT NOT NULL,
            patient_id INTEGER,
            patient_name TEXT NOT NULL,
            amount INTEGER NOT NULL,
            payment_method TEXT NOT NULL,
            transaction_reference TEXT NOT NULL,
            razorpay_order_id TEXT,
            razorpay_signature TEXT,
            payment_status TEXT NOT NULL DEFAULT 'Pending',
            payment_date TEXT NOT NULL,
            FOREIGN KEY (appointment_id) REFERENCES appointments (id) ON DELETE CASCADE,
            FOREIGN KEY (patient_id) REFERENCES users (id) ON DELETE SET NULL
        );
        """
    )

    # Safe schema migration on existing appointments table (preserves all existing records)
    existing_appt_cols = {
        row[1] for row in cursor.execute("PRAGMA table_info(appointments)").fetchall()
    }
    if "payment_method" not in existing_appt_cols:
        cursor.execute(
            "ALTER TABLE appointments ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'Pay at Hospital';"
        )
    if "payment_status" not in existing_appt_cols:
        cursor.execute(
            "ALTER TABLE appointments ADD COLUMN payment_status TEXT NOT NULL DEFAULT 'Pending';"
        )
    if "amount" not in existing_appt_cols:
        cursor.execute(
            "ALTER TABLE appointments ADD COLUMN amount INTEGER NOT NULL DEFAULT 0;"
        )

    # Upgrade any existing .svg doctor portrait filenames to realistic .jpg photos
    cursor.execute(
        """
        UPDATE doctors
        SET image_filename = REPLACE(image_filename, '.svg', '.jpg')
        WHERE image_filename LIKE '%.svg'
        """
    )

    # Backfill appointment amount from doctor consultation_fee where missing
    cursor.execute(
        """
        UPDATE appointments
        SET amount = COALESCE(
            (SELECT consultation_fee FROM doctors WHERE doctors.id = appointments.doctor_id),
            0
        )
        WHERE amount = 0
        """
    )

    # Seed sample doctors if table is empty
    doctor_count = cursor.execute("SELECT COUNT(*) FROM doctors").fetchone()[0]
    if doctor_count == 0:
        sample_doctors = [
            (
                "Dr. Elena Vance",
                "Cardiology",
                "Cardiology",
                "MBBS, MD (Medicine), FACC",
                15,
                120,
                "Mon, Wed, Fri",
                "doctor-1.jpg",
                "Senior Consultant Cardiologist specializing in preventive cardiology, hypertension, and non-invasive cardiac diagnostics.",
                4.9,
            ),
            (
                "Dr. Marcus Chen",
                "Pulmonology",
                "Pulmonology",
                "MBBS, MD (Pulmonary Medicine)",
                12,
                95,
                "Tue, Thu, Sat",
                "doctor-2.jpg",
                "Respiratory specialist experienced in asthma management, bronchitis, sleep apnea, and pulmonary function care.",
                4.8,
            ),
            (
                "Dr. Priya Patel",
                "General Medicine",
                "General Medicine",
                "MBBS, MD (Internal Medicine)",
                10,
                65,
                "Mon, Tue, Wed, Thu, Fri, Sat",
                "doctor-3.jpg",
                "Internal Medicine physician dedicated to comprehensive primary care, viral fevers, diabetes, and preventive health checkups.",
                4.9,
            ),
            (
                "Dr. Liam O'Connor",
                "Gastroenterology",
                "Gastroenterology",
                "MBBS, MD, DM (Gastroenterology)",
                13,
                100,
                "Mon, Tue, Thu, Fri",
                "doctor-4.jpg",
                "Specialist in digestive health, acid reflux, gastritis, liver wellness, and minimally invasive endoscopic procedures.",
                4.8,
            ),
            (
                "Dr. Sophia Alverez",
                "Neurology",
                "Neurology",
                "MBBS, MD, DM (Neurology)",
                11,
                110,
                "Wed, Thu, Sat",
                "doctor-5.jpg",
                "Board-certified neurologist focusing on migraine care, tension headaches, nerve disorders, and stroke prevention.",
                4.9,
            ),
            (
                "Dr. Noah Brooks",
                "Family Medicine",
                "Family Medicine",
                "MBBS, DCH, MD (Family Care)",
                9,
                70,
                "Mon, Wed, Fri, Sat",
                "doctor-6.jpg",
                "Compassionate family physician providing holistic care across all age groups, immunizations, and chronic wellness plans.",
                4.7,
            ),
        ]
        cursor.executemany(
            """
            INSERT INTO doctors (
                name, specialty, department, qualification, experience_years,
                consultation_fee, available_days, image_filename, bio, rating
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            sample_doctors,
        )

    # Seed one demo patient account + sample appointments & prediction history for quick demonstration
    user_count = cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if user_count == 0:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute(
            """
            INSERT INTO users (full_name, email, phone, age, gender, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "Sarah Johnson",
                "patient@carepulse.com",
                "5550192834",
                29,
                "Female",
                generate_password_hash("Patient@123"),
                now_str,
            ),
        )
        demo_user_id = cursor.lastrowid

        today_str = date.today().strftime("%Y-%m-%d")
        sample_appointments = [
            (
                "APT-20260001",
                demo_user_id,
                "Sarah Johnson",
                29,
                "Female",
                "5550192834",
                "patient@carepulse.com",
                "General Medicine",
                3,
                today_str,
                "10:00 AM",
                "Annual preventive health checkup and mild seasonal fatigue.",
                "Confirmed",
                now_str,
            ),
            (
                "APT-20260002",
                demo_user_id,
                "Sarah Johnson",
                29,
                "Female",
                "5550192834",
                "patient@carepulse.com",
                "Cardiology",
                1,
                "2026-12-28",
                "11:00 AM",
                "Routine blood pressure evaluation and ECG follow-up.",
                "Pending",
                now_str,
            ),
            (
                "APT-20260003",
                demo_user_id,
                "Sarah Johnson",
                29,
                "Female",
                "5550192834",
                "patient@carepulse.com",
                "Neurology",
                5,
                "2026-12-10",
                "03:00 PM",
                "Intermittent afternoon headache consultation.",
                "Cancelled",
                now_str,
            ),
        ]
        cursor.executemany(
            """
            INSERT INTO appointments (
                appointment_uid, user_id, patient_name, age, gender, phone, email,
                department, doctor_id, appointment_date, time_slot, problem_description,
                status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            sample_appointments,
        )

        cursor.execute(
            """
            INSERT INTO predictions (
                user_id, patient_name, age, gender, symptoms, predicted_disease,
                match_score, urgency, description, precautions, recommended_specialty, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                demo_user_id,
                "Sarah Johnson",
                29,
                "Female",
                json.dumps(["Fever", "Cough", "Body Pain", "Fatigue"]),
                "Seasonal Influenza (Viral Flu)",
                85,
                "Standard Medical Consultation",
                "A combination of fever, generalized body aches, headache, cough, and tiredness is characteristic of seasonal influenza or a systemic viral upper respiratory infection.",
                json.dumps(
                    [
                        "Isolate from vulnerable family members and wear a mask if coughing.",
                        "Rest well and drink plenty of water, herbal teas, or clear broths.",
                        "Monitor temperature regularly and avoid self-medicating with antibiotics.",
                    ]
                ),
                "General Medicine",
                now_str,
            ),
        )

    # Seed sample payment records for existing demo appointments if payments table is empty
    payment_count = cursor.execute("SELECT COUNT(*) FROM payments").fetchone()[0]
    if payment_count == 0:
        demo_appts = cursor.execute(
            "SELECT * FROM appointments WHERE appointment_uid IN ('APT-20260001', 'APT-20260002')"
        ).fetchall()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for row in demo_appts:
            if row["appointment_uid"] == "APT-20260001":
                cursor.execute(
                    "UPDATE appointments SET payment_method = 'Razorpay Online', payment_status = 'Paid' WHERE id = ?",
                    (row["id"],),
                )
                cursor.execute(
                    """
                    INSERT INTO payments (
                        payment_uid, appointment_id, appointment_uid, patient_id, patient_name,
                        amount, payment_method, transaction_reference, razorpay_order_id,
                        razorpay_signature, payment_status, payment_date
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "PAY-20260001",
                        row["id"],
                        row["appointment_uid"],
                        row["user_id"],
                        row["patient_name"],
                        row["amount"] or 65,
                        "Razorpay (UPI)",
                        "pay_demo_20260001",
                        "order_demo_20260001",
                        "",
                        "Paid",
                        now_str,
                    ),
                )
            elif row["appointment_uid"] == "APT-20260002":
                cursor.execute(
                    """
                    INSERT INTO payments (
                        payment_uid, appointment_id, appointment_uid, patient_id, patient_name,
                        amount, payment_method, transaction_reference, razorpay_order_id,
                        razorpay_signature, payment_status, payment_date
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "PAY-20260002",
                        row["id"],
                        row["appointment_uid"],
                        row["user_id"],
                        row["patient_name"],
                        row["amount"] or 120,
                        "Pay at Hospital",
                        "HOSP-APT-20260002",
                        "",
                        "",
                        "Pending",
                        now_str,
                    ),
                )

    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Demonstration Disease Prediction Engine
# ---------------------------------------------------------------------------
def run_demo_disease_prediction(selected_keys):
    """
    Demonstration rule-based symptom matcher.
    Computes weighted overlap against `DISEASE_RULES` and returns the best-matching
    educational suggestion. Clearly NOT a clinically validated ML diagnostic system.
    """
    selected_set = set(selected_keys)

    # Critical safety override: chest pain + breathing difficulty always prioritizes Cardiology review
    if "chest_pain" in selected_set and "breathing_difficulty" in selected_set:
        cardiac_rule = DISEASE_RULES[0]
        return {
            "disease": cardiac_rule["disease"],
            "match_score": 92,
            "urgency": cardiac_rule["urgency"],
            "description": cardiac_rule["description"],
            "precautions": cardiac_rule["precautions"],
            "recommended_specialty": cardiac_rule["recommended_specialty"],
        }

    best_rule = None
    best_ratio = -1.0
    best_raw_score = -1

    for rule in DISEASE_RULES:
        weights = rule["weights"]
        max_possible = sum(weights.values())
        raw_score = sum(weights[sym] for sym in selected_set if sym in weights)

        # Bonus if rule's primary indicator symptom is present
        has_primary = bool(selected_set.intersection(rule["min_required"]))
        ratio = (raw_score / max_possible) if max_possible > 0 else 0.0
        if has_primary:
            ratio += 0.15

        if raw_score > 0 and (ratio > best_ratio or (ratio == best_ratio and raw_score > best_raw_score)):
            best_ratio = ratio
            best_raw_score = raw_score
            best_rule = rule

    # Fallback general evaluation if no specific rule matched strongly
    if best_rule is None:
        return {
            "disease": "Non-Specific Symptom Cluster (General Evaluation)",
            "match_score": 55,
            "urgency": "Standard Medical Consultation",
            "description": (
                "Your selected combination of symptoms does not point to a single rule pattern "
                "in this demonstration system. A general physician can evaluate your vital signs "
                "and medical history thoroughly."
            ),
            "precautions": [
                "Stay well hydrated and monitor any new or worsening symptoms.",
                "Record symptom duration and body temperature twice daily.",
                "Schedule a general consultation for an accurate physical examination.",
            ],
            "recommended_specialty": "General Medicine",
        }

    # Normalize score cleanly to a 55-94% demonstration match range
    normalized_score = min(94, max(58, int(round(best_ratio * 85))))
    return {
        "disease": best_rule["disease"],
        "match_score": normalized_score,
        "urgency": best_rule["urgency"],
        "description": best_rule["description"],
        "precautions": best_rule["precautions"],
        "recommended_specialty": best_rule["recommended_specialty"],
    }


# ---------------------------------------------------------------------------
# Auth & Validation Helpers
# ---------------------------------------------------------------------------
def login_required(view_func):
    """Decorator to require an authenticated patient session."""

    @wraps(view_func)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access your patient dashboard.", "warning")
            return redirect(url_for("login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped_view


def get_current_user():
    """Return the logged-in user row from SQLite, or None if not logged in."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    conn = get_db_connection()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return user


def is_valid_email(email):
    """Basic email format validation."""
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email or ""))


def is_valid_phone(phone):
    """Allow 7 to 15 digits (ignoring spaces, dashes, plus sign)."""
    digits = re.sub(r"[\s\-\+\(\)]", "", phone or "")
    return digits.isdigit() and 7 <= len(digits) <= 15


def generate_appointment_uid(conn):
    """Generate a guaranteed-unique readable Appointment ID like APT-20261217-4F9A."""
    date_part = datetime.now().strftime("%Y%m%d")
    for _ in range(10):
        suffix = uuid.uuid4().hex[:4].upper()
        candidate = f"APT-{date_part}-{suffix}"
        existing = conn.execute(
            "SELECT 1 FROM appointments WHERE appointment_uid = ?", (candidate,)
        ).fetchone()
        if not existing:
            return candidate
    return f"APT-{date_part}-{uuid.uuid4().hex[:6].upper()}"


def generate_payment_uid(conn):
    """Generate a guaranteed-unique readable Payment ID like PAY-20261217-8A2C."""
    date_part = datetime.now().strftime("%Y%m%d")
    for _ in range(10):
        suffix = uuid.uuid4().hex[:4].upper()
        candidate = f"PAY-{date_part}-{suffix}"
        existing = conn.execute(
            "SELECT 1 FROM payments WHERE payment_uid = ?", (candidate,)
        ).fetchone()
        if not existing:
            return candidate
    return f"PAY-{date_part}-{uuid.uuid4().hex[:6].upper()}"


@app.context_processor
def inject_globals():
    """Expose current user and current year across all Jinja2 templates."""
    return {
        "current_user": get_current_user(),
        "current_year": datetime.now().year,
    }


# ---------------------------------------------------------------------------
# Public & Core Routes
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    """Homepage featuring hero, stats, services, featured doctors, testimonials, and contact."""
    conn = get_db_connection()
    doctors = conn.execute("SELECT * FROM doctors ORDER BY id ASC LIMIT 6").fetchall()
    doctor_count = conn.execute("SELECT COUNT(*) FROM doctors").fetchone()[0]
    appointment_count = conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
    prediction_count = conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
    conn.close()

    return render_template(
        "index.html",
        doctors=doctors,
        stats={
            "doctors": doctor_count,
            "patients": 12400 + appointment_count,
            "predictions": 8500 + prediction_count,
            "services": 12,
        },
    )


@app.route("/doctors")
def doctors():
    """Doctor directory page with specialty filtering and keyword search."""
    selected_specialty = request.args.get("specialty", "").strip()
    search_query = request.args.get("q", "").strip()

    conn = get_db_connection()
    specialties_rows = conn.execute(
        "SELECT DISTINCT specialty FROM doctors ORDER BY specialty ASC"
    ).fetchall()
    specialties = [row["specialty"] for row in specialties_rows]

    sql = "SELECT * FROM doctors WHERE 1=1"
    params = []

    if selected_specialty:
        sql += " AND LOWER(specialty) = LOWER(?)"
        params.append(selected_specialty)

    if search_query:
        sql += " AND (LOWER(name) LIKE LOWER(?) OR LOWER(specialty) LIKE LOWER(?) OR LOWER(qualification) LIKE LOWER(?))"
        like_term = f"%{search_query}%"
        params.extend([like_term, like_term, like_term])

    sql += " ORDER BY id ASC"
    doctor_list = conn.execute(sql, params).fetchall()
    conn.close()

    return render_template(
        "doctors.html",
        doctors=doctor_list,
        specialties=specialties,
        selected_specialty=selected_specialty,
        search_query=search_query,
    )


@app.route("/predict", methods=["GET", "POST"])
def predict():
    """AI-Based Disease Prediction demonstration page."""
    current_user = get_current_user()
    result = None
    form_data = {
        "patient_name": current_user["full_name"] if current_user else "",
        "age": current_user["age"] if current_user else "",
        "gender": current_user["gender"] if current_user else "",
        "selected_symptoms": [],
    }

    if request.method == "POST":
        patient_name = request.form.get("patient_name", "").strip()
        age_raw = request.form.get("age", "").strip()
        gender = request.form.get("gender", "").strip()
        selected_keys = request.form.getlist("symptoms")

        form_data = {
            "patient_name": patient_name,
            "age": age_raw,
            "gender": gender,
            "selected_symptoms": selected_keys,
        }

        # Validate inputs
        errors = []
        if not patient_name or len(patient_name) < 2:
            errors.append("Please enter a valid patient name (at least 2 characters).")
        try:
            age = int(age_raw)
            if age < 1 or age > 120:
                errors.append("Please enter an age between 1 and 120.")
        except ValueError:
            age = None
            errors.append("Please enter a valid numeric age.")

        if gender not in ("Male", "Female", "Other"):
            errors.append("Please select a gender.")

        valid_symptom_map = {item["key"]: item["label"] for item in SYMPTOM_CATALOG}
        clean_keys = [k for k in selected_keys if k in valid_symptom_map]
        if not clean_keys:
            errors.append("Please select at least one symptom to run the prediction.")

        if errors:
            for err in errors:
                flash(err, "danger")
        else:
            prediction = run_demo_disease_prediction(clean_keys)
            symptom_labels = [valid_symptom_map[k] for k in clean_keys]

            # Save prediction record to SQLite
            conn = get_db_connection()
            conn.execute(
                """
                INSERT INTO predictions (
                    user_id, patient_name, age, gender, symptoms, predicted_disease,
                    match_score, urgency, description, precautions, recommended_specialty, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session.get("user_id"),
                    patient_name,
                    age,
                    gender,
                    json.dumps(symptom_labels),
                    prediction["disease"],
                    prediction["match_score"],
                    prediction["urgency"],
                    prediction["description"],
                    json.dumps(prediction["precautions"]),
                    prediction["recommended_specialty"],
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            conn.commit()
            conn.close()

            result = {
                **prediction,
                "patient_name": patient_name,
                "age": age,
                "gender": gender,
                "symptom_labels": symptom_labels,
            }
            flash("Symptom assessment completed and saved to prediction records.", "success")

    return render_template(
        "predict.html",
        symptoms=SYMPTOM_CATALOG,
        form_data=form_data,
        result=result,
    )


@app.route("/appointment", methods=["GET", "POST"])
def appointment():
    """Doctor Appointment Booking page with duplicate-slot prevention."""
    current_user = get_current_user()
    conn = get_db_connection()
    all_doctors = conn.execute("SELECT * FROM doctors ORDER BY department ASC, name ASC").fetchall()
    departments = sorted({doc["department"] for doc in all_doctors})

    # Convert doctor rows to plain dicts for safe JSON serialization in JS
    doctors_json = [dict(doc) for doc in all_doctors]

    today_str = date.today().strftime("%Y-%m-%d")
    booking_confirmation = None

    # Pre-fill from query parameters (e.g., from Doctor Details or Disease Prediction page)
    pre_doctor_id = request.args.get("doctor_id", "").strip()
    pre_department = request.args.get("specialty", "").strip() or request.args.get("department", "").strip()
    pre_problem = request.args.get("problem", "").strip()
    pre_name = request.args.get("name", "").strip() or (current_user["full_name"] if current_user else "")
    pre_age = request.args.get("age", "").strip() or (str(current_user["age"]) if current_user else "")
    pre_gender = request.args.get("gender", "").strip() or (current_user["gender"] if current_user else "")

    if pre_doctor_id and not pre_department:
        for doc in all_doctors:
            if str(doc["id"]) == pre_doctor_id:
                pre_department = doc["department"]
                break

    form_data = {
        "patient_name": pre_name,
        "age": pre_age,
        "gender": pre_gender,
        "phone": current_user["phone"] if current_user else "",
        "email": current_user["email"] if current_user else "",
        "department": pre_department,
        "doctor_id": pre_doctor_id,
        "appointment_date": today_str,
        "time_slot": "",
        "problem_description": f"Follow-up regarding predicted concern: {pre_problem}" if pre_problem else "",
        "payment_option": "Pay Online",
    }

    if request.method == "POST":
        patient_name = request.form.get("patient_name", "").strip()
        age_raw = request.form.get("age", "").strip()
        gender = request.form.get("gender", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        department = request.form.get("department", "").strip()
        doctor_id_raw = request.form.get("doctor_id", "").strip()
        appointment_date = request.form.get("appointment_date", "").strip()
        time_slot = request.form.get("time_slot", "").strip()
        problem_description = request.form.get("problem_description", "").strip()
        payment_option = request.form.get("payment_option", "Pay at Hospital").strip()

        form_data = {
            "patient_name": patient_name,
            "age": age_raw,
            "gender": gender,
            "phone": phone,
            "email": email,
            "department": department,
            "doctor_id": doctor_id_raw,
            "appointment_date": appointment_date,
            "time_slot": time_slot,
            "problem_description": problem_description,
            "payment_option": payment_option,
        }

        errors = []
        if not patient_name or len(patient_name) < 2:
            errors.append("Please enter the patient's full name.")

        try:
            age = int(age_raw)
            if age < 1 or age > 120:
                errors.append("Age must be between 1 and 120.")
        except ValueError:
            age = None
            errors.append("Please enter a valid numeric age.")

        if gender not in ("Male", "Female", "Other"):
            errors.append("Please select a valid gender.")

        if not is_valid_phone(phone):
            errors.append("Please enter a valid phone number (7-15 digits).")

        if not is_valid_email(email):
            errors.append("Please enter a valid email address.")

        selected_doctor = None
        try:
            doctor_id = int(doctor_id_raw)
            selected_doctor = conn.execute(
                "SELECT * FROM doctors WHERE id = ?", (doctor_id,)
            ).fetchone()
            if not selected_doctor:
                errors.append("Selected doctor was not found.")
        except ValueError:
            doctor_id = None
            errors.append("Please select a doctor.")

        if not department:
            if selected_doctor:
                department = selected_doctor["department"]
            else:
                errors.append("Please select a department.")

        # Validate appointment date is today or future
        try:
            parsed_date = datetime.strptime(appointment_date, "%Y-%m-%d").date()
            if parsed_date < date.today():
                errors.append("Appointment date cannot be in the past.")
        except ValueError:
            errors.append("Please select a valid appointment date.")

        if time_slot not in TIME_SLOTS:
            errors.append("Please select a valid available time slot.")

        if not problem_description or len(problem_description) < 5:
            errors.append("Please briefly describe your health problem (at least 5 characters).")

        if payment_option not in ("Pay Online", "Pay at Hospital"):
            errors.append("Please choose a valid payment option.")

        # Check for duplicate active booking
        if not errors and selected_doctor:
            existing_slot = conn.execute(
                """
                SELECT appointment_uid FROM appointments
                WHERE doctor_id = ? AND appointment_date = ? AND time_slot = ? AND status != 'Cancelled'
                """,
                (doctor_id, appointment_date, time_slot),
            ).fetchone()

            if existing_slot:
                errors.append(
                    f"Sorry, {selected_doctor['name']} already has a booking on {appointment_date} at {time_slot}. "
                    "Please choose another time slot or date."
                )

        if errors:
            for err in errors:
                flash(err, "danger")
        else:
            appointment_uid = generate_appointment_uid(conn)
            payment_uid = generate_payment_uid(conn)
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            consultation_fee = int(selected_doctor["consultation_fee"])
            appt_payment_method = (
                "Razorpay Online" if payment_option == "Pay Online" else "Pay at Hospital"
            )
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO appointments (
                        appointment_uid, user_id, patient_name, age, gender, phone, email,
                        department, doctor_id, appointment_date, time_slot, problem_description,
                        status, payment_method, payment_status, amount, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, 'Pending', ?, ?)
                    """,
                    (
                        appointment_uid,
                        session.get("user_id"),
                        patient_name,
                        age,
                        gender,
                        phone,
                        email,
                        selected_doctor["department"],
                        doctor_id,
                        appointment_date,
                        time_slot,
                        problem_description,
                        appt_payment_method,
                        consultation_fee,
                        now_str,
                    ),
                )
                appointment_db_id = cursor.lastrowid

                tx_ref = (
                    f"ORD-PENDING-{appointment_uid}"
                    if payment_option == "Pay Online"
                    else f"HOSP-{appointment_uid}"
                )
                conn.execute(
                    """
                    INSERT INTO payments (
                        payment_uid, appointment_id, appointment_uid, patient_id, patient_name,
                        amount, payment_method, transaction_reference, razorpay_order_id,
                        razorpay_signature, payment_status, payment_date
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', '', 'Pending', ?)
                    """,
                    (
                        payment_uid,
                        appointment_db_id,
                        appointment_uid,
                        session.get("user_id"),
                        patient_name,
                        consultation_fee,
                        appt_payment_method,
                        tx_ref,
                        now_str,
                    ),
                )
                conn.commit()

                if payment_option == "Pay Online":
                    conn.close()
                    flash(
                        f"Appointment {appointment_uid} reserved! Please complete online payment below.",
                        "info",
                    )
                    return redirect(url_for("payment_page", appointment_uid=appointment_uid))

                booking_confirmation = {
                    "appointment_uid": appointment_uid,
                    "payment_uid": payment_uid,
                    "patient_name": patient_name,
                    "doctor_name": selected_doctor["name"],
                    "department": selected_doctor["department"],
                    "consultation_fee": consultation_fee,
                    "appointment_date": appointment_date,
                    "time_slot": time_slot,
                    "status": "Pending",
                    "payment_method": "Pay at Hospital",
                    "payment_status": "Pending",
                }
                flash(
                    f"Appointment booked successfully (Pay at Hospital)! Your Appointment ID is {appointment_uid}.",
                    "success",
                )
                # Reset slot selection after successful booking
                form_data["time_slot"] = ""
                form_data["problem_description"] = ""
            except sqlite3.IntegrityError:
                flash(
                    "This time slot was just booked by another patient. Please pick another available slot.",
                    "danger",
                )

    conn.close()
    return render_template(
        "appointment.html",
        departments=departments,
        doctors=all_doctors,
        doctors_json=doctors_json,
        time_slots=TIME_SLOTS,
        today_str=today_str,
        form_data=form_data,
        booking_confirmation=booking_confirmation,
    )


@app.route("/api/booked-slots")
def api_booked_slots():
    """Return already booked time slots for a specific doctor and date as JSON."""
    doctor_id = request.args.get("doctor_id", type=int)
    appointment_date = request.args.get("date", "").strip()
    if not doctor_id or not appointment_date:
        return jsonify({"booked_slots": []})

    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT time_slot FROM appointments
        WHERE doctor_id = ? AND appointment_date = ? AND status != 'Cancelled'
        """,
        (doctor_id, appointment_date),
    ).fetchall()
    conn.close()
    return jsonify({"booked_slots": [row["time_slot"] for row in rows]})


# ---------------------------------------------------------------------------
# Razorpay Online Payment & Verification Routes
# ---------------------------------------------------------------------------
@app.route("/payment/<appointment_uid>")
def payment_page(appointment_uid):
    """Display the dedicated Razorpay checkout & payment summary page for an appointment."""
    conn = get_db_connection()
    appt = conn.execute(
        """
        SELECT a.*, d.name AS doctor_name, d.specialty AS doctor_specialty,
               d.qualification AS doctor_qualification, d.consultation_fee,
               d.image_filename AS doctor_image
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.id
        WHERE a.appointment_uid = ?
        """,
        (appointment_uid,),
    ).fetchone()

    if not appt:
        conn.close()
        flash("Appointment record not found.", "danger")
        return redirect(url_for("appointment"))

    payment_record = conn.execute(
        "SELECT * FROM payments WHERE appointment_id = ? ORDER BY id DESC LIMIT 1",
        (appt["id"],),
    ).fetchone()
    conn.close()

    key_id, key_secret = get_razorpay_keys()
    razorpay_configured = bool(key_id and key_secret)
    is_test_mode = key_id.startswith("rzp_test_") if razorpay_configured else True

    return render_template(
        "payment.html",
        appt=appt,
        payment_record=payment_record,
        razorpay_configured=razorpay_configured,
        is_test_mode=is_test_mode,
    )


@app.route("/payment/<appointment_uid>/pay-at-hospital", methods=["POST"])
def switch_pay_at_hospital(appointment_uid):
    """Allow patient to switch an unpaid appointment to Pay at Hospital (Pending)."""
    conn = get_db_connection()
    appt = conn.execute(
        "SELECT * FROM appointments WHERE appointment_uid = ?", (appointment_uid,)
    ).fetchone()

    if not appt:
        conn.close()
        flash("Appointment not found.", "danger")
        return redirect(url_for("appointment"))

    if appt["payment_status"] == "Paid":
        conn.close()
        flash("This appointment has already been paid online.", "info")
        return redirect(url_for("payment_page", appointment_uid=appointment_uid))

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "UPDATE appointments SET payment_method = 'Pay at Hospital', payment_status = 'Pending' WHERE id = ?",
        (appt["id"],),
    )

    existing_pay = conn.execute(
        "SELECT id FROM payments WHERE appointment_id = ? ORDER BY id DESC LIMIT 1",
        (appt["id"],),
    ).fetchone()
    if existing_pay:
        conn.execute(
            """
            UPDATE payments
            SET payment_method = 'Pay at Hospital',
                transaction_reference = ?,
                payment_status = 'Pending',
                payment_date = ?
            WHERE id = ?
            """,
            (f"HOSP-{appointment_uid}", now_str, existing_pay["id"]),
        )
    else:
        conn.execute(
            """
            INSERT INTO payments (
                payment_uid, appointment_id, appointment_uid, patient_id, patient_name,
                amount, payment_method, transaction_reference, razorpay_order_id,
                razorpay_signature, payment_status, payment_date
            ) VALUES (?, ?, ?, ?, ?, ?, 'Pay at Hospital', ?, '', '', 'Pending', ?)
            """,
            (
                generate_payment_uid(conn),
                appt["id"],
                appointment_uid,
                appt["user_id"],
                appt["patient_name"],
                appt["amount"],
                f"HOSP-{appointment_uid}",
                now_str,
            ),
        )
    conn.commit()
    conn.close()

    flash(
        f"Appointment {appointment_uid} updated to Pay at Hospital (Payment Status: Pending).",
        "success",
    )
    return redirect(url_for("payment_page", appointment_uid=appointment_uid))


@app.route("/api/payment/create-order", methods=["POST"])
def api_create_payment_order():
    """
    Create a secure Razorpay order from the Flask backend using database consultation fee.
    Never exposes RAZORPAY_KEY_SECRET to the frontend.
    """
    rzp_client = get_razorpay_client()
    if not rzp_client:
        return (
            jsonify(
                {
                    "status": "error",
                    "message": (
                        "Razorpay Test API keys are not configured. Please set RAZORPAY_KEY_ID "
                        "and RAZORPAY_KEY_SECRET in your .env file."
                    ),
                }
            ),
            503,
        )

    payload = request.get_json(silent=True) or {}
    appointment_uid = str(payload.get("appointment_uid", "")).strip()
    if not appointment_uid:
        return jsonify({"status": "error", "message": "Missing appointment ID."}), 400

    conn = get_db_connection()
    appt = conn.execute(
        """
        SELECT a.*, d.consultation_fee, d.name AS doctor_name
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.id
        WHERE a.appointment_uid = ?
        """,
        (appointment_uid,),
    ).fetchone()

    if not appt:
        conn.close()
        return jsonify({"status": "error", "message": "Appointment not found."}), 404

    if appt["status"] == "Cancelled":
        conn.close()
        return jsonify({"status": "error", "message": "Cannot pay for a cancelled appointment."}), 400

    if appt["payment_status"] == "Paid":
        conn.close()
        return jsonify({"status": "error", "message": "Appointment is already paid."}), 400

    # Calculate amount strictly on the backend from database records (in paise for INR)
    amount_inr = int(appt["amount"] or appt["consultation_fee"])
    amount_paise = amount_inr * 100

    try:
        order = rzp_client.order.create(
            {
                "amount": amount_paise,
                "currency": "INR",
                "receipt": appointment_uid,
                "payment_capture": 1,
                "notes": {
                    "appointment_uid": appointment_uid,
                    "doctor_name": appt["doctor_name"],
                    "patient_name": appt["patient_name"],
                },
            }
        )
    except Exception as exc:
        conn.close()
        return (
            jsonify(
                {
                    "status": "error",
                    "message": f"Unable to create Razorpay order: {exc}",
                }
            ),
            502,
        )

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    existing_pay = conn.execute(
        "SELECT id, payment_uid FROM payments WHERE appointment_id = ? ORDER BY id DESC LIMIT 1",
        (appt["id"],),
    ).fetchone()

    if existing_pay:
        payment_uid = existing_pay["payment_uid"]
        conn.execute(
            """
            UPDATE payments
            SET amount = ?,
                payment_method = 'Razorpay Online',
                razorpay_order_id = ?,
                transaction_reference = ?,
                payment_status = 'Pending',
                payment_date = ?
            WHERE id = ?
            """,
            (amount_inr, order["id"], order["id"], now_str, existing_pay["id"]),
        )
    else:
        payment_uid = generate_payment_uid(conn)
        conn.execute(
            """
            INSERT INTO payments (
                payment_uid, appointment_id, appointment_uid, patient_id, patient_name,
                amount, payment_method, transaction_reference, razorpay_order_id,
                razorpay_signature, payment_status, payment_date
            ) VALUES (?, ?, ?, ?, ?, ?, 'Razorpay Online', ?, ?, '', 'Pending', ?)
            """,
            (
                payment_uid,
                appt["id"],
                appointment_uid,
                appt["user_id"],
                appt["patient_name"],
                amount_inr,
                order["id"],
                order["id"],
                now_str,
            ),
        )

    conn.commit()
    conn.close()

    key_id, _ = get_razorpay_keys()
    return jsonify(
        {
            "status": "ok",
            "key_id": key_id,
            "order_id": order["id"],
            "amount": order["amount"],
            "currency": order["currency"],
            "appointment_uid": appointment_uid,
            "payment_uid": payment_uid,
            "patient_name": appt["patient_name"],
            "email": appt["email"],
            "phone": appt["phone"],
            "doctor_name": appt["doctor_name"],
        }
    )


@app.route("/api/payment/verify", methods=["POST"])
def api_verify_payment():
    """
    Verify Razorpay payment signature strictly on the backend before updating
    appointment & payment status to Paid/Confirmed.
    """
    rzp_client = get_razorpay_client()
    if not rzp_client:
        return jsonify({"status": "error", "message": "Razorpay keys not configured."}), 503

    payload = request.get_json(silent=True) or {}
    appointment_uid = str(payload.get("appointment_uid", "")).strip()
    razorpay_order_id = str(payload.get("razorpay_order_id", "")).strip()
    razorpay_payment_id = str(payload.get("razorpay_payment_id", "")).strip()
    razorpay_signature = str(payload.get("razorpay_signature", "")).strip()

    if not all([appointment_uid, razorpay_order_id, razorpay_payment_id, razorpay_signature]):
        return (
            jsonify({"status": "error", "message": "Incomplete Razorpay verification payload."}),
            400,
        )

    conn = get_db_connection()
    appt = conn.execute(
        "SELECT * FROM appointments WHERE appointment_uid = ?", (appointment_uid,)
    ).fetchone()
    if not appt:
        conn.close()
        return jsonify({"status": "error", "message": "Appointment not found."}), 404

    pay_row = conn.execute(
        """
        SELECT * FROM payments
        WHERE appointment_id = ? AND razorpay_order_id = ?
        ORDER BY id DESC LIMIT 1
        """,
        (appt["id"], razorpay_order_id),
    ).fetchone()
    if not pay_row:
        conn.close()
        return (
            jsonify({"status": "error", "message": "Order mismatch for this appointment."}),
            400,
        )

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        # Cryptographic HMAC-SHA256 signature verification using RAZORPAY_KEY_SECRET
        rzp_client.utility.verify_payment_signature(
            {
                "razorpay_order_id": razorpay_order_id,
                "razorpay_payment_id": razorpay_payment_id,
                "razorpay_signature": razorpay_signature,
            }
        )
    except Exception:
        # Mark payment as Failed if signature verification fails; never mark Paid
        conn.execute(
            """
            UPDATE payments
            SET payment_status = 'Failed',
                transaction_reference = ?,
                payment_date = ?
            WHERE id = ?
            """,
            (razorpay_payment_id or razorpay_order_id, now_str, pay_row["id"]),
        )
        conn.execute(
            "UPDATE appointments SET payment_status = 'Failed' WHERE id = ?",
            (appt["id"],),
        )
        conn.commit()
        conn.close()
        return (
            jsonify(
                {
                    "status": "error",
                    "message": "Payment signature verification failed! Appointment was NOT marked as paid.",
                }
            ),
            400,
        )

    # Optionally resolve high-level method label (upi/card/netbanking) — never store card numbers/CVV/UPI PIN
    method_label = "Razorpay Online"
    try:
        rzp_payment = rzp_client.payment.fetch(razorpay_payment_id)
        raw_method = (rzp_payment.get("method") or "").strip().lower()
        method_map = {
            "upi": "Razorpay (UPI)",
            "card": "Razorpay (Card)",
            "netbanking": "Razorpay (NetBanking)",
            "wallet": "Razorpay (Wallet)",
        }
        method_label = method_map.get(raw_method, "Razorpay Online")
    except Exception:
        pass

    conn.execute(
        """
        UPDATE payments
        SET payment_status = 'Paid',
            payment_method = ?,
            transaction_reference = ?,
            razorpay_signature = ?,
            payment_date = ?
        WHERE id = ?
        """,
        (method_label, razorpay_payment_id, razorpay_signature, now_str, pay_row["id"]),
    )
    conn.execute(
        """
        UPDATE appointments
        SET payment_status = 'Paid',
            payment_method = ?,
            status = 'Confirmed'
        WHERE id = ?
        """,
        (method_label, appt["id"]),
    )
    conn.commit()
    conn.close()

    return jsonify(
        {
            "status": "success",
            "message": f"Payment verified! Transaction Reference: {razorpay_payment_id}",
            "payment_uid": pay_row["payment_uid"],
            "transaction_reference": razorpay_payment_id,
            "payment_method": method_label,
            "redirect_url": url_for("payment_page", appointment_uid=appointment_uid),
        }
    )


@app.route("/api/payment/failure", methods=["POST"])
def api_payment_failure():
    """Record a failed Razorpay checkout attempt without marking the appointment as paid."""
    payload = request.get_json(silent=True) or {}
    appointment_uid = str(payload.get("appointment_uid", "")).strip()
    razorpay_order_id = str(payload.get("razorpay_order_id", "")).strip()
    razorpay_payment_id = str(payload.get("razorpay_payment_id", "")).strip()
    reason = str(payload.get("reason", "Payment cancelled or declined.")).strip()

    if not appointment_uid:
        return jsonify({"status": "error", "message": "Missing appointment ID."}), 400

    conn = get_db_connection()
    appt = conn.execute(
        "SELECT * FROM appointments WHERE appointment_uid = ?", (appointment_uid,)
    ).fetchone()
    if not appt:
        conn.close()
        return jsonify({"status": "error", "message": "Appointment not found."}), 404

    if appt["payment_status"] != "Paid":
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        tx_ref = razorpay_payment_id or razorpay_order_id or f"FAIL-{appointment_uid}"
        conn.execute(
            "UPDATE appointments SET payment_status = 'Failed' WHERE id = ?",
            (appt["id"],),
        )
        pay_row = conn.execute(
            "SELECT id FROM payments WHERE appointment_id = ? ORDER BY id DESC LIMIT 1",
            (appt["id"],),
        ).fetchone()
        if pay_row:
            conn.execute(
                """
                UPDATE payments
                SET payment_status = 'Failed',
                    transaction_reference = ?,
                    payment_date = ?
                WHERE id = ?
                """,
                (tx_ref, now_str, pay_row["id"]),
            )
        conn.commit()

    conn.close()
    return jsonify({"status": "recorded", "message": reason})


@app.route("/contact", methods=["GET", "POST"])
def contact():
    """Handle contact form submission from the homepage and save to SQLite."""
    if request.method == "GET":
        return redirect(url_for("index") + "#contact")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    phone = request.form.get("phone", "").strip()
    subject = request.form.get("subject", "").strip()
    message = request.form.get("message", "").strip()

    errors = []
    if not name or len(name) < 2:
        errors.append("Please provide your full name.")
    if not is_valid_email(email):
        errors.append("Please provide a valid email address.")
    if phone and not is_valid_phone(phone):
        errors.append("Please provide a valid phone number.")
    if not subject or len(subject) < 3:
        errors.append("Please enter a subject.")
    if not message or len(message) < 10:
        errors.append("Please write a message of at least 10 characters.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("index") + "#contact")

    conn = get_db_connection()
    conn.execute(
        """
        INSERT INTO contact_messages (name, email, phone, subject, message, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (name, email, phone, subject, message, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    # Seed sample payment records for existing demo appointments if payments table is empty
    payment_count = cursor.execute("SELECT COUNT(*) FROM payments").fetchone()[0]
    if payment_count == 0:
        demo_appts = cursor.execute(
            "SELECT * FROM appointments WHERE appointment_uid IN ('APT-20260001', 'APT-20260002')"
        ).fetchall()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for row in demo_appts:
            if row["appointment_uid"] == "APT-20260001":
                cursor.execute(
                    "UPDATE appointments SET payment_method = 'Razorpay Online', payment_status = 'Paid' WHERE id = ?",
                    (row["id"],),
                )
                cursor.execute(
                    """
                    INSERT INTO payments (
                        payment_uid, appointment_id, appointment_uid, patient_id, patient_name,
                        amount, payment_method, transaction_reference, razorpay_order_id,
                        razorpay_signature, payment_status, payment_date
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "PAY-20260001",
                        row["id"],
                        row["appointment_uid"],
                        row["user_id"],
                        row["patient_name"],
                        row["amount"] or 65,
                        "Razorpay (UPI)",
                        "pay_demo_20260001",
                        "order_demo_20260001",
                        "",
                        "Paid",
                        now_str,
                    ),
                )
            elif row["appointment_uid"] == "APT-20260002":
                cursor.execute(
                    """
                    INSERT INTO payments (
                        payment_uid, appointment_id, appointment_uid, patient_id, patient_name,
                        amount, payment_method, transaction_reference, razorpay_order_id,
                        razorpay_signature, payment_status, payment_date
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "PAY-20260002",
                        row["id"],
                        row["appointment_uid"],
                        row["user_id"],
                        row["patient_name"],
                        row["amount"] or 120,
                        "Pay at Hospital",
                        "HOSP-APT-20260002",
                        "",
                        "",
                        "Pending",
                        now_str,
                    ),
                )

    conn.commit()
    conn.close()

    flash("Thank you for contacting CarePulse Hospital! Our support team will respond shortly.", "success")
    return redirect(url_for("index") + "#contact")


# ---------------------------------------------------------------------------
# Authentication & Patient Dashboard Routes
# ---------------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    """Patient registration page with secure password hashing."""
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    form_data = {"full_name": "", "email": "", "phone": "", "age": "", "gender": ""}

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        age_raw = request.form.get("age", "").strip()
        gender = request.form.get("gender", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        form_data = {
            "full_name": full_name,
            "email": email,
            "phone": phone,
            "age": age_raw,
            "gender": gender,
        }

        errors = []
        if not full_name or len(full_name) < 2:
            errors.append("Full name must be at least 2 characters.")
        if not is_valid_email(email):
            errors.append("Please enter a valid email address.")
        if not is_valid_phone(phone):
            errors.append("Please enter a valid phone number.")
        try:
            age = int(age_raw)
            if age < 1 or age > 120:
                errors.append("Age must be between 1 and 120.")
        except ValueError:
            age = None
            errors.append("Please enter a valid numeric age.")
        if gender not in ("Male", "Female", "Other"):
            errors.append("Please select your gender.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")

        conn = get_db_connection()
        if not errors:
            existing_user = conn.execute(
                "SELECT id FROM users WHERE LOWER(email) = LOWER(?)", (email,)
            ).fetchone()
            if existing_user:
                errors.append("An account with this email already exists. Please log in instead.")

        if errors:
            conn.close()
            for err in errors:
                flash(err, "danger")
        else:
            password_hash = generate_password_hash(password)
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor = conn.execute(
                """
                INSERT INTO users (full_name, email, phone, age, gender, password_hash, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (full_name, email, phone, age, gender, password_hash, now_str),
            )
            new_user_id = cursor.lastrowid

            # Attach any earlier guest bookings made with the same email to this account
            conn.execute(
                "UPDATE appointments SET user_id = ? WHERE LOWER(email) = LOWER(?) AND user_id IS NULL",
                (new_user_id, email),
            )
            conn.commit()
            conn.close()

            session["user_id"] = new_user_id
            flash("Account created successfully! Welcome to your Patient Dashboard.", "success")
            return redirect(url_for("dashboard"))

    return render_template("register.html", form_data=form_data)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Patient login page verifying hashed credentials."""
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    email_input = ""
    if request.method == "POST":
        email_input = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email_input or not password:
            flash("Please enter both your email and password.", "danger")
        else:
            conn = get_db_connection()
            user = conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = LOWER(?)", (email_input,)
            ).fetchone()

            if user and check_password_hash(user["password_hash"], password):
                # Link any guest appointments booked under this email
                conn.execute(
                    "UPDATE appointments SET user_id = ? WHERE LOWER(email) = LOWER(?) AND user_id IS NULL",
                    (user["id"], email_input),
                )
                conn.commit()
                conn.close()

                session["user_id"] = user["id"]
                flash(f"Welcome back, {user['full_name']}!", "success")
                next_url = request.args.get("next")
                return redirect(next_url or url_for("dashboard"))

            conn.close()
            flash("Invalid email or password. Please try again.", "danger")

    return render_template("login.html", email_input=email_input)


@app.route("/logout")
def logout():
    """Log out the current patient and clear session."""
    session.pop("user_id", None)
    flash("You have been logged out safely.", "info")
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required
def dashboard():
    """Patient dashboard showing appointments, statuses, and disease prediction history."""
    user = get_current_user()
    conn = get_db_connection()

    appointments = conn.execute(
        """
        SELECT a.*, d.name AS doctor_name, d.specialty AS doctor_specialty,
               d.consultation_fee, d.image_filename
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.id
        WHERE a.user_id = ?
        ORDER BY a.appointment_date DESC, a.id DESC
        """,
        (user["id"],),
    ).fetchall()

    raw_predictions = conn.execute(
        """
        SELECT * FROM predictions
        WHERE user_id = ?
        ORDER BY id DESC
        """,
        (user["id"],),
    ).fetchall()

    payments = conn.execute(
        """
        SELECT p.*, d.name AS doctor_name, d.specialty AS doctor_specialty,
               a.appointment_date, a.time_slot
        FROM payments p
        JOIN appointments a ON p.appointment_id = a.id
        JOIN doctors d ON a.doctor_id = d.id
        WHERE p.patient_id = ? OR a.user_id = ?
        ORDER BY p.id DESC
        """,
        (user["id"], user["id"]),
    ).fetchall()
    conn.close()

    predictions = []
    for row in raw_predictions:
        item = dict(row)
        try:
            item["symptoms_list"] = json.loads(item["symptoms"])
        except (TypeError, json.JSONDecodeError):
            item["symptoms_list"] = []
        try:
            item["precautions_list"] = json.loads(item["precautions"])
        except (TypeError, json.JSONDecodeError):
            item["precautions_list"] = []
        predictions.append(item)

    status_counts = {
        "total": len(appointments),
        "confirmed": sum(1 for a in appointments if a["status"] == "Confirmed"),
        "pending": sum(1 for a in appointments if a["status"] == "Pending"),
        "cancelled": sum(1 for a in appointments if a["status"] == "Cancelled"),
        "paid_total": sum(p["amount"] for p in payments if p["payment_status"] == "Paid"),
    }

    return render_template(
        "dashboard.html",
        user=user,
        appointments=appointments,
        predictions=predictions,
        payments=payments,
        status_counts=status_counts,
    )


@app.route("/appointment/<appointment_uid>/status", methods=["POST"])
@login_required
def update_appointment_status(appointment_uid):
    """Allow logged-in patient to confirm or cancel their own appointment."""
    new_status = request.form.get("status", "").strip()
    if new_status not in ("Confirmed", "Cancelled"):
        flash("Invalid status update requested.", "danger")
        return redirect(url_for("dashboard"))

    user_id = session["user_id"]
    conn = get_db_connection()
    appt = conn.execute(
        "SELECT * FROM appointments WHERE appointment_uid = ? AND user_id = ?",
        (appointment_uid, user_id),
    ).fetchone()

    if not appt:
        conn.close()
        flash("Appointment record not found.", "danger")
        return redirect(url_for("dashboard"))

    if appt["status"] == "Cancelled":
        conn.close()
        flash("Cancelled appointments cannot be modified. Please book a new slot.", "warning")
        return redirect(url_for("dashboard"))

    conn.execute(
        "UPDATE appointments SET status = ? WHERE id = ?",
        (new_status, appt["id"]),
    )
    conn.commit()
    conn.close()

    flash(f"Appointment {appointment_uid} marked as {new_status}.", "success")
    return redirect(url_for("dashboard"))


# ---------------------------------------------------------------------------
# Initialize Database on Startup
# ---------------------------------------------------------------------------
init_db()

if __name__ == "__main__":
    # Run Flask development server (debug=True is convenient for local student testing)
    app.run(host="127.0.0.1", port=5000, debug=True)
