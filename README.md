# ⚡ SmartMeter AI
### Intelligent Electricity Consumption Monitoring, Analytics & Prediction

SmartMeter AI is an intelligent electricity management platform built with **Python, FastAPI, Machine Learning, and IoT simulation**.

The system analyzes electricity consumption patterns, predicts future demand, detects abnormal usage, evaluates energy efficiency, and provides personalized insights to help consumers optimize their electricity consumption.

It combines data analytics, predictive machine learning, real-time monitoring, and billing management in one application.

---

## 🚀 Key Features

### 📊 Consumption Analytics
- Historical electricity consumption tracking.
- Monthly and seasonal consumption analysis.
- Comparison with previous consumption periods.
- Benchmarking against similar consumers.
- Daily electricity load profile visualization.

### 🤖 Machine Learning
- Electricity consumption forecasting using HistGradientBoostingRegressor.
- Consumer classification based on consumption behavior.
- K-Means clustering for consumption profile analysis.
- Isolation Forest for anomaly detection.
- Forecast prediction intervals.
- Model evaluation and backtesting.

### ⚡ Smart Meter & IoT Simulation
- Simulated smart electricity meters.
- Hourly consumption data ingestion through REST APIs.
- Real-time monitoring using WebSockets.
- Meter connection status tracking.
- Automatic abnormal consumption alerts.
- Device-specific authentication keys.

### 🏆 Energy Efficiency & Incentives
- Consumption efficiency scoring.
- Comparison with historical consumption.
- Peak-hour consumption analysis.
- Personalized energy-saving recommendations.
- Incentive calculation based on estimated savings.

### 💳 Billing & Account Management
- User registration and authentication.
- Customer and administrator roles.
- Multiple meter management.
- Automated invoice generation.
- PDF electricity bills.
- Simulated payment gateway.
- Payment history.
- Fault reporting and service information.

---

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Backend | Python, FastAPI |
| Machine Learning | Scikit-learn |
| Data Processing | NumPy, Pandas |
| Database | SQLite |
| Real-time Communication | WebSockets |
| Frontend | HTML, CSS, JavaScript |
| Data Visualization | Chart.js |
| PDF Generation | ReportLab |
| Testing | Pytest |
| HTTP Client | HTTPX |

---

## 🏗️ Project Architecture

The application follows a modular architecture that separates API handling, business logic, machine learning, database operations, and frontend functionality.

```text
SmartMeter AI
│
├── app/
│   ├── main.py          # FastAPI application and API routes
│   ├── auth.py          # Authentication and authorization
│   ├── config.py        # Tariff and consumption settings
│   ├── data.py          # Synthetic data generation
│   ├── db.py            # SQLite database operations
│   ├── ai.py            # Machine learning and scoring
│   ├── analytics.py     # Analytics and recommendations
│   ├── billing.py       # Invoices and payment simulation
│   ├── live.py           # Real-time monitoring and WebSockets
│   └── billid.py        # Electricity bill ID validation
│
├── static/
│   ├── index.html
│   ├── gateway.html
│   ├── app.js
│   ├── gateway.js
│   ├── style.css
│   ├── fonts/
│   └── vendor/
│
├── tests/
│   └── test_core.py
│
├── simulator.py         # Smart meter simulator
├── evaluate.py          # ML evaluation and backtesting
├── manage.py            # Account and meter management CLI
├── requirements.txt
├── results.json
├── .gitignore
└── README.md
```

---

## 🧠 Machine Learning Methodology

SmartMeter AI uses multiple machine learning and statistical techniques to understand electricity consumption behavior.

| Component | Algorithm / Method | Purpose |
|---|---|---|
| Forecasting | HistGradientBoostingRegressor | Predict future electricity consumption |
| Clustering | K-Means | Identify consumption patterns |
| Anomaly Detection | Isolation Forest | Detect unusual consumption behavior |
| Efficiency Scoring | Weighted rule-based scoring | Evaluate consumer efficiency |
| Anomaly Alerts | Statistical threshold | Identify significant deviations |

### Consumption Forecasting

The forecasting model uses historical consumption and contextual features, including:

- Previous monthly consumption.
- Same-month previous-year consumption.
- Seasonal information.
- Geographic region.
- Consumer category.

The model predicts the relative change in consumption compared with the corresponding month of the previous year.

