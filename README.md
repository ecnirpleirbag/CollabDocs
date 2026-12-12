# CollabDocs — Collaborative Document Platform API

Backend REST API for **CollabDocs**, built with **Django**, **Django REST Framework**, and **PostgreSQL**. Supports workspaces, role-based memberships, versioned documents, threaded comments, tags, request logging middleware, and signal-driven audit logs.

## Tech Stack
- Python 3.14+
- Django 6.1.4 & Django REST Framework 3.18.3
- PostgreSQL (`psycopg[binary]`)
- `python-dotenv`

## Setup Instructions

1. **Clone the repository and create a virtual environment**:
   ```bash
   python -m venv venv
   # Windows PowerShell
   .\venv\Scripts\Activate.ps1
   # macOS/Linux
   source venv/bin/activate
   ```

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**:
   Copy `.env.example` to `.env` and fill in your PostgreSQL credentials:
   ```bash
   cp .env.example .env
   ```
   Ensure your PostgreSQL database (`DB_NAME`, default `collabdocs`) exists.

4. **Apply migrations**:
   ```bash
   python manage.py migrate
   ```

5. **Run the development server**:
   ```bash
   python manage.py runserver
   ```

## API Endpoints (17 Endpoints)

### Users
- `POST /api/users/` — Create a user
- `GET /api/users/{id}/` — Get user by ID

### Workspaces
- `POST /api/workspaces/` — Create workspace + auto-add owner as `admin` (atomic)
- `GET /api/workspaces/{id}/` — Get workspace with `member_count`
- `POST /api/workspaces/{id}/members/` — Add a member with a role (`409` on duplicate)
- `GET /api/workspaces/{id}/members/` — List workspace members with roles
- `GET /api/workspaces/{id}/summary/` — Workspace `doc_count`, `member_count`, `total_comments`

### Documents
- `POST /api/documents/` — Create document + version 1 (atomic)
- `PUT /api/documents/{id}/` — Update document + save new `DocumentVersion` (atomic)
- `GET /api/documents/` — List/filter docs (`workspace`, `status`, `tag`, `search`/`title`)
- `GET /api/documents/{id}/versions/` — List all versions of a document in order
- `GET /api/documents/{id}/stats/` — Document `version_count`, `comment_count`, `contributor_count`
- `POST /api/documents/{id}/tags/` — Add one or more tags to a document

### Comments
- `POST /api/comments/` — Add a top-level comment or threaded reply (`parent`)
- `GET /api/comments/?document={id}` — List threaded comments for a document

### Tags & Audit Logs
- `POST /api/tags/` — Create a tag
- `GET /api/audit-logs/` — List audit logs (filter by `actor`, `start_date`, `end_date`)

## Postman Collection
Import `CollabDocs.postman_collection.json` from the repository root into Postman.

## Demo Video
- **Google Drive Link**: https://drive.google.com/drive/folders/15kwp9Yr9f54R-a8ceztOhfosp8njPtY-?usp=sharing
