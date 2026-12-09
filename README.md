# Library Management System

## Project Overview
The Library Management System is a web-based application developed using Python Flask, SQLite, HTML, CSS, and JavaScript. It helps librarians and members manage library operations through a centralized platform.

## Features
- Role-based authentication for administrators, librarians, and members.
- Admin, Librarian, and Member dashboards.
- Book management with search and category filtering.
- Member registration and profile management.
- Book issuing, returning, and renewal management.
- Reservation and overdue tracking.
- Fine calculation and management.
- Notifications and activity tracking.
- Reports and analytics.
- Audit logging and database backup functionality.

## Technology Stack
- Backend: Python and Flask
- Database: SQLite
- Frontend: HTML5, CSS3, JavaScript
- Version Control: Git and GitHub
## Installation

1. Clone the repository.
2. Open the project directory.
3. Create a Python virtual environment.
4. Install dependencies:

   `pip install -r requirements.txt`

5. Configure the environment variables as required.
6. Initialize the database using the project's database setup.
7. Start the application using:

   `python app.py`

8. Open the local URL displayed by Flask in your browser.

## Project Structure
- `app.py` – Application entry point.
- `routes/` – Application route handlers.
- `models/` – Database models and business logic.
- `templates/` – HTML templates and dashboards.
- `static/` – CSS, JavaScript, and static assets.
- `database/` – Database-related functionality.
- `tests/` – Automated tests.

## Purpose
This project demonstrates web application development, database management, authentication, role-based access control, and library workflow automation.