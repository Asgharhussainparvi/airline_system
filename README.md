# AI-Powered Airline Ticketing and Automation System

An AI-powered airline ticketing platform that combines a conversational Gemini AI assistant with Duffel Test Mode to demonstrate flight search, passenger management, booking workflows, and booking reconciliation.

## Live Demo

| Component | URL |
|---|---|
| **Frontend Application** | https://airline-system-gilt.vercel.app |
| **Backend API** | https://airline-system-3yo0.onrender.com |
| **Backend Health Check** | https://airline-system-3yo0.onrender.com/health |
| **Source Code** | https://github.com/Asgharhussainparvi/airline_system |

**Deployment:** Frontend hosted on Vercel, backend hosted on Render, and PostgreSQL database hosted on Neon.

> **Demo Notice:** This project uses Duffel Test Mode. It is an academic demonstration system and does not issue real airline tickets or process real payments. A demo access password is required to use the application.

---

## Project Overview

The AI-Powered Airline Ticketing and Automation System aims to simplify airline booking operations through an AI-assisted conversational interface.

Users can interact with the Gemini AI assistant to search available flights, review offers, provide passenger information, review booking summaries, and explicitly approve booking requests.

The backend manages application data, communicates with the Duffel API in Test Mode, and maintains booking records and reconciliation information.

## Key Features

- **AI Flight Assistant:** Conversational flight-search assistance powered by Google Gemini.
- **Flight Search:** Search available flight offers through Duffel Test Mode.
- **Offer Selection:** Review and select available flight offers.
- **Passenger Management:** Collect and validate passenger information.
- **Booking Workflow:** Review booking summaries and explicitly approve booking requests.
- **Booking Management:** Store and retrieve booking information.
- **Reconciliation:** Support booking reconciliation and recovery workflows.
- **Conversation Persistence:** Maintain agent conversations and associated booking information.
- **Demo Authentication:** Password-protected access to the deployed application.
- **REST API:** Backend endpoints built with FastAPI.

## Technology Stack

### Frontend
- React
- Vite
- React Router
- Lucide React
- React Markdown

### Backend
- Python
- FastAPI
- SQLAlchemy
- Alembic
- PostgreSQL
- Pydantic

### AI and External Services
- Google Gemini API
- Duffel API (Test Mode)

### Deployment and Infrastructure
- Vercel — Frontend hosting
- Render — Backend hosting
- Neon — PostgreSQL database
- GitHub — Version control and source code

## System Architecture

```text
                 User
                  |
                  v
          React Frontend
             (Vercel)
                  |
                  | HTTPS / REST API
                  v
          FastAPI Backend
              (Render)
                  |
          +-------+-------+
          |       |       |
          v       v       v
       Gemini  Duffel  PostgreSQL
        AI     Test     (Neon)
               Mode
```

## Application Workflow

1. User opens the deployed application.
2. User authenticates using the configured demo access password.
3. User interacts with the Gemini AI assistant.
4. The assistant helps search available flights.
5. The user reviews and selects a flight offer.
6. Passenger information is submitted and validated.
7. The application generates a booking summary.
8. The user explicitly approves the booking request.
9. Booking information is stored and can be reconciled.

## Repository Structure

```text
airline_system/
|
|-- backend/
|   |-- app/
|   |   |-- main.py
|   |   |-- models/
|   |   |-- routers/
|   |   |-- schemas/
|   |   |-- services/
|   |-- migrations/
|   |-- tests/
|   |-- alembic.ini
|   |-- requirements.txt
|   |-- .env.example
|
|-- frontend/
|   |-- src/
|   |-- public/
|   |-- package.json
|   |-- .env.example
|
|-- .gitignore
|-- README.md
```

## Local Installation and Setup

### Prerequisites

- Python 3.12
- Node.js and npm
- PostgreSQL database
- Google Gemini API key
- Duffel Test Mode access token

### 1. Clone the Repository

```bash
git clone https://github.com/Asgharhussainparvi/airline_system.git
cd airline_system
```

### 2. Backend Setup

Open the backend directory:

```bash
cd backend
```

Create and activate a virtual environment on Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create a `.env` file using the example:

```powershell
Copy-Item .env.example .env
```

Configure the environment variables in `backend/.env`:

