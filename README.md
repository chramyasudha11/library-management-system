# Library Management System

A role-based Library Management System built with **Python, Flask, SQLite, HTML, CSS, and JavaScript**. It provides separate workflows for administrators, librarians, and library members.

## Features

### Authentication and access control
- Member registration and login.
- Password hashing and session-based authentication.
- Role-based access for Admin, Librarian, and Member users.
- CSRF support, security response headers, and login rate limiting.

### Catalog and circulation
- Book catalog management with ISBN and category support.
- Search and paginated catalog APIs.
- Issue and return workflows.
- Borrow history, due dates, and overdue tracking.
- Book reservations with queue promotion.

### Member services
- Member dashboard and profile management.
- Reservation requests and borrow history.
- In-app notifications and read status.
- Fine information and receipts.

### Administration and reporting
- User and role management.
- Dashboard statistics for users, books, and circulation.
- Fine, revenue, member activity, and catalog reports.
- CSV report exports.
- Audit events, database backup, and SQLite integrity checks.

## Technology stack

| Layer | Technology |
| --- | --- |
| Backend | Python, Flask |
| Database | SQLite, Flask-SQLAlchemy, SQLAlchemy |
| Frontend | HTML, CSS, JavaScript, Jinja templates |
| Authentication | Flask sessions, Werkzeug password hashing |
| Testing | pytest |

## Project structure

```text
library-management-system/
├── app.py                 # Flask application factory and routes
├── config.py              # Environment-based application configuration
├── database/              # Database initialization and schema
├── models/                # User, book, borrow, fine, reservation, etc.
├── routes/                # Flask blueprints and API endpoints
├── templates/             # Jinja pages and role dashboards
├── static/
│   ├── css/               # Stylesheets
│   ├── js/                # Dashboard and page scripts
│   └── images/            # Static image assets
├── tests/                 # pytest test suite
├── instance/              # Local SQLite database (not source-controlled)
└── requirements.txt
```

## Requirements

- Python 3.11 or newer is recommended.
- pip
- Git

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/chramyasudha11/library-management-system.git
cd library-management-system
```

### 2. Create and activate a virtual environment

**Windows PowerShell:**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Copy `.env.example` to `.env` when the example file is available in your checkout. Set a private, randomly generated `SECRET_KEY` for your environment. Do not commit `.env` or real credentials.

The application reads settings such as `SECRET_KEY`, `DATABASE_PATH`, `FLASK_HOST`, `FLASK_PORT`, and session-cookie options from environment variables. Production configuration requires an explicit secret key.

### 5. Run the application

```bash
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser. The application initializes its configured SQLite database when the Flask app is created.

## Run tests

Run the complete test suite from the repository root:

```bash
python -m pytest -q
```

Run an individual test module:

```bash
python -m pytest tests/test_auth.py -q
```

## Health endpoint

The application exposes a basic service and database health endpoint:

```http
GET /health
```

A successful response reports the service status, database connection state, foreign-key status, and a UTC timestamp.

## Main API areas

The Flask blueprints group endpoints by responsibility:

- `/api/auth` — authentication, session, and CSRF token workflows.
- `/api/books` — catalog search and book operations.
- `/api/categories` — category management.
- `/api/circulation` — issue, return, and borrow records.
- `/api/reservations` — reservation queue operations.
- `/api/fines` — fine operations and receipts.
- `/api/notifications` — member notifications.
- `/api/reports` — analytics and report exports.
- `/api/admin` — administrator operations, audit, backup, and integrity tools.

Authenticated endpoints enforce the application's role and security checks. Consult the route modules for the current request and response schemas.

## Security notes

- Never commit `.env`, credentials, production database files, or private keys.
- Use a unique, high-entropy `SECRET_KEY` outside local development.
- Enable secure session cookies when serving the application over HTTPS.
- Keep dependencies updated and review changes before deploying.
- Restrict administrator and backup endpoints to trusted, authorized users.

## Contributing

1. Create a feature branch from `main`.
2. Keep each pull request focused on one logical change.
3. Add or update tests for behavior changes.
4. Run `python -m pytest -q` before opening a pull request.
5. Include a clear description, test evidence, and any relevant screenshots.

## License

No license is currently specified. Contact the repository owner before redistributing this project or using it in another product.
