# AI-Powered Airline Ticketing and Automation System

An AI-assisted airline ticketing application developed as a Final Year Project (FYP). The system combines a React frontend, FastAPI backend, PostgreSQL database, Gemini AI assistant, and Duffel Test Mode to demonstrate flight search and a controlled booking workflow.

> **Project status:** Functional demonstration using Duffel Test Mode. The application does not issue real airline tickets or process real-money payments.

## 1. Project Overview

The AI-Powered Airline Ticketing and Automation System aims to simplify the flight-search and booking process through an integrated web application.

Users can search for flight offers, interact with an AI assistant, select an offer, enter passenger information, review booking details, and explicitly approve a test booking.

The application also includes booking recovery and reconciliation functionality to help handle uncertain booking outcomes safely.

## 2. Main Features

### Flight Search
- Search flight offers using origin, destination, travel date, and passenger details.
- Retrieve available offers through the Duffel API in Test Mode.
- Display flight options and relevant offer information.

### Gemini AI Assistant
- Natural-language interaction for flight-search requests.
- AI-assisted flight-search workflow.
- Presents flight-search results to the user.
- Supports selection of an available offer through the application interface.

### Booking Workflow
- Select a flight offer.
- Enter and validate passenger information.
- Review a booking summary.
- Require explicit user approval before creating a test booking.
- Store booking and passenger information in PostgreSQL.

### Booking Recovery and Reconciliation
- Protect against accidental duplicate booking attempts.
- Support safe recovery when a provider response is uncertain.
- Reconcile local booking information with available provider information.
- Handle relevant booking errors and passenger-data validation failures.

### Management Features
- Customer records.
- Airline records.
- Booking records and booking details.
- Backend API documentation through FastAPI.

## 3. Technology Stack

| Component | Technology |
|---|---|
| Frontend | React 19 |
| Frontend build tool | Vite |
| Backend | Python 3.12, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Database migrations | Alembic |
| AI integration | Google Gemini API |
| Flight and booking provider | Duffel Test Mode |
| API communication | HTTPX |
| Backend testing | Pytest |
| Frontend icons | Lucide React |

## 4. System Architecture

The application follows a frontend–backend architecture.

1. **React frontend:** Provides the user interface for flight search, AI interaction, passenger information, and booking management.
2. **FastAPI backend:** Handles API requests, application logic, validation, and workflow coordination.
3. **PostgreSQL database:** Stores application records, including customers, airlines, bookings, passengers, and agent conversation information.
4. **Gemini AI service:** Supports natural-language interaction and flight-search assistance.
5. **Duffel Test Mode:** Provides flight offers and a test environment for creating and retrieving booking orders.

### Main workflow

```text
User
  |
  v
React Frontend
  |
  v
FastAPI Backend
  |
  +------ PostgreSQL Database
  |
  +------ Gemini AI Service
  |
  +------ Duffel Test Mode
                 |
                 v
          Flight Offers
                 |
                 v
       Offer Selection
                 |
                 v
       Passenger Details
                 |
                 v
        Booking Summary
                 |
                 v
       User Confirmation
                 |
                 v
        Test Hold Order
```

## 5. Project Structure

```text
airline_system/
|
+-- backend/
|   +-- app/
|   |   +-- agent/
|   |   +-- routers/
|   |   +-- services/
|   |   +-- db.py
|   |   +-- main.py
|   |   +-- models.py
|   |   +-- schemas.py
|   |
|   +-- api/
|   +-- database/
|   +-- docs/
|   +-- migrations/
|   +-- planning/
|   +-- scripts/
|   +-- tests/
|   +-- .env.example
|   +-- requirements.txt
|   +-- requirements-lock.txt
|
+-- frontend/
|   +-- public/
|   +-- src/
|   +-- package.json
|   +-- vite.config.js
|
+-- .gitignore
+-- README.md
```

## 6. Prerequisites

Install the following before running the project:

- Python 3.12
- Node.js and npm
- PostgreSQL
- Git
- A Duffel Test Mode access token
- A Google Gemini API key

The PostgreSQL server must be running, and the application database must exist before applying migrations.

## 7. Installation and Configuration

### Step 1: Clone the repository

```powershell
git clone https://github.com/Asgharhussainparvi/airline_system.git
cd airline_system
```

### Step 2: Set up the backend

```powershell
cd backend

python -m venv .venv

.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip

pip install -r requirements-lock.txt
```

If PowerShell blocks virtual-environment activation, use the Python executable directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

