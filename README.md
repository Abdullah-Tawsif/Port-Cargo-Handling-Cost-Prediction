# PortCargo Estimator — ML-Based Port Cargo Handling Cost Prediction

An AI-powered port operations and cost estimation platform designed to predict cargo handling expenses using machine learning. The system combines operational data, cost prediction, employee management and administrative review workflows to support more structured and data-driven port handling operations.

PortCargo Estimator aims to simplify the cost estimation process by transforming cargo and operational parameters into estimated handling costs, while providing a centralized platform for managing submissions, reviewing estimates and generating reports.



<img width="800" height="433" alt="PortCargogif" src="https://github.com/user-attachments/assets/336634d2-cc20-4a74-b8b3-5c79bad8472c" />


## PortCargo Estimator — Application Overview

A preview of the PortCargo Estimator platform.
(I will add later on)
### 1. Main Dashboard
<!-- Add screenshot: assets/images/dashboard.png -->

### 2. Cargo Cost Estimation
<!-- Add screenshot: assets/images/cost-estimation.png -->

### 3. Employee Dashboard
<!-- Add screenshot: assets/images/employee-dashboard.png -->

### 4. Estimate History and Reports
<!-- Add screenshot: assets/images/estimate-history.png -->

### 5. COO / Admin Dashboard
<!-- Add screenshot: assets/images/admin-dashboard.png -->

### 6. Estimate Review and Management
<!-- Add screenshot: assets/images/estimate-review.png -->

