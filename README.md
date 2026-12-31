README-SmartMeter
Smart Meter --- Intelligent Electricity Monitoring Platform

A software prototype for smart electricity metering, consumption
analytics, live monitoring, and energy-management services. The project
combines a FastAPI backend, SQLite storage, a Persian RTL web interface,
machine-learning-based analytics, and a simulated meter that streams
readings to the application.

Project scope: This is an academic software prototype. It does not
connect to a physical electricity meter or a utility company's
production systems. Historical analytics are evaluated using synthetic
data, and the payment and outage features are demonstrative.

Table of Contents

- Highlights
- Technology Stack
- Architecture
- Requirements
- Installation
- Run the Application
- Create Demo Accounts
- Live Meter Simulation
- Main Features
- API Overview
- Data and Units
- Tests and Evaluation
- Project Structure
- Configuration
- Security and Production
  Limitations
- License and Third-Party Assets

Highlights

User experience and interface

- Redesigned customer and administrator dashboards.
- Responsive layouts for desktop, tablet, and mobile screens.
- Persian language support, right-to-left (RTL) layout, and Vazirmatn
  typography.
- Dark mode, light mode, and system-preference mode.
- Saved theme preference using browser localStorage.
- Charts that adapt their colors to the active theme.

Live monitoring

- WebSocket-based delivery of new meter readings.
- Live connection status and last-reading timestamp.
- Automatic client reconnection handling.
- Recent-reading visualization and a graphical reading indicator.
- Demo controls to start and stop the built-in meter simulator.
- Server-side anomaly flagging for unusually high readings.

Consumption heatmaps

- 24-hour heatmap for a selected date.
- Weekly view with one row per day and 24 hourly slots.
- Previous/next day navigation and a shortcut to the current day.
- Hourly details, daily totals, averages, and peak/low-hour
  indicators.
- Missing readings remain empty; the application does not fabricate
  historical hourly measurements.

Analytics and energy services

- Consumption history and forecasting.
- Consumption score and explanatory score components.
- Load-profile analysis and anomaly indicators.
- Consumption-reduction simulation and reward estimates.
- Invoice history, downloadable invoice PDFs, and a demonstrative
  payment flow.
- Fault reporting and sample outage information.
- Role-based administrator overview, subscriber search, and fault
  management.

Technology Stack

Layer                     Technologies

Backend                   Python, FastAPI, Pydantic
Database                  SQLite
Data processing           NumPy, pandas
Machine learning          scikit-learn
Frontend                  HTML, CSS, Vanilla JavaScript
Charts                    Chart.js
Real-time communication   WebSocket
HTTP meter simulator      httpx
Testing                   pytest
PDF generation            ReportLab
Persian text rendering    arabic-reshaper, python-bidi
Typography                Vazirmatn

The application uses the existing Python/FastAPI architecture; no
frontend framework or separate Node.js build step is required.

Architecture

The application is organized into five main parts:

1. Web frontend --- serves the dashboards and interactive pages
   from static/.
2. FastAPI service --- handles authentication, authorization, meter
   data, analytics, invoices, faults, and administrative operations.
3. SQLite database --- stores users, sessions, meter ownership,
   invoices, payments, fault reports, and live readings.
4. Analytics modules --- calculate consumption scores, forecasts,
   load-profile analysis, and anomaly indicators.
5. Meter simulator / IoT interface --- sends readings to the
   backend; the backend stores each reading and broadcasts it to
   connected WebSocket clients.

The live-reading hub and demo tasks are held in application memory. For
this reason, run the prototype as one Uvicorn process without multiple
workers.

Requirements

- Python 3.10 or newer is recommended.
- pip
- A modern web browser

Installation

Open a terminal in the project root --- the directory containing
manage.py and requirements.txt.

Windows (PowerShell)

py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt

If PowerShell blocks activation, use Command Prompt:

.venv\Scripts\activate.bat

macOS / Linux

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt

Run the Application

Initialize the database and create demo users:

python manage.py demo

The command prints randomly generated passwords for the demo
administrator and customer accounts. Save those credentials; they are
not fixed and should not be assumed to be the same on another
installation.

Start the API and web application:

uvicorn app.main:app --host 127.0.0.1 --port 8000

Open the application:

- Web interface: http://127.0.0.1:8000
- FastAPI interactive API documentation: http://127.0.0.1:8000/docs

Keep the server terminal running while using the application. Do not add
--workers when running the prototype because live connections and
simulator tasks are managed in process memory.

