# AI-Based Disease Prediction & Doctor Appointment Booking System (CarePulse Hospital)

A complete, responsive, light-themed hospital web application built with **HTML5, CSS3, Bootstrap 5, JavaScript, Python Flask, and SQLite**.

---

## Features

1. **Hospital Landing Page (`/`)**
   - Clean light medical theme (Soft Medical Blue, Light Sky Blue, Pure White, Mint Green).
   - Responsive navbar (`Home`, `About`, `Services`, `Doctors`, `Disease Prediction`, `Appointment`, `Contact`) and patient login/dashboard actions.
   - Hero section, live hospital statistics, About section, Clinical Services, Featured Doctors, Why Choose Us, Patient Testimonials, Contact form, and light-themed hospital footer.

2. **AI-Based Disease Prediction Module (`/predict`)**
   - Patient name, age, gender, and interactive checkbox selection for key symptoms (`Fever`, `Headache`, `Cough`, `Fatigue`, `Vomiting`, `Chest Pain`, `Stomach Pain`, `Body Pain`, `Breathing Difficulty`).
   - **Demonstration Engine Notice:** Uses a documented, weighted rule-based symptom matching algorithm in `app.py` (`run_demo_disease_prediction`) for educational demonstration only — **not** a clinically validated diagnostic model.
   - Displays possible condition, demonstration match score, description, precautions, recommended doctor specialty, a prominent medical disclaimer, and a direct **Book Appointment** button that pre-fills the booking form.
   - Saves prediction records in SQLite (`predictions` table).

3. **Doctor Appointment Booking Module (`/appointment`)**
   - Captures patient details, department, doctor, appointment date, available time slot, and health problem description.
   - Dynamically filters doctors by department and checks booked slots in real time via `/api/booked-slots`.
   - Generates a unique Appointment ID (e.g., `APT-20261217-XXXX`).
   - Strictly prevents duplicate bookings for the same doctor, date, and time slot (both in application logic and via a partial unique SQLite index).

4. **Doctor Directory (`/doctors`)**
   - Displays 6 sample specialist doctors across Cardiology, Pulmonology, General Medicine, Gastroenterology, Neurology, and Family Medicine with photos, qualifications, experience, consultation fees, available days, and specialty search/filtering.

5. **Patient Authentication & Dashboard (`/register`, `/login`, `/dashboard`)**
   - Secure password hashing via `werkzeug.security`.
   - Parameterized SQLite queries throughout.
   - Patient Dashboard displays profile details, appointment history with statuses (`Pending`, `Confirmed`, `Cancelled`), status actions (`Confirm` / `Cancel`), and past disease predictions.

---

## Project Structure

```text
healthcare/
├── app.py                   # Main Flask app, routes, SQLite setup & demo prediction engine
├── database.db              # SQLite database (auto-created & seeded on first run)
├── requirements.txt         # Python dependencies
├── README.md                # Setup & usage documentation
├── templates/
│   ├── base.html            # Shared navbar, flash alerts, footer
│   ├── index.html           # Hospital homepage + contact form
│   ├── doctors.html         # Doctor profiles & specialty search
│   ├── predict.html         # Disease prediction module
│   ├── appointment.html     # Appointment booking & confirmation
│   ├── login.html           # Patient login
│   ├── register.html        # Patient registration
│   └── dashboard.html       # Patient dashboard & history
└── static/
    ├── css/style.css        # Light medical theme stylesheet
    ├── js/main.js           # Client validation, doctor/slot filtering, UI helpers
    └── images/              # Hospital logo, hero & clinic graphics, doctor portraits
```

---

## How to Install and Run in VS Code on Windows 11

1. **Open the Project Folder in VS Code**
   - Launch **Visual Studio Code**.
   - Click **File > Open Folder...** and select the `healthcare` folder.

2. **Open a Terminal in VS Code**
   - Press ``Ctrl + ` `` (or go to **Terminal > New Terminal**).
   - Ensure PowerShell or Command Prompt opens inside the `healthcare` folder.

3. **Create and Activate a Virtual Environment (Recommended)**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
   *(If PowerShell blocks script execution, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first, or use Command Prompt with `venv\Scripts\activate.bat`.)*

4. **Install Required Dependencies**
   ```powershell
   pip install -r requirements.txt
   ```

5. **Run the Flask Application**
   ```powershell
   python app.py
   ```
   - `database.db` will be automatically initialized and populated with 6 sample doctors and a demo patient account on startup.

6. **Open in Your Web Browser**
   - Visit: `http://127.0.0.1:5000`

---

## Demo Patient Credentials

You can register a new patient account or log in immediately using the pre-seeded demo account:
- **Email:** `patient@carepulse.com`
- **Password:** `Patient@123`