| Resource | Link |
|---|---|
| Live Application | [PortCargo Estimator](https://port-cargo-handling-cost-prediction.vercel.app/) |
| Source Code | [GitHub Repository](https://github.com/Abdullah-Tawsif/Port-Cargo-Handling-Cost-Prediction) |
| Deployment | Vercel |
| Database | PostgreSQL |

---

## Project Objectives

The project focuses on addressing several operational challenges associated with cargo handling cost estimation:

- Reduce dependence on manual cost estimation.
- Introduce machine learning into port handling cost prediction.
- Consider cargo characteristics and operational requirements when estimating expenses.
- Improve transparency through structured estimate records.
- Establish an employee-to-management review workflow.
- Generate downloadable cost estimation reports.
- Support data-driven operational and administrative decisions.

## Core Features

### 1. Machine Learning-Based Cost Prediction

The platform uses a supervised machine learning regression pipeline to estimate cargo handling costs based on operational and cargo-related input features.

Key capabilities:

- Cargo-specific cost estimation.
- Data preprocessing and feature validation.
- Automated categorical and numerical preprocessing.
- Comparison of multiple regression algorithms.
- Model evaluation using MAE, RMSE, and R².
- Saved model pipeline for application-level predictions.

### 2. Cargo and Operational Information

The estimation workflow accepts cargo and operational information to generate cost predictions.

The input structure considers:

- Cargo category and subtype.
- Cargo quantity and measurement units.
- Container-related information where applicable.
- Handling operation details.
- Labor requirements.
- Machinery and equipment requirements.
- Operational expenses and relevant cost factors.

### 3. Employee Management System

The platform provides a controlled employee access system.

- No public employee registration.
- Employee accounts are created by the authority.
- Role-based access for employees and administrators.
- Individual employee dashboards.
- Secure authentication and session management.
- Employee-specific estimate history.

### 4. Estimate Submission and Review Workflow

The system introduces an administrative review process.

**Employee workflow:**
1. Log in to the employee dashboard.
2. Enter cargo and operational information.
3. Generate a machine learning-based cost estimate.
4. Submit the estimate for administrative review.
5. Track the submission status.
6. Revise and resubmit estimates when corrections are requested.
7. Download PDF reports.

**COO / Administrator workflow:**
1. Access the administrative dashboard.
2. Monitor submitted estimates.
3. Review pending submissions.
4. Approve, reject or request corrections.
5. Provide review notes when rejecting or requesting corrections.
6. Monitor employee activity and estimation statistics.

### 5. Administrative Analytics

The COO dashboard provides an overview of organizational estimation activities, including:

- Total submitted estimates.
- Pending review statistics.
- Average estimated handling cost.
- Cargo-category cost summaries.
- Six-month submission trends.
- Employee activity.
- Pending review queue.

### 6. PDF Report Generation

The application supports downloadable PDF reports containing estimation information, including:

- Unique estimate ID.
- Cargo and operational details.
- Predicted total handling cost.
- Estimated per-unit cost.
- Submission information.
- Review status.

---

### Regression Algorithms

The current training pipeline compares the following algorithms:

| Algorithm | Purpose |
|---|---|
| Ridge Regression | Linear regression baseline with regularization |
| Extra Trees Regressor | Ensemble learning using randomized decision trees |
| Random Forest Regressor | Ensemble learning using multiple decision trees |

### Model Evaluation

The models are evaluated using a reproducible 80/20 train-test split.

| Metric | Description |
|---|---|
| MAE | Mean Absolute Error |
| RMSE | Root Mean Squared Error |
| R² | Coefficient of Determination |

The model with the lowest test-set MAE is selected, refitted using the complete processed dataset and saved as a reusable preprocessing and regression pipeline.


### Data Preprocessing

The preprocessing pipeline includes:

- Raw dataset validation.
- Removal of identifier-related features.
- Prevention of cost-component and disruption-related target leakage.
- Numerical feature imputation.
- Categorical feature imputation.
- Categorical encoding.
- Integrated preprocessing and regression.

All preprocessing operations are fitted within the machine learning pipeline to maintain consistency between training and application-level predictions.

### Model Training

To reproduce the training workflow:

```bash
python scripts/process_dataset.py
python scripts/train_model.py
```

The processed dataset and trained model are generated through the training pipeline.

Vercel also runs `scripts/build_pipeline.py` during deployment to prepare the model artifact.

---

## Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Backend Framework | FastAPI |
| Frontend | HTML, CSS, JavaScript, Jinja2 |
| Machine Learning | Scikit-learn |
| Data Processing | Pandas |
| Model Persistence | Joblib |
| Database | PostgreSQL / SQLite |
| ORM | SQLAlchemy |
| PDF Generation | ReportLab |
| Authentication | Session-based authentication |
| Deployment | Vercel |
| Version Control | Git & GitHub |

---

## Project Structure

```text
Port-Cargo-Handling-Cost-Prediction/
│
├── artifacts/
│   └── cargo_cost_model.joblib
│
├── dataset/
│   └── Dataset files
│
├── scripts/
│   ├── process_dataset.py
│   ├── train_model.py
│   └── build_pipeline.py
│
├── static/
│   ├── CSS files
│   ├── JavaScript files
│   └── Static assets
│
├── templates/
│   └── HTML templates
│
├── tests/
│   └── Application tests
│
├── database.py
├── main.py
├── models.py
├── requirements.txt
├── package-lock.json
└── README.md
```

---

## Local Installation and Setup

### Prerequisites

- Python 3.10+
- Git
- PostgreSQL (optional for local development; SQLite is used as a fallback)

### 1. Clone the Repository

```bash
git clone https://github.com/Abdullah-Tawsif/Port-Cargo-Handling-Cost-Prediction.git

cd Port-Cargo-Handling-Cost-Prediction
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

Activate it:

**Windows PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS:**

```bash
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
python -m pip install --upgrade pip

pip install -r requirements.txt
```

### 4. Configure Environment Variables

Configure the following backend environment variables:

| Variable | Purpose |
|---|---|
| `COO_PASSWORD` | Initial administrator password |
| `SESSION_SECRET` | Persistent secret for signing login sessions |
| `DATABASE_URL` | Database connection URL |
| `SESSION_HTTPS_ONLY` | Enable secure session cookies over HTTPS |

For local PowerShell development:

```powershell
$env:COO_PASSWORD = "your-secure-password"
$env:SESSION_SECRET = "your-long-random-session-secret"
```

For PostgreSQL, configure `DATABASE_URL` with your database connection string.

The application can use its local SQLite database when `DATABASE_URL` is not configured.

### 5. Run the Application

```bash
python main.py
```

Open the application in your browser at the local address configured by the application.

---

## Administrator Account Setup

The application does not provide public registration.

The initial COO account is provisioned by the backend using the configured `COO_PASSWORD` environment variable.

| Field | Default |
|---|---|
| Username | `admin` |
| Email | `coo@port.gov` |
| Employee ID | `EMP-00001` |
| Password | Configured through `COO_PASSWORD` |

The COO can create additional employee accounts through the user management section.

---

## Deployment

The application is deployed using Vercel.

For a persistent production deployment, configure the following environment variables in the Vercel project settings:

```text
COO_PASSWORD
SESSION_SECRET
DATABASE_URL
SESSION_HTTPS_ONLY=true
```

### Database Configuration

The application supports:

- SQLite for local development.
- PostgreSQL for persistent deployments.

For production, configure a persistent PostgreSQL database connection, such as Neon.

Do not rely on the local SQLite fallback for persistent production user accounts.

### Model Deployment

The Vercel build process executes:

```bash
python scripts/build_pipeline.py
```

This prepares the processed dataset and trained model artifact required for application-level cost predictions.

---



## Author

**S.M. Abdullah Tawsif**

Computer Science & Engineering Student  
East Delta University

GitHub: [@Abdullah-Tawsif](https://github.com/Abdullah-Tawsif)

---

*Built with Python, Machine Learning and a focus on practical port operations.*