Create Demo Accounts

The demo command creates:

- An administrator account with the username admin.
- A customer account with the username zahra.
- Two sample meters associated with the customer account.

Passwords are generated randomly and printed in the terminal. Use the
generated passwords to sign in.

To create another administrator:

python manage.py admin <username>

The command prompts for a password. Usernames must contain 3--30
lowercase English letters, digits, periods, or underscores. Passwords
must be 8--128 characters.

Live Meter Simulation

There are two ways to generate live readings.

Option A --- Built-in demo

1. Sign in as a customer.
2. Open the Live Monitoring page.
3. Select a meter.
4. Use the page's demo start/stop controls.

The built-in demo sends sample readings at short intervals to
demonstrate the live interface. It is a simulator, not a physical meter.

Option B --- Standalone simulator

Retrieve the device key for a meter:

python manage.py key <bill_id>

Then, in a second terminal with the same Python environment active, run:

python simulator.py <bill_id> <meter_key>

The standalone simulator sends a sequence of sample readings to the IoT
endpoint. Stop it with Ctrl+C.

The simulator communicates with:

POST /api/iot/{bill_id}

It authenticates using the X-Meter-Key request header. A normal
customer session cookie is not used for this device-to-server request.

Main Features

Customer dashboard

Displays the selected meter's consumption information, score,
consumption category, historical data, forecast, and relevant service
information.

Live Monitoring

The browser connects to the meter-specific WebSocket endpoint:

/ws/meters/{bill_id}

When a valid reading is received by the backend, it is stored in SQLite
and broadcast to connected clients. The interface displays the reading
and connection state.

24-hour and weekly heatmaps

The hourly API returns recorded meter readings for the selected calendar
date and the surrounding seven-day period:

GET /api/meters/{bill_id}/hourly?day=YYYY-MM-DD

The response includes 24 hourly positions for the selected day, the
recorded-hour count, available-reading total and average, peak and low
hours, and weekly data.

Important: An empty hourly slot means no reading was recorded for
that hour. It does not mean that consumption was zero. The heatmap does
not derive missing hourly history from a typical daily profile.

Analytics

The analytics area provides historical comparisons, consumption
patterns, forecasts, and anomaly-related information. The forecasting
and other machine-learning results are based on the project's generated
dataset and configured assumptions.

Billing and services

The prototype includes invoice information, PDF generation, a
demonstrative payment flow, fault-report submission, and sample outage
information. These features are not connected to a real payment provider
or a live utility outage feed.

Administrator dashboard

Administrator-only endpoints provide system-level summaries, subscriber
search, fault-report review, and fault closure. Customer accounts cannot
access these administrator operations.

API Overview

The main application routes are listed below. All meter-specific
customer routes require an authenticated session and access to the
requested meter. Administrator routes require an administrator role.

Method                  Endpoint                               Purpose

POST                  /api/auth/register                   Register a customer
account

POST                  /api/auth/login                      Sign in

POST                  /api/auth/logout                     Sign out

GET                   /api/me                              Get current account and
linked meters

POST                  /api/me/meters                       Link a meter using its
activation code

DELETE                /api/me/meters/{bill_id}             Unlink a meter

GET                   /api/meters/{bill_id}/dashboard      Dashboard data

GET                   /api/meters/{bill_id}/analytics      Consumption analytics

GET                   /api/meters/{bill_id}/simulate       Consumption-reduction
simulation

GET                   /api/meters/{bill_id}/invoices       Invoice history

GET                   /api/meters/{bill_id}/payments       Payment history

GET                   /api/invoices/{invoice_id}/pdf       Download invoice PDF

POST                  /api/invoices/{invoice_id}/pay       Start demonstrative
payment

POST                  /api/meters/{bill_id}/faults         Submit a fault report

GET                   /api/meters/{bill_id}/service        Fault and sample outage
information

POST                  /api/iot/{bill_id}                   Receive a meter reading
using a device key

GET                   /api/meters/{bill_id}/live           Get live status and
recent readings

GET                   /api/meters/{bill_id}/hourly         Get recorded hourly and
weekly readings

POST                  /api/meters/{bill_id}/demo           Start built-in meter
demo

DELETE                /api/meters/{bill_id}/demo           Stop built-in meter
demo

WS                    /ws/meters/{bill_id}                 Stream live readings

GET                   /api/admin/overview                  Administrator overview