### Step 3: Configure environment variables

Create the backend environment file:

```powershell
Copy-Item .env.example .env
```

Update `backend/.env` with your own local configuration:

```env
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/airline_system

DUFFEL_ACCESS_TOKEN=duffel_test_REPLACE_WITH_YOUR_TEST_TOKEN

GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.8-flash
```

Replace the example values with your own credentials and database details.

**Important:**
- Use a Duffel Test Mode token beginning with `duffel_test_`.
- Keep API keys and database credentials private.
- Never commit `.env` to GitHub.
- The repository includes `.env.example` as a configuration template.

### Step 4: Create the PostgreSQL database

Create a PostgreSQL database named:

```text
airline_system
```

Make sure the database name, username, password, host, and port match your `DATABASE_URL`.

### Step 5: Apply database migrations

From the `backend` directory:

```powershell
python -m alembic upgrade head
```

### Step 6: Start the backend

```powershell
uvicorn app.main:app --reload
```

The backend API will be available at:

```text
http://127.0.0.1:8000
```

Health check:

```text
http://127.0.0.1:8000/health
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

## 8. Frontend Setup

Open a second terminal and navigate to the project frontend directory:

```powershell
cd frontend

npm install

npm run dev
```

The frontend development server will normally be available at:

```text
http://localhost:5173
```

The frontend communicates with the backend API at `http://127.0.0.1:8000` by default. If required, configure `VITE_API_BASE_URL` in the frontend environment.

## 9. Running Tests

From the `backend` directory, activate the virtual environment and run:

```powershell
python -m pytest -q
```

The latest verified backend test run before this documentation update completed with **118 passing tests**.

To create a production frontend build:

```powershell
cd frontend

npm run build
```

The generated frontend build is placed in the `frontend/dist` directory.

## 10. Booking Workflow and Test Mode Limitations

The current demonstration uses Duffel Test Mode.

The booking workflow is:

1. Search for available flight offers.
2. Select an offer.
3. Provide passenger information.
4. Review the booking summary.
5. Explicitly approve the booking.
6. Submit the request to Duffel Test Mode.
7. Store the resulting booking information locally.

The application uses a test hold-order workflow. A successful test hold must **not** be interpreted as a paid booking, confirmed ticket issuance, or a real-world flight reservation.

No real-money payment or live ticket issuance is part of the current demonstration.

## 11. Security and Responsible Use

- API credentials are stored in local environment configuration.
- Test Mode credentials are required for the current provider integration.
- Passenger information is validated by the backend.
- Booking creation requires explicit user approval.
- Recovery logic is designed to avoid blindly creating another provider order when an earlier result is uncertain.
- AI-assisted flight search is separated from the explicit booking-approval process.

Use synthetic passenger information when demonstrating or testing the application. Do not publish private credentials or passenger information.

## 12. Current Scope and Limitations

The implemented project focuses on demonstrating an integrated AI-assisted flight-search and booking workflow.

Current limitations:

- Duffel Test Mode is used instead of a live airline booking environment.
- Test orders do not represent real ticket issuance.
- Real-money payment processing is not implemented.
- AirSial and Airblue integrations are not part of the current implementation.
- Production deployment, live airline authorization, and production-grade operational controls are outside the current demonstration scope.

## 13. Future Scope

Potential future improvements include:

- Authorized integration with AirSial and Airblue, subject to official API availability and permission.
- Live booking-provider integration.
- Secure payment gateway integration.
- Real ticket issuance and booking-status synchronization.
- Email notifications and booking confirmations.
- Additional reporting and analytics.
- Production deployment and monitoring.

These are proposed future enhancements, not claims about existing functionality.

## 14. Supporting Documentation

Additional project reference material is available in the backend directory:

- `backend/docs/architecture-validation.md` — architecture decisions and validation.
- `backend/docs/data-dictionary.md` — database entity descriptions.
- `backend/docs/implementation-plan.md` — implementation planning.
- `backend/docs/demo-booking-implementation.md` — demo booking notes; review against the current hold-order implementation before relying on older details.
- `backend/database/erd.mmd` — database entity relationship diagram.
- `backend/database/schema.sql` — reference database schema.
- `backend/tests/` — backend automated tests.

---

## Project Information

**Project:** AI-Powered Airline Ticketing and Automation System
**Project Type:** Final Year Project (FYP)
**Repository:** https://github.com/Asgharhussainparvi/airline_system
**Primary Demonstration:** Gemini-assisted flight search and Duffel Test Mode booking workflow
