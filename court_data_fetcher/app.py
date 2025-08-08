import os
import sys
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, send_file
from io import BytesIO

# Handle imports for both package and direct execution
if __name__ == "__main__":
    # Direct execution - add parent directory to path
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from db import init_db, log_query
    from scraper import fetch_case_data, fetch_case_details, fetch_case_details_web, prepare_delhi_hc_search
else:
    # Package import
    from .db import init_db, log_query
    from .scraper import fetch_case_data, fetch_case_details, fetch_case_details_web, prepare_delhi_hc_search


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-key")

    # Initialize the database (creates tables if not present)
    init_db()

    # Define court systems and their case types
    court_systems = {
        "ecourts": {
            "name": "eCourts (General)",
            "case_types": ["CIVIL", "CRIMINAL"],
            "description": "General eCourts portal for various high courts"
        },
        "delhi_hc": {
            "name": "Delhi High Court",
            "case_types": [
                "W.P.(C)", "CRL.A.", "CRL.M.", "CRL.REV.", "CRL.W.", 
                "FAO", "C.M.", "CS(OS)", "CS(COMM)", "ARB.P.",
                "MAT.APP.", "BAIL APPLN.", "CONT.CAS(C)", "CONT.CAS(CRL)",
                "RFA", "MAC.APP.", "EX.APP.", "TEP", "CRL.O."
            ],
            "description": "Official Delhi High Court case search system"
        }
    }

    @app.route("/", methods=["GET"]) 
    def index():
        return render_template("index.html", court_systems=court_systems)

    @app.route("/fetch/ecourts", methods=["POST"])
    def fetch_ecourts():
        """Handle eCourts (General) case search"""
        case_type = (request.form.get("case_type") or "").strip().upper()
        case_number = (request.form.get("case_number") or "").strip()
        filing_year_raw = (request.form.get("filing_year") or "").strip()

        # Validation
        errors = []
        if case_type not in court_systems["ecourts"]["case_types"]:
            errors.append("Please choose a valid case type.")

        if not case_number:
            errors.append("Case number is required.")

        filing_year = None
        if not filing_year_raw:
            errors.append("Filing year is required.")
        else:
            if not filing_year_raw.isdigit():
                errors.append("Filing year must be a number.")
            else:
                filing_year = int(filing_year_raw)
                if filing_year < 1900 or filing_year > datetime.utcnow().year + 1:
                    errors.append("Filing year looks invalid.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return redirect(url_for("index"))

        try:
            data = fetch_case_data(case_type=case_type, case_number=case_number, filing_year=filing_year)
        except ValueError as ve:
            flash(str(ve), "warning")
            return redirect(url_for("index"))
        except ConnectionError as ce:
            flash("Service is currently unavailable. Please try again later.", "danger")
            return redirect(url_for("index"))
        except Exception as e:  # Unexpected error
            flash("Unexpected error while fetching data.", "danger")
            return redirect(url_for("index"))

        # Log into SQLite
        try:
            log_query(
                case_type=case_type,
                case_number=case_number,
                filing_year=filing_year,
                raw_html=data.get("raw_html", "")
            )
        except Exception:
            # Logging failure should not break UX
            pass

        # Convert parties format for template compatibility
        parties_list = []
        if data.get("parties"):
            if isinstance(data["parties"], list):
                # eCourts returns a list
                parties_list = [p for p in data["parties"] if p and p not in ["N/A", "Not Available"]]
            elif isinstance(data["parties"], str) and data["parties"] not in ["N/A", "Not Available"]:
                # Convert string to list for consistency
                parties_list = [data["parties"]]

        return render_template(
            "results.html",
            court_system="eCourts (General)",
            case_type=case_type,
            case_number=case_number,
            filing_year=filing_year,
            parties=parties_list,
            filing_date=data.get("filing_date") if data.get("filing_date") not in [None, "Not Available"] else None,
            next_hearing_date=data.get("next_hearing_date") if data.get("next_hearing_date") not in [None, "Not Available"] else None,
            recent_pdf_link=data.get("recent_pdf_link") if data.get("recent_pdf_link") not in [None, "Not Available"] else None,
        )

    @app.route("/fetch/delhi-hc", methods=["POST"])
    def fetch_delhi_hc():
        """Handle Delhi High Court case search"""
        case_type = (request.form.get("case_type") or "").strip()
        case_number = (request.form.get("case_number") or "").strip()
        filing_year = (request.form.get("filing_year") or "").strip()
        captcha_code = (request.form.get("captcha_code") or "").strip()

        # Validation
        errors = []
        if case_type not in court_systems["delhi_hc"]["case_types"]:
            errors.append("Please choose a valid case type.")

        if not case_number:
            errors.append("Case number is required.")

        if not filing_year:
            errors.append("Filing year is required.")
        elif not filing_year.isdigit():
            errors.append("Filing year must be a number.")
        elif int(filing_year) < 1900 or int(filing_year) > datetime.utcnow().year + 1:
            errors.append("Filing year looks invalid.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return redirect(url_for("index"))

        # If no CAPTCHA provided, redirect to CAPTCHA page
        if not captcha_code:
            return redirect(url_for("delhi_hc_captcha", 
                                  case_type=case_type, 
                                  case_number=case_number, 
                                  filing_year=filing_year))

        try:
            # Use the new Delhi High Court scraper with web-based CAPTCHA
            session_id = request.form.get("session_id", "")
            data = fetch_case_details_web(case_type=case_type, case_number=case_number, 
                                        filing_year=filing_year, captcha_code=captcha_code, 
                                        session_id=session_id)
            
            # Convert parties format for template compatibility
            parties_list = []
            if data.get("parties") and data["parties"] not in ["N/A", "Not Available"]:
                parties_list = [data["parties"]]
            
        except ValueError as ve:
            flash(f"Search failed: {str(ve)}", "warning")
            return redirect(url_for("delhi_hc_captcha", 
                                  case_type=case_type, 
                                  case_number=case_number, 
                                  filing_year=filing_year))
        except ConnectionError as ce:
            flash("Delhi High Court website is currently unavailable. Please try again later.", "danger")
            return redirect(url_for("index"))
        except Exception as e:  # Unexpected error
            flash("Unexpected error while fetching data from Delhi High Court.", "danger")
            return redirect(url_for("index"))

        # Log into SQLite
        try:
            log_query(
                case_type=case_type,
                case_number=case_number,
                filing_year=int(filing_year),
                raw_html=data.get("raw_html", "")
            )
        except Exception:
            # Logging failure should not break UX
            pass

        return render_template(
            "results.html",
            court_system="Delhi High Court",
            case_type=case_type,
            case_number=case_number,
            filing_year=filing_year,
            parties=parties_list,
            filing_date=data.get("filing_date") if data.get("filing_date") != "Not Available" else None,
            next_hearing_date=data.get("next_hearing") if data.get("next_hearing") != "Not Available" else None,
            recent_pdf_link=data.get("pdf_link") if data.get("pdf_link") != "Not Available" else None,
        )

    @app.route("/delhi-hc/captcha")
    def delhi_hc_captcha():
        """Show CAPTCHA page for Delhi High Court search"""
        case_type = request.args.get("case_type", "")
        case_number = request.args.get("case_number", "")
        filing_year = request.args.get("filing_year", "")
        
        if not all([case_type, case_number, filing_year]):
            flash("Missing search parameters. Please start a new search.", "warning")
            return redirect(url_for("index"))
        
        try:
            # Generate CAPTCHA for the search
            captcha_data = prepare_delhi_hc_search(case_type, case_number, filing_year)
            
            return render_template(
                "captcha.html",
                case_type=case_type,
                case_number=case_number,
                filing_year=filing_year,
                captcha_url=captcha_data["captcha_url"],
                session_id=captcha_data["session_id"]
            )
        except Exception as e:
            flash(f"Error preparing search: {str(e)}", "danger")
            return redirect(url_for("index"))

    @app.route("/captcha/<session_id>.png")
    def serve_captcha(session_id):
        """Serve CAPTCHA image for a specific session"""
        try:
            from scraper import _web_sessions
            if session_id in _web_sessions:
                captcha_data = _web_sessions[session_id]['captcha_image']
                return send_file(
                    BytesIO(captcha_data),
                    mimetype='image/png',
                    as_attachment=False
                )
            else:
                # Return a placeholder image or error
                return "CAPTCHA not found", 404
        except Exception as e:
            return f"Error loading CAPTCHA: {str(e)}", 500

    return app


app = create_app()


if __name__ == "__main__":
    # For local development
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", 5000)), debug=True)


