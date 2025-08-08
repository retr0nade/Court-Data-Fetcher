# Court-Data Fetcher & Mini-Dashboard

A minimal Flask app that simulates fetching court case details and displays them in a small dashboard. Scraping is not implemented; a placeholder function returns dummy data so the end-to-end flow works.

## Tech Stack
- Backend: Flask (Python)
- Database: SQLite
- UI: Bootstrap 5 + Jinja templates

## Project Structure
```
court_data_fetcher/
├─ app.py
├─ scraper.py
├─ db.py
├─ templates/
│    ├─ index.html
│    └─ results.html
├─ static/
├─ requirements.txt
└─ README.md
```

## Setup Instructions
1. Ensure Python 3.10+ is installed.
2. Create and activate a virtual environment:
   - Windows (PowerShell):
     ```powershell
     python -m venv .venv
     .venv\Scripts\Activate.ps1
     ```
   - macOS/Linux:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```
3. Install dependencies (run from the repository root):
   ```bash
   pip install -r court_data_fetcher/requirements.txt
   ```
4. Install Playwright browsers:
   ```bash
   python -m playwright install
   ```
5. (Optional) Create a `.env` file to override defaults, e.g. `SECRET_KEY`.

## How to Run Locally
Run from the repository root so Python can resolve the package correctly:
```bash
python -m court_data_fetcher.app
```
Then open `http://127.0.0.1:5000/` in your browser.

When searching, a browser window may open to allow manual CAPTCHA/reCAPTCHA solving. After solving, results are parsed and displayed.

## Notes
- The database file `court_data.sqlite3` is created automatically on first run in the same directory as the code.
- Form submissions are logged to the `queries` table with raw HTML placeholders.

## Court chosen
- Delhi High Court (Case Status)

## CAPTCHA handling strategy
- Manual human-in-the-loop: the scraper opens a headed browser (Playwright). Solve the CAPTCHA/reCAPTCHA, then the app proceeds.
- Future work: evaluate non-interactive endpoints or approved solving services; add retries and fallbacks.