GET                   /api/admin/subscribers               Search subscribers

GET                   /api/admin/faults                    List fault reports

POST                  /api/admin/faults/{fault_id}/close   Close a fault report

For request and response schemas, use the interactive documentation at
/docs while the server is running.

Data and Units

The project uses two distinct kinds of data:

- Synthetic historical dataset: generated for development and
  evaluation of consumption scoring, forecasting, clustering, and
  anomaly-detection logic.
- Recorded live readings: readings submitted by the built-in demo
  or the standalone simulator and stored in the SQLite live table.

Do not treat the synthetic historical dataset as actual customer meter
measurements.

The live ingestion payload contains:

- hour: reported hour of day, from 0 to 23.
- kwh: energy recorded for that reading, constrained to a
  non-negative value.

kWh and kW are not interchangeable. The current meter payload
represents energy (kWh) for a reading. It does not provide a
separately measured instantaneous power value in kW. The interface
should not label this field as live power.

Tests and Evaluation

Run the automated test suite:

python -m pytest -q

Run the evaluation script used to generate the project's analytical
results:

python evaluate.py

The evaluation script writes its results to results.json.

Run tests from the project root with the virtual environment activated.
A successful test run should be reported using the actual output from
the environment in which the project is being evaluated.

Project Structure

smartmeter/
├── app/
│   ├── __init__.py
│   ├── main.py          # FastAPI application and API routes
│   ├── auth.py          # Accounts, sessions, roles, and meter access
│   ├── config.py        # Tariff and consumption-pattern assumptions
│   ├── db.py            # SQLite schema and database helpers
│   ├── data.py          # Synthetic dataset generation
│   ├── billid.py        # Bill identifier validation
│   ├── ai.py            # Scoring, forecasting, and anomaly logic
│   ├── analytics.py     # Additional analytics and forecast intervals
│   ├── billing.py       # Invoice and reward calculations
│   └── live.py          # Live-reading hub and demo meter
├── static/
│   ├── index.html       # Main application shell
│   ├── app.js           # Frontend behavior
│   ├── style.css        # Themes, layout, and responsive styles
│   ├── gateway.html     # Demonstrative payment page
│   ├── gateway.js
│   ├── fonts/           # Vazirmatn font files
│   └── vendor/          # Vendored Chart.js and license
├── tests/
│   └── test_core.py
├── simulator.py         # Standalone HTTP meter simulator
├── manage.py            # Demo/admin/device-key management commands
├── evaluate.py          # Analytical evaluation script
├── results.json         # Saved evaluation results
└── requirements.txt

The SQLite database is created automatically on first startup. By
default, it is stored as smartmeter.db in the project root.

Configuration

Database location

By default, the database is stored in the project root. To use another
path, set SMARTMETER_DB before starting the application.

PowerShell:

$env:SMARTMETER_DB = "D:\data\smartmeter.db"
uvicorn app.main:app

macOS / Linux:

export SMARTMETER_DB=/path/to/smartmeter.db
uvicorn app.main:app

HTTPS cookie setting

For an HTTPS deployment, set:

SMARTMETER_HTTPS=1

This enables the Secure attribute on the session cookie. It does
not configure TLS by itself; HTTPS must be configured at the web
server or reverse proxy.

Security and Production Limitations

This project is intended for demonstration and academic evaluation.
Before any real-world deployment, the following work is required:

- Deploy behind HTTPS and configure a production-grade reverse proxy.
- Replace demo activation-code handling with a verified
  customer-ownership process.
- Integrate a real, compliant payment provider if real payments are
  required.
- Review authentication, session management, rate limiting, logging,
  and secret management for production use.
- Use a production database and a deployment architecture designed for
  concurrent workers and persistent real-time messaging.
- Connect to certified metering hardware and validate measurement
  accuracy.
- Verify tariff values and billing rules against current official
  regulations.
- Use real, anonymized meter data and field studies before making
  claims about real-world model performance or energy savings.
- Conduct usability and accessibility testing with representative
  users.

The current live hub and login-failure tracking use in-memory state and
are designed for a single application process. The demo payment and
outage information are not live integrations.

License and Third-Party Assets

- Chart.js is included in static/vendor/; see
  static/vendor/chart.LICENSE.md for its license.
- Vazirmatn font files are included in static/fonts/; consult the
  font's accompanying license terms (SIL Open Font License) before
  redistribution.
- Add an explicit project license if you intend to publish or
  redistribute the project.