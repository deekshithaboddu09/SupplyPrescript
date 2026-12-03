# SupplyPrescript - AI-Powered Prescriptive Supply Chain Analytics

**Version:** 1.1

SupplyPrescript is a web-based supply chain decision-support platform that helps users monitor shipment disruptions, understand potential financial exposure, and evaluate corrective actions.

## Project Overview

The platform combines shipment monitoring, financial evaluation, decision submission, and administrative approval in one application.

## Key Features

- Shipment monitoring dashboard
- Shipment search and filtering
- Delayed shipment identification
- Financial exposure analysis
- Decision Studio with corrective-action options
- Decision submission and approval workflow
- Admin dashboard and user management
- Decision history and audit logs
- JWT authentication and role-based access

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI |
| Database | SQLite |
| Authentication | JWT |
| API | REST API |

## Decision Evaluation

The current decision engine uses configured business rules and backend-validated shipment and option values.

**Net Benefit = Penalty Avoided - Intervention Cost**

This is a rule-based decision-support engine, not a trained machine-learning model.

## Application Workflow

1. User logs into the application.
2. Reviews shipment information and delays.
3. Evaluates corrective actions in Decision Studio.
4. Submits a selected decision.
5. Administrator approves or rejects the decision.
6. User tracks the decision status.

## Running the Project

### Backend

```powershell
.venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --reload --port 8000