```env
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require

GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.8-flash

DUFFEL_ACCESS_TOKEN=duffel_test_your_token

DEMO_ACCESS_PASSWORD=your_secure_demo_password

FRONTEND_ORIGIN=http://localhost:5173
```

Use your own credentials. Never commit `.env` files or expose API keys.

### 3. Database Migrations

From the `backend` directory, run:

```bash
python -m alembic upgrade head
```

### 4. Start the Backend

```bash
python -m uvicorn app.main:app --reload --port 8000
```

Backend runs at:

```text
http://127.0.0.1:8000
```

Health check:

```text
http://127.0.0.1:8000/health
```

### 5. Frontend Setup

Open another terminal and navigate to the frontend:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Create the frontend environment file:

```powershell
Copy-Item .env.example .env.local
```

Configure `frontend/.env.local`:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

Start the frontend:

```bash
npm run dev
```

Frontend runs at:

```text
http://localhost:5173
```

## Environment Variables

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `GEMINI_API_KEY` | Google Gemini API key |
| `GEMINI_MODEL` | Gemini model name |
| `DUFFEL_ACCESS_TOKEN` | Duffel Test Mode API token |
| `DEMO_ACCESS_PASSWORD` | Shared demo application password |
| `FRONTEND_ORIGIN` | Allowed frontend origin for CORS |
| `VITE_API_BASE_URL` | Backend API base URL for frontend |

**Security:** Keep all secret environment variables in local environment files or hosting-provider settings. Do not expose backend secrets through frontend variables or commit them to GitHub.

## API Overview

The backend provides REST API functionality for:

| Endpoint | Purpose |
|---|---|
| `GET /health` | Backend health check |
| `POST /auth/verify` | Verify demo access password |
| `/customers` | Customer management |
| `/airlines` | Airline management |
| `/flights/search` | Search flight offers |
| `/bookings` | Booking operations |
| `/agent/chat` | AI assistant interaction |
| Agent booking routes | Offer selection, passenger details, summaries, and approval |
| `/bookings/{id}/reconcile` | Booking reconciliation |

Interactive API documentation is available through FastAPI's Swagger UI at `/docs` when accessible.

## Testing

Backend automated tests are implemented using Pytest.

Run the backend test suite from the `backend` directory:

```bash
pytest -q
```

The project has achieved **119 passing backend tests** in its latest recorded full test run.

Frontend production build:

```bash
cd frontend
npm run build
```

## Production Deployment

The application is deployed using the following services:

| Service | Platform |
|---|---|
| Frontend | Vercel |
| Backend | Render |
| Database | Neon PostgreSQL |
| Source Repository | GitHub |

### Production URLs

- Frontend: https://airline-system-gilt.vercel.app
- Backend: https://airline-system-3yo0.onrender.com

### Production Configuration

**Vercel**
- Root Directory: `frontend`
- Framework: Vite
- Build Command: `npm run build`
- Output Directory: `dist`
- Environment Variable: `VITE_API_BASE_URL`

**Render**
- Root Directory: `backend`
- Build Command: `pip install -r requirements-lock.txt`
- Start Command:

```bash
alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

- Environment Variable: `FRONTEND_ORIGIN` set to the deployed Vercel frontend URL.

**Neon**
- Provides the PostgreSQL database used by the backend.

## Limitations

- Duffel integration currently operates in Test Mode.
- Real ticket issuance and real payment processing are not supported.
- The deployed application uses shared demo-password authentication for academic demonstration.
- Airline-specific integrations with AirSial and Airblue are not implemented in the current version.

## Future Scope

- Integration with additional airline reservation systems, including AirSial and Airblue.
- Real airline booking integrations, subject to provider access and authorization.
- Secure user accounts and role-based access control.
- Real payment gateway integration.
- Automated ticket and itinerary document generation.
- Advanced reporting and analytics.
- Improved booking recovery and operational monitoring.

## Academic Project

**Project Title:** AI-Powered Airline Ticketing and Automation System

**Project Type:** Final Year Project (FYP)

**Developer:** Asghar Hussain

**Purpose:** Academic research, development, and demonstration of AI-assisted airline ticketing automation.

---

## License

This project is developed for academic purposes. All third-party services, APIs, frameworks, and libraries remain subject to their respective licenses and terms of service.