### Consumption Scoring

Consumers receive an efficiency score between 0 and 100.

The scoring system considers four weighted criteria:

| Criterion | Weight |
|---|---:|
| Consumption pattern compliance | 40% |
| Improvement over previous consumption | 25% |
| Peak-hour consumption management | 20% |
| Comparison with similar consumers | 15% |

### Anomaly Detection

The system compares actual consumption against an adjusted historical baseline.

It also implements Isolation Forest to identify unusual consumption patterns.

---

## 📈 Dataset

The current project uses synthetically generated electricity consumption data.

The dataset includes:

- 900 simulated consumers.
- 36 months of historical consumption.
- 32,400 monthly consumption records.
- Multiple geographic regions.
- Residential, commercial, and agricultural consumer categories.
- Simulated hourly consumption profiles.

**Important:** The dataset is synthetic and is intended for development, demonstration, and model evaluation. It does not represent actual utility-company customer records.

---

## ⚙️ Installation & Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/smartmeter-ai.git
cd smartmeter-ai
```

### 2. Create a virtual environment

Windows:

```bash
python -m venv .venv
.venv\Scripts\activate
```

Linux / macOS:

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Initialize demo accounts

```bash
python manage.py demo
```

This command creates a demo administrator and customer account, generates random passwords, and prints the credentials in the terminal.

Keep these credentials private.

### 5. Run the application

```bash
uvicorn app.main:app --reload
```

Open the application:

**http://127.0.0.1:8000**

Interactive API documentation:

**http://127.0.0.1:8000/docs**

Run a single application process. The live monitoring hub maintains connection and demo state in memory, so multiple workers are not supported by the current implementation.

---

## 📡 Smart Meter Simulation

The project includes a simulator that behaves like a physical electricity meter.

First, generate the meter's device key:

```bash
python manage.py key 1000000010026
```

Then, in another terminal, run:

```bash
python simulator.py 1000000010026 YOUR_METER_KEY
```

The simulator sends hourly consumption readings to the backend through the IoT API.

The backend processes incoming readings, checks for abnormal consumption, stores recent measurements, and broadcasts updates to connected dashboards using WebSockets.

---

## 🧪 Testing & Evaluation

Run the automated tests:

```bash
python -m pytest -q
```

Run the machine learning evaluation:

```bash
python evaluate.py
```

The evaluation script examines:

- Consumer classification.
- Scoring weight sensitivity.
- Forecasting performance.
- Baseline forecasting comparisons.
- Clustering quality.
- Anomaly detection precision, recall, and F1-score.
- Incentive policy behavior.
- Rolling-origin forecasting backtests.
- Prediction interval coverage.

Evaluation results are saved to `results.json`.

---

## 🔐 Security Considerations

The application includes several security mechanisms:

- Password hashing.
- Session-based authentication.
- Role-based access control.
- Meter ownership verification.
- Device-specific meter keys.
- HTTP security headers.
- Request origin validation.
- Protected customer and administrator endpoints.

For production deployment, additional security configuration is required, including HTTPS, secure secret management, password recovery, and real-world identity verification.

---

## ⚠️ Current Limitations

This project is currently a prototype and demonstration platform.

- Electricity consumption data is synthetically generated.
- Smart meter readings are simulated rather than collected from physical hardware.
- Electricity tariffs are simplified assumptions and have not been verified against official electricity regulations.
- The payment gateway is simulated; no real financial transactions occur.
- Outage and service information is demonstrative.
- SQLite is used as the current database.
- Live monitoring state is maintained in application memory.

These limitations should be addressed before real-world deployment.

---

## 🗺️ Future Development

Potential improvements include:

- [ ] Integration with physical smart meters.
- [ ] PostgreSQL database support.
- [ ] Database migrations using Alembic.
- [ ] Advanced forecasting models.
- [ ] More comprehensive anomaly detection.
- [ ] Real-time utility monitoring.
- [ ] Advanced administrator analytics.
- [ ] Verified electricity tariff integration.
- [ ] Production payment gateway integration.
- [ ] Docker-based deployment.
- [ ] CI/CD automation with GitHub Actions.

---

## 👨‍💻 Author
tahouni.
Developed as a software engineering and machine learning project focused on intelligent energy management, predictive analytics, and IoT-based electricity monitoring.

---

## 📄 License

MIT LICENSE
