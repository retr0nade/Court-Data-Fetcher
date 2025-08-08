from __future__ import annotations

import os
import re
import tempfile
import time
from typing import Dict, Any, List, Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup


def _select_option_by_text(page, selector: str, target_text: str) -> None:
    loc = page.locator(selector)
    # Try exact match, then contains
    options = loc.locator("option").all()
    for opt in options:
        text = (opt.text_content() or "").strip()
        if text.lower() == target_text.lower():
            value = opt.get_attribute("value") or text
            loc.select_option(value)
            return
    for opt in options:
        text = (opt.text_content() or "").strip()
        if target_text.lower() in text.lower():
            value = opt.get_attribute("value") or text
            loc.select_option(value)
            return
    raise ValueError(f"Cannot find option '{target_text}' in {selector}")


def _first_text(soup: BeautifulSoup, labels: List[str]) -> Optional[str]:
    for label in labels:
        el = soup.find(string=lambda t: isinstance(t, str) and label.lower() in t.lower())
        if el:
            # Prefer next sibling text or parent-neighbor patterns
            # Common ecourts structure: <td>Label</td><td>Value</td>
            td = getattr(el, "parent", None)
            if td and td.name in ("td", "th"):
                nxt = td.find_next_sibling(["td", "th"]) or td.parent.find_next("td")
                if nxt:
                    val = nxt.get_text(strip=True)
                    if val:
                        return val
            # Fallback: use parent text
            parent_text = (td.get_text(strip=True) if td else str(el)).strip()
            if parent_text:
                return parent_text
    return None


def _extract_parties(soup: BeautifulSoup) -> List[str]:
    candidates = []
    for label in ["Petitioner", "Plaintiff", "Applicant"]:
        val = _first_text(soup, [label])
        if val:
            candidates.append(f"{label}: {val}")
    for label in ["Respondent", "Defendant", "Opposite Party"]:
        val = _first_text(soup, [label])
        if val:
            candidates.append(f"{label}: {val}")
    # If still empty, try a generic Parties label
    if not candidates:
        joined = _first_text(soup, ["Parties", "Party Name"])
        if joined:
            candidates.append(joined)
    return candidates


def _try_fill_by_accessibility(page, label_variants: List[str], value: str) -> bool:
    # Try label-based first
    for label_text in label_variants:
        try:
            el = page.get_by_label(label_text, exact=False)
            if el.count() > 0:
                el.first.fill(value)
                return True
        except Exception:
            pass
    # Try placeholder-based
    for ph in label_variants:
        try:
            el = page.get_by_placeholder(ph, exact=False)
            if el.count() > 0:
                el.first.fill(value)
                return True
        except Exception:
            pass
    return False


def _try_fill_by_selector(page, selector_variants: List[str], value: str) -> bool:
    for sel in selector_variants:
        try:
            loc = page.locator(sel)
            if loc.count() > 0 and loc.first.is_enabled():
                loc.first.fill(value)
                return True
        except Exception:
            continue
    return False


def fetch_case_data(case_type: str, case_number: str, filing_year: int) -> Dict[str, Any]:
    """Scrape Faridabad eCourts portal for case details using Playwright.

    Returns a dict with: parties (list[str]), filing_date (str|None),
    next_hearing_date (str|None), recent_pdf_link (str|None), raw_html (str).

    Error handling:
    - Raises ValueError if case not found or parsing fails.
    - Raises ConnectionError if the site is unreachable/timeouts.
    """
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
    except Exception as exc:  # pragma: no cover - environment specific
        raise ConnectionError("Playwright is required for scraping. Please install and run 'playwright install'.") from exc

    try:
        with sync_playwright() as p:
            # Use headed mode for Delhi HC to allow manual reCAPTCHA solving if present
            browser = p.chromium.launch(headless=False)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                )
            )
            page = context.new_page()
            page.set_default_timeout(45000)

            # Navigate to eCourts High Court Services landing (more stable), then go to Case Number
            page.goto("https://hcservices.ecourts.gov.in/hcservices/", wait_until="domcontentloaded")
            page.wait_for_timeout(800)

            navigated = False
            for sel in [
                "a[href*='case_no']",
                "a:has-text('Case Number')",
                "a:has-text('Case Status')",
                "a:has-text('By Case Number')",
            ]:
                try:
                    link = page.locator(sel).first
                    if link.count() > 0:
                        link.click()
                        page.wait_for_load_state("domcontentloaded")
                        page.wait_for_timeout(600)
                        navigated = True
                        break
                except Exception:
                    continue

            if not navigated:
                # Fallback to known direct paths
                try:
                    page.goto("https://hcservices.ecourts.gov.in/hcservices/case_no.php", wait_until="domcontentloaded")
                    page.wait_for_timeout(600)
                    navigated = True
                except Exception:
                    try:
                        page.goto("https://services.ecourts.gov.in/ecourtindiaHC/cases/case_no.php", wait_until="domcontentloaded")
                        page.wait_for_timeout(600)
                        navigated = True
                    except Exception:
                        pass

            # If still not on a form, allow manual navigation
            if not navigated:
                print("Could not auto-navigate to Case Number form. Please navigate to the Case Number search in the browser, then press Enter here.")
                try:
                    input()
                except Exception:
                    pass

            # Try selecting High Court: Delhi (if dropdown present)
            try:
                _select_option_by_text(page, 'select[name*="hc" i], select[id*="hc" i], select[name*="high" i]', "Delhi")
                page.wait_for_timeout(500)
            except Exception:
                # If not available, proceed; some deployments fix HC
                pass

            # Heuristic: ensure we are on case-number search tab if tabs exist
            possible_tabs = [
                "text=Case Number",
                "text=By Case Number",
                "text=Search by Case Number",
            ]
            for t in possible_tabs:
                try:
                    tab = page.locator(t)
                    if tab.count():
                        tab.first.click()
                        break
                except Exception:
                    continue

            # Attempt to fill Case Type (optional if not present)
            filled_case_type = _try_fill_by_accessibility(page, ["Case Type"], str(case_type))
            if not filled_case_type:
                _try_fill_by_selector(
                    page,
                    [
                        'select[name*="case"][name*="type" i]',
                        'select[id*="case"][id*="type" i]',
                        'select[name*="ctype" i]',
                    ],
                    str(case_type),
                )

            # Fill Case Number
            filled_case_no = _try_fill_by_accessibility(page, ["Case Number", "Case No"], str(case_number))
            if not filled_case_no:
                filled_case_no = _try_fill_by_selector(
                    page,
                    [
                        'input[name*="case"][name*="no" i]',
                        'input[id*="case"][id*="no" i]',
                        'input[name*="caseno" i]',
                        'input[id*="caseno" i]',
                        'input[placeholder*="Case" i]',
                    ],
                    str(case_number),
                )
            if not filled_case_no:
                print("Could not auto-fill Case Number. Click the Case Number field in the browser, then press Enter here to auto-type.")
                try:
                    input()
                    page.keyboard.type(str(case_number))
                except Exception:
                    raise ValueError("Could not locate Case Number input on Delhi High Court portal.")

            # Fill Filing Year
            filled_year = _try_fill_by_accessibility(page, ["Year", "Filing Year"], str(filing_year))
            if not filled_year:
                filled_year = _try_fill_by_selector(
                    page,
                    [
                        'input[name*="year" i]',
                        'input[id*="year" i]',
                        'input[placeholder*="Year" i]',
                    ],
                    str(filing_year),
                )
            if not filled_year:
                print("Could not auto-fill Year. Click the Year field in the browser, then press Enter here to auto-type.")
                try:
                    input()
                    page.keyboard.type(str(filing_year))
                except Exception:
                    raise ValueError("Could not locate Filing Year input on Delhi High Court portal.")

            # Handle CAPTCHA types
            # 1) Image CAPTCHA (use the image visible in the opened browser window; no temp file)
            captcha_img = page.locator('img[id*="captcha" i], img[src*="captcha" i], img[alt*="captcha" i]').first
            if captcha_img.count() > 0:
                try:
                    captcha_img.scroll_into_view_if_needed()
                except Exception:
                    pass
                print("Please view the CAPTCHA in the browser window, then type it here and press Enter.")
                captcha_code = input("CAPTCHA: ").strip()
                captcha_input = page.locator('input[name*="captcha" i], input[id*="captcha" i]').first
                if captcha_input.count() == 0:
                    raise ValueError("CAPTCHA input field not found on the portal.")
                captcha_input.fill(captcha_code)
            else:
                # 2) reCAPTCHA: let the user solve it in the opened (headed) browser, then press Enter to continue
                recaptcha_frame = page.frame_locator("iframe[src*='recaptcha']").first
                if recaptcha_frame.count() > 0:
                    print("Please solve the reCAPTCHA in the browser window, then return here and press Enter.")
                    try:
                        input()
                    except Exception:
                        pass

            # Submit
            submit_btn = page.locator('button[type="submit"], input[type="submit"], button:has-text("Search"), button:has-text("Submit"), a:has-text("Search"), a:has-text("Go")')
            if submit_btn.count() > 0:
                submit_btn.first.click()
            else:
                # Try pressing Enter as a fallback
                page.keyboard.press("Enter")

            # Wait for results
            page.wait_for_load_state("domcontentloaded")
            page.wait_for_timeout(2500)

            html = page.content()
            # Keep the browser open briefly for user visibility, then close
            time.sleep(0.8)
            browser.close()

    except PWTimeout as exc:
        raise ConnectionError("Timed out connecting to eCourts portal.") from exc
    except ConnectionError:
        raise
    except ValueError:
        raise
    except Exception as exc:
        raise ConnectionError("Failed to navigate the eCourts portal.") from exc

    # Parse HTML
    soup = BeautifulSoup(html, "html.parser")

    # Basic presence check for results
    if not soup.find(string=lambda t: isinstance(t, str) and "Case Status" in t):
        # Not strictly required; attempt parse anyway
        pass

    parties = _extract_parties(soup)
    filing_date = _first_text(soup, ["Filing Date", "Date of Filing", "Filing Number & Date"])
    if filing_date and "(" in filing_date and ")" in filing_date:
        # Sometimes appears as "123/2023 (01-01-2023)"; extract date part
        try:
            filing_date = filing_date.split("(")[-1].split(")")[0]
        except Exception:
            pass
    next_hearing_date = _first_text(soup, ["Next Hearing Date", "Next Date of Hearing", "NDH"]) 

    # Recent order/judgment PDF link
    recent_pdf_link = None
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        text = (a.get_text(" ", strip=True) or "").lower()
        if ("order" in text or "judgment" in text or "pdf" in href.lower()) and href.lower().endswith((".pdf",)):
            recent_pdf_link = href
            break
    if recent_pdf_link and recent_pdf_link.startswith("/"):
        recent_pdf_link = "https://hcservices.ecourts.gov.in" + recent_pdf_link

    # Basic sanity: if we couldn't parse anything meaningful, treat as not found
    if not parties and not filing_date and not next_hearing_date:
        raise ValueError("Case not found or page structure changed. Please verify inputs.")

    return {
        "parties": parties,
        "filing_date": filing_date,
        "next_hearing_date": next_hearing_date,
        "recent_pdf_link": recent_pdf_link,
        "raw_html": html,
    }


def fetch_case_details(case_type: str, case_number: str, filing_year: str) -> Dict[str, Any]:
    """Fetch live case details from Delhi High Court website using requests + BeautifulSoup.
    
    This function implements a complete workflow to search for case details on the
    Delhi High Court website (https://delhihighcourt.nic.in/app/case-number), handling:
    - Laravel CSRF token extraction and submission
    - CAPTCHA image download and manual entry
    - Form submission with proper hidden fields
    - Response parsing for case details
    
    Args:
        case_type: Type of case (e.g., "CRL.A.", "W.P.(C)", etc.)
        case_number: Case number as string
        filing_year: Filing year as string
        
    Returns:
        Dictionary containing:
        - parties: String with parties' names
        - filing_date: Filing date string or None
        - next_hearing: Next hearing date string or None  
        - pdf_link: Most recent PDF order/judgment link or None
        - raw_html: Complete HTML response
        
    Raises:
        ValueError: If case not found or invalid CAPTCHA
        ConnectionError: If network issues occur
    """
    base_url = "https://delhihighcourt.nic.in/app/case-number"
    session = requests.Session()
    
    # Set a realistic user agent
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36'
    })
    
    try:
        # Step 1: Make initial GET request to get the form and hidden fields
        print("Fetching case search form...")
        response = session.get(base_url, timeout=30)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Step 2: Extract Laravel CSRF token and randomid
        csrf_token = soup.find('input', {'name': '_token'})
        randomid_field = soup.find('input', {'name': 'randomid'})
        
        if not csrf_token or not csrf_token.get('value'):
            raise ValueError("CSRF token not found in form")
        if not randomid_field or not randomid_field.get('value'):
            raise ValueError("Random ID not found in form")
            
        csrf_token_value = csrf_token['value']
        randomid_value = randomid_field['value']
        
        print(f"Extracted CSRF token: {csrf_token_value[:20]}...")
        print(f"Extracted randomid: {randomid_value}")
        
        # Step 3: Extract case type dropdown options for validation
        case_type_select = soup.find('select', {'name': 'case_type'})
        
        case_type_options = {}
        if case_type_select:
            for option in case_type_select.find_all('option'):
                value = option.get('value', '')
                text = option.get_text(strip=True)
                if value and text:
                    case_type_options[text] = value
            print(f"Found {len(case_type_options)} case type options")
        else:
            raise ValueError("Case type dropdown not found")
        
        # Step 4: Download CAPTCHA image from the dedicated endpoint
        captcha_url = "https://delhihighcourt.nic.in/app/getCaptcha"
        print(f"Downloading CAPTCHA from: {captcha_url}")
        
        # Download CAPTCHA image
        captcha_response = session.get(captcha_url, timeout=15)
        captcha_response.raise_for_status()
        
        # Save CAPTCHA to local file
        captcha_filename = "captcha.png"
        with open(captcha_filename, 'wb') as f:
            f.write(captcha_response.content)
        print(f"CAPTCHA saved as '{captcha_filename}'")
        
        # Step 5: Prompt user for CAPTCHA input
        print("\nPlease check the CAPTCHA image file 'captcha.png' and enter the code below:")
        captcha_code = input("Enter CAPTCHA code: ").strip()
        
        if not captcha_code:
            raise ValueError("CAPTCHA code cannot be empty")
        
        # Step 6: Find matching case type value
        case_type_value = None
        for text, value in case_type_options.items():
            if case_type.upper() in text.upper() or text.upper() in case_type.upper():
                case_type_value = value
                print(f"Matched case type '{case_type}' to '{text}' (value: {value})")
                break
        
        if not case_type_value:
            # If no match found, try exact match or use the input as-is
            if case_type in case_type_options.values():
                case_type_value = case_type
            else:
                print(f"Warning: Case type '{case_type}' not found in options. Using as-is.")
                case_type_value = case_type
        
        # Step 7: Prepare POST data with correct field names
        form_data = {
            '_token': csrf_token_value,
            'randomid': randomid_value,
            'case_type': case_type_value,
            'case_number': case_number,
            'year': filing_year,
            'captchaInput': captcha_code
        }
        
        print(f"Submitting form with data: case_type={case_type_value}, case_number={case_number}, year={filing_year}")
        
        # Step 8: Submit the form
        response = session.post(base_url, data=form_data, timeout=30)
        response.raise_for_status()
        
        # Step 9: Parse the response
        result_soup = BeautifulSoup(response.text, 'html.parser')
        
        # Check for error messages or invalid responses
        page_text = result_soup.get_text().lower()
        error_indicators = [
            "invalid captcha", "wrong captcha", "case not found", 
            "no record found", "invalid case", "case does not exist",
            "captcha does not match", "incorrect captcha"
        ]
        
        for indicator in error_indicators:
            if indicator in page_text:
                raise ValueError("Case not found or invalid CAPTCHA")
        
        # Check if we got a success response by looking for case details structure
        # The Delhi HC website returns JSON or structured data after successful search
        if "application/json" in response.headers.get('content-type', ''):
            # Handle JSON response
            import json
            try:
                json_data = response.json()
                parties = json_data.get('parties', 'Not Available')
                filing_date = json_data.get('filing_date', 'Not Available')
                next_hearing = json_data.get('next_hearing_date', 'Not Available')
                pdf_link = json_data.get('pdf_link', 'Not Available')
                raw_html = response.text
            except json.JSONDecodeError:
                raise ValueError("Invalid JSON response received")
        else:
            # Handle HTML response - extract case details from structured data
            # Store raw HTML for return
            raw_html = response.text
            
            # Initialize variables with "Not Available" as default
            parties = "Not Available"
            filing_date = "Not Available"
            next_hearing = "Not Available"
            pdf_link = "Not Available"
            
            # 1. Extract Parties' names
            try:
                petitioner = None
                respondent = None
                
                # Look for parties in tables or divs
                tables = result_soup.find_all('table')
                for table in tables:
                    rows = table.find_all('tr')
                    for row in rows:
                        cells = row.find_all(['td', 'th'])
                        if len(cells) >= 2:
                            label = cells[0].get_text(strip=True).lower()
                            value = cells[1].get_text(strip=True).strip()
                            
                            if any(keyword in label for keyword in ['petitioner', 'appellant', 'applicant']) and value:
                                petitioner = value
                            elif any(keyword in label for keyword in ['respondent', 'defendant', 'opposite party']) and value:
                                respondent = value
                
                # Also check for div elements containing party information
                if not petitioner or not respondent:
                    divs = result_soup.find_all('div')
                    for div in divs:
                        text = div.get_text(strip=True)
                        if 'petitioner' in text.lower() and ':' in text:
                            parts = text.split(':')
                            if len(parts) >= 2 and not petitioner:
                                petitioner = parts[1].strip()
                        elif 'respondent' in text.lower() and ':' in text:
                            parts = text.split(':')
                            if len(parts) >= 2 and not respondent:
                                respondent = parts[1].strip()
                
                # Concatenate parties in required format
                if petitioner and respondent:
                    parties = f"{petitioner} v. {respondent}"
                elif petitioner:
                    parties = f"{petitioner} v. Not Available"
                elif respondent:
                    parties = f"Not Available v. {respondent}"
            except Exception:
                parties = "Not Available"
            
            # 2. Extract Filing date
            try:
                filing_keywords = ['date of filing', 'filing date', 'filed on', 'registration date']
                
                # Check tables first
                tables = result_soup.find_all('table')
                for table in tables:
                    rows = table.find_all('tr')
                    for row in rows:
                        cells = row.find_all(['td', 'th'])
                        if len(cells) >= 2:
                            label = cells[0].get_text(strip=True).lower()
                            value = cells[1].get_text(strip=True).strip()
                            
                            if any(keyword in label for keyword in filing_keywords) and value:
                                filing_date = value
                                break
                    if filing_date != "Not Available":
                        break
                
                # If not found in tables, check divs and spans
                if filing_date == "Not Available":
                    for element in result_soup.find_all(['div', 'span', 'p']):
                        text = element.get_text(strip=True)
                        for keyword in filing_keywords:
                            if keyword in text.lower() and ':' in text:
                                parts = text.split(':')
                                if len(parts) >= 2:
                                    filing_date = parts[1].strip()
                                    break
                        if filing_date != "Not Available":
                            break
            except Exception:
                filing_date = "Not Available"
            
            # 3. Extract Next hearing date
            try:
                hearing_keywords = ['next date of hearing', 'next hearing date', 'next hearing', 'ndh', 'next date']
                
                # Check tables first
                tables = result_soup.find_all('table')
                for table in tables:
                    rows = table.find_all('tr')
                    for row in rows:
                        cells = row.find_all(['td', 'th'])
                        if len(cells) >= 2:
                            label = cells[0].get_text(strip=True).lower()
                            value = cells[1].get_text(strip=True).strip()
                            
                            if any(keyword in label for keyword in hearing_keywords) and value:
                                next_hearing = value
                                break
                    if next_hearing != "Not Available":
                        break
                
                # If not found in tables, check divs and spans
                if next_hearing == "Not Available":
                    for element in result_soup.find_all(['div', 'span', 'p']):
                        text = element.get_text(strip=True)
                        for keyword in hearing_keywords:
                            if keyword in text.lower() and ':' in text:
                                parts = text.split(':')
                                if len(parts) >= 2:
                                    next_hearing = parts[1].strip()
                                    break
                        if next_hearing != "Not Available":
                            break
            except Exception:
                next_hearing = "Not Available"
            
            # 4. Extract most recent order/judgment PDF link
            try:
                # Use targeted BeautifulSoup selector to find all PDF links
                pdf_links = result_soup.find_all("a", href=lambda x: x and x.lower().endswith(".pdf"))
                
                if pdf_links:
                    # Take the first PDF link (assuming first is most recent in reverse chronological order)
                    first_pdf = pdf_links[0]
                    href = first_pdf['href'].strip()
                    
                    # Ensure the PDF link is absolute
                    if href.startswith('/'):
                        pdf_link = f"https://delhihighcourt.nic.in{href}"
                    elif href.startswith('http'):
                        pdf_link = href
                    else:
                        pdf_link = f"https://delhihighcourt.nic.in/{href}"
                else:
                    pdf_link = "Not Available"
            except Exception:
                pdf_link = "Not Available"
        
        # If no structured data found, try regex patterns as fallback
        if parties == "Not Available":
            party_patterns = [
                r"petitioner[s]?\s*[:\-]\s*(.+?)(?=respondent|defendant|vs\.|\n|<br|$)",
                r"applicant[s]?\s*[:\-]\s*(.+?)(?=respondent|defendant|vs\.|\n|<br|$)", 
                r"appellant[s]?\s*[:\-]\s*(.+?)(?=respondent|defendant|vs\.|\n|<br|$)"
            ]
            
            for pattern in party_patterns:
                match = re.search(pattern, page_text, re.IGNORECASE | re.DOTALL)
                if match:
                    petitioner = match.group(1).strip()
                    parties = f"{petitioner} v. Not Available"
                    break
        
        if filing_date == "Not Available":
            filing_patterns = [
                r"filing\s+date\s*[:\-]\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
                r"date\s+of\s+filing\s*[:\-]\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
                r"filed\s+on\s*[:\-]\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})"
            ]
            
            for pattern in filing_patterns:
                match = re.search(pattern, page_text, re.IGNORECASE)
                if match:
                    filing_date = match.group(1)
                    break
        
        if next_hearing == "Not Available":
            hearing_patterns = [
                r"next\s+hearing\s*[:\-]\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
                r"next\s+date\s*[:\-]\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
                r"ndh\s*[:\-]\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})"
            ]
            
            for pattern in hearing_patterns:
                match = re.search(pattern, page_text, re.IGNORECASE)
                if match:
                    next_hearing = match.group(1)
                    break
        
        # Clean up CAPTCHA file
        try:
            os.remove(captcha_filename)
            print(f"Cleaned up {captcha_filename}")
        except Exception:
            pass
        
        return {
            "parties": parties,
            "filing_date": filing_date,
            "next_hearing": next_hearing,
            "pdf_link": pdf_link,
            "raw_html": raw_html
        }
        
    except requests.exceptions.RequestException as e:
        raise ConnectionError(f"Network error occurred: {str(e)}")
    except Exception as e:
        # Clean up CAPTCHA file on error
        try:
            os.remove("captcha.png")
        except Exception:
            pass
        
        if isinstance(e, (ValueError, ConnectionError)):
            raise
        else:
            raise ConnectionError(f"Unexpected error occurred: {str(e)}")


# Global session storage for web-based CAPTCHA handling
_web_sessions = {}

def prepare_delhi_hc_search(case_type: str, case_number: str, filing_year: str) -> Dict[str, Any]:
    """Prepare Delhi High Court search and return CAPTCHA data for web interface.
    
    Args:
        case_type: Type of case (e.g., "CRL.A.", "W.P.(C)", etc.)
        case_number: Case number as string
        filing_year: Filing year as string
        
    Returns:
        Dictionary containing:
        - captcha_url: URL to access the CAPTCHA image
        - session_id: Session identifier for completing the search
        
    Raises:
        ValueError: If form setup fails
        ConnectionError: If network issues occur
    """
    import uuid
    base_url = "https://delhihighcourt.nic.in/app/case-number"
    session = requests.Session()
    
    # Set a realistic user agent
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36'
    })
    
    try:
        # Step 1: Make initial GET request to get the form and hidden fields
        response = session.get(base_url, timeout=30)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Step 2: Extract Laravel CSRF token and randomid
        csrf_token = soup.find('input', {'name': '_token'})
        randomid_field = soup.find('input', {'name': 'randomid'})
        
        if not csrf_token or not csrf_token.get('value'):
            raise ValueError("CSRF token not found in form")
        if not randomid_field or not randomid_field.get('value'):
            raise ValueError("Random ID not found in form")
            
        csrf_token_value = csrf_token['value']
        randomid_value = randomid_field['value']
        
        # Step 3: Extract case type dropdown options
        case_type_select = soup.find('select', {'name': 'case_type'})
        
        case_type_options = {}
        if case_type_select:
            for option in case_type_select.find_all('option'):
                value = option.get('value', '')
                text = option.get_text(strip=True)
                if value and text:
                    case_type_options[text] = value
        else:
            raise ValueError("Case type dropdown not found")
        
        # Step 4: Find matching case type value
        case_type_value = None
        for text, value in case_type_options.items():
            if case_type.upper() in text.upper() or text.upper() in case_type.upper():
                case_type_value = value
                break
        
        if not case_type_value:
            if case_type in case_type_options.values():
                case_type_value = case_type
            else:
                case_type_value = case_type
        
        # Step 5: Download CAPTCHA image
        captcha_url = "https://delhihighcourt.nic.in/app/getCaptcha"
        captcha_response = session.get(captcha_url, timeout=15)
        captcha_response.raise_for_status()
        
        # Generate unique session ID
        session_id = str(uuid.uuid4())
        
        # Store session data for later use
        _web_sessions[session_id] = {
            'session': session,
            'csrf_token': csrf_token_value,
            'randomid': randomid_value,
            'case_type_value': case_type_value,
            'case_type': case_type,
            'case_number': case_number,
            'filing_year': filing_year,
            'captcha_image': captcha_response.content,
            'base_url': base_url
        }
        
        return {
            'captcha_url': f'/captcha/{session_id}.png',
            'session_id': session_id
        }
        
    except requests.exceptions.RequestException as e:
        raise ConnectionError(f"Network error occurred: {str(e)}")
    except Exception as e:
        raise ConnectionError(f"Unexpected error occurred: {str(e)}")


def fetch_case_details_web(case_type: str, case_number: str, filing_year: str, captcha_code: str, session_id: str = None) -> Dict[str, Any]:
    """Complete Delhi High Court case search using web-provided CAPTCHA.
    
    Args:
        case_type: Type of case (e.g., "CRL.A.", "W.P.(C)", etc.)
        case_number: Case number as string
        filing_year: Filing year as string
        captcha_code: CAPTCHA code entered by user
        session_id: Session ID from prepare_delhi_hc_search
        
    Returns:
        Dictionary containing:
        - parties: String with parties' names
        - filing_date: Filing date string or None
        - next_hearing: Next hearing date string or None  
        - pdf_link: Most recent PDF order/judgment link or None
        - raw_html: Complete HTML response
        
    Raises:
        ValueError: If case not found or invalid CAPTCHA
        ConnectionError: If network issues occur
    """
    # If no session_id provided, fall back to the original method
    if not session_id or session_id not in _web_sessions:
        return fetch_case_details(case_type, case_number, filing_year)
    
    session_data = _web_sessions[session_id]
    session = session_data['session']
    
    try:
        # Prepare POST data with correct field names
        form_data = {
            '_token': session_data['csrf_token'],
            'randomid': session_data['randomid'],
            'case_type': session_data['case_type_value'],
            'case_number': case_number,
            'year': filing_year,
            'captchaInput': captcha_code
        }
        
        # Submit the form
        response = session.post(session_data['base_url'], data=form_data, timeout=30)
        response.raise_for_status()
        
        # Parse the response (reuse the parsing logic from original function)
        result_soup = BeautifulSoup(response.text, 'html.parser')
        
        # Check for error messages
        page_text = result_soup.get_text().lower()
        error_indicators = [
            "invalid captcha", "wrong captcha", "case not found", 
            "no record found", "invalid case", "case does not exist",
            "captcha does not match", "incorrect captcha"
        ]
        
        for indicator in error_indicators:
            if indicator in page_text:
                raise ValueError("Case not found or invalid CAPTCHA")
        
        # Store raw HTML for return
        raw_html = response.text
        
        # Debug: Basic response info
        print(f"DEBUG: Parsing HTML response (length: {len(raw_html)})")
        
        # Check if we're dealing with a successful case details page
        if any(keyword in page_text for keyword in ['case details', 'case information', 'petitioner', 'respondent', 'appellant']):
            print("DEBUG: Found case-related keywords in response")
        else:
            print("DEBUG: No obvious case-related keywords found")
        
        # Initialize variables with "Not Available" as default
        parties = "Not Available"
        filing_date = "Not Available"
        next_hearing = "Not Available"
        pdf_link = "Not Available"
        
        # 1. Extract Parties' names using multiple strategies
        try:
            petitioner = None
            respondent = None
            
            # Strategy 1: Look for parties in tables
            tables = result_soup.find_all('table')
            print(f"DEBUG: Found {len(tables)} tables in response")
            
            for i, table in enumerate(tables):
                print(f"DEBUG: Checking table {i+1}")
                rows = table.find_all('tr')
                for j, row in enumerate(rows):
                    cells = row.find_all(['td', 'th'])
                    if len(cells) >= 2:
                        label = cells[0].get_text(strip=True).lower()
                        value = cells[1].get_text(strip=True).strip()

                        
                        if any(keyword in label for keyword in ['petitioner', 'appellant', 'applicant']) and value:
                            petitioner = value
                            print(f"DEBUG: Found petitioner: {petitioner}")
                        elif any(keyword in label for keyword in ['respondent', 'defendant', 'opposite party']) and value:
                            respondent = value
                            print(f"DEBUG: Found respondent: {respondent}")
            
            # Strategy 2: Look for span/strong tags with party labels
            if not petitioner or not respondent:
                print("DEBUG: Trying span/strong tag parsing")
                for tag in result_soup.find_all(['span', 'strong', 'b']):
                    text = tag.get_text(strip=True).lower()
                    if any(keyword in text for keyword in ['petitioner', 'appellant', 'applicant']):
                        # Look for the next sibling or parent containing the name
                        parent = tag.parent
                        if parent:
                            parent_text = parent.get_text(strip=True)
                            # Try to extract name after the keyword
                            parts = parent_text.split(':')
                            if len(parts) >= 2 and not petitioner:
                                petitioner = parts[1].strip()
                                print(f"DEBUG: Found petitioner via span/strong: {petitioner}")
                    elif any(keyword in text for keyword in ['respondent', 'defendant']):
                        parent = tag.parent
                        if parent:
                            parent_text = parent.get_text(strip=True)
                            parts = parent_text.split(':')
                            if len(parts) >= 2 and not respondent:
                                respondent = parts[1].strip()
                                print(f"DEBUG: Found respondent via span/strong: {respondent}")
            
            # Also check for div elements containing party information
            if not petitioner or not respondent:
                print("DEBUG: Checking divs for party information")
                divs = result_soup.find_all('div')
                for div in divs:
                    text = div.get_text(strip=True)
                    if 'petitioner' in text.lower() and ':' in text:
                        parts = text.split(':')
                        if len(parts) >= 2 and not petitioner:
                            petitioner = parts[1].strip()
                            print(f"DEBUG: Found petitioner in div: {petitioner}")
                    elif 'respondent' in text.lower() and ':' in text:
                        parts = text.split(':')
                        if len(parts) >= 2 and not respondent:
                            respondent = parts[1].strip()
                            print(f"DEBUG: Found respondent in div: {respondent}")
            
            # Strategy 3: Alternative text-based parsing with better patterns
            if not petitioner or not respondent:
                print("DEBUG: Trying alternative text-based parsing")
                all_text = result_soup.get_text()
                lines = all_text.split('\n')
                
                # Look for patterns like "Petitioner: Name" or "1. Name (Petitioner)"
                for line in lines:
                    line = line.strip()
                    if 'petitioner' in line.lower() and not petitioner:
                        # Pattern 1: "Petitioner: Name"
                        for sep in [':', '-', '=', '–']:
                            if sep in line:
                                parts = line.split(sep)
                                if len(parts) >= 2:
                                    candidate = parts[1].strip()
                                    # Clean up common suffixes/prefixes
                                    candidate = candidate.replace('(Petitioner)', '').replace('(petitioner)', '').strip()
                                    if candidate and len(candidate) > 3 and not candidate.isdigit():
                                        petitioner = candidate
                                        print(f"DEBUG: Found petitioner via text parsing: {petitioner}")
                                        break
                        
                        # Pattern 2: "Name (Petitioner)" or "1. Name"
                        if not petitioner and '(' in line and 'petitioner' in line.lower():
                            # Extract name before "(Petitioner)"
                            match_parts = line.split('(')
                            if len(match_parts) >= 2:
                                candidate = match_parts[0].strip()
                                # Remove leading numbers/dots
                                candidate = candidate.lstrip('0123456789. ').strip()
                                if candidate and len(candidate) > 3:
                                    petitioner = candidate
                                    print(f"DEBUG: Found petitioner via pattern matching: {petitioner}")
                    
                    elif 'respondent' in line.lower() and not respondent:
                        # Same logic for respondent
                        for sep in [':', '-', '=', '–']:
                            if sep in line:
                                parts = line.split(sep)
                                if len(parts) >= 2:
                                    candidate = parts[1].strip()
                                    candidate = candidate.replace('(Respondent)', '').replace('(respondent)', '').strip()
                                    if candidate and len(candidate) > 3 and not candidate.isdigit():
                                        respondent = candidate
                                        print(f"DEBUG: Found respondent via text parsing: {respondent}")
                                        break
                        
                        if not respondent and '(' in line and 'respondent' in line.lower():
                            match_parts = line.split('(')
                            if len(match_parts) >= 2:
                                candidate = match_parts[0].strip()
                                candidate = candidate.lstrip('0123456789. ').strip()
                                if candidate and len(candidate) > 3:
                                    respondent = candidate
                                    print(f"DEBUG: Found respondent via pattern matching: {respondent}")
            
            # Strategy 4: Look for common Delhi HC case title format "Name vs Name"
            if not petitioner or not respondent:
                print("DEBUG: Trying 'vs' pattern matching")
                all_text = result_soup.get_text()
                # Look for "Name vs Name" or "Name v. Name" patterns
                vs_patterns = [' vs ', ' v. ', ' V. ', ' VS ', ' v ', ' V ']
                for pattern in vs_patterns:
                    if pattern in all_text:
                        # Find lines containing the vs pattern
                        lines = all_text.split('\n')
                        for line in lines:
                            if pattern in line:
                                # Try to extract parties around 'vs'
                                parts = line.split(pattern)
                                if len(parts) == 2:
                                    candidate_petitioner = parts[0].strip()
                                    candidate_respondent = parts[1].strip()
                                    
                                    # Clean up and validate
                                    candidate_petitioner = candidate_petitioner.split('\t')[-1].strip()  # Remove tabs
                                    candidate_respondent = candidate_respondent.split('\t')[0].strip()   # Remove tabs
                                    
                                    if (len(candidate_petitioner) > 3 and len(candidate_respondent) > 3 and
                                        not candidate_petitioner.isdigit() and not candidate_respondent.isdigit()):
                                        if not petitioner:
                                            petitioner = candidate_petitioner
                                            print(f"DEBUG: Found petitioner via 'vs' pattern: {petitioner}")
                                        if not respondent:
                                            respondent = candidate_respondent
                                            print(f"DEBUG: Found respondent via 'vs' pattern: {respondent}")
                                        break
                        if petitioner and respondent:
                            break
            
            # Concatenate parties in required format
            if petitioner and respondent:
                parties = f"{petitioner} v. {respondent}"
            elif petitioner:
                parties = f"{petitioner} v. Not Available"
            elif respondent:
                parties = f"Not Available v. {respondent}"
            
            print(f"DEBUG: Final parties result: '{parties}'")
        except Exception as e:
            print(f"DEBUG: Exception in parties extraction: {e}")
            parties = "Not Available"
        
        # 2. Extract Filing date with comprehensive strategies
        try:
            filing_keywords = ['date of filing', 'filing date', 'filed on', 'registration date', 'date filed', 'institution date']
            
            # Strategy 1: Check tables first
            tables = result_soup.find_all('table')
            for table in tables:
                rows = table.find_all('tr')
                for row in rows:
                    cells = row.find_all(['td', 'th'])
                    if len(cells) >= 2:
                        label = cells[0].get_text(strip=True).lower()
                        value = cells[1].get_text(strip=True).strip()

                        
                        if any(keyword in label for keyword in filing_keywords) and value:
                            # Validate date format
                            if any(char.isdigit() for char in value):
                                filing_date = value
                                print(f"DEBUG: Found filing date in table: {filing_date}")
                                break
                if filing_date != "Not Available":
                    break
            
            # Strategy 2: Check divs, spans, and paragraphs
            if filing_date == "Not Available":
                for element in result_soup.find_all(['div', 'span', 'p', 'td']):
                    text = element.get_text(strip=True)
                    for keyword in filing_keywords:
                        if keyword in text.lower() and ':' in text:
                            parts = text.split(':')
                            if len(parts) >= 2:
                                candidate = parts[1].strip()
                                if any(char.isdigit() for char in candidate) and len(candidate) < 50:
                                    filing_date = candidate
                                    print(f"DEBUG: Found filing date via element: {filing_date}")
                                    break
                    if filing_date != "Not Available":
                        break
            
            # Strategy 3: Look for date patterns in all text
            if filing_date == "Not Available":
                import re
                all_text = result_soup.get_text()
                # Look for common date patterns near filing keywords
                date_patterns = [
                    r'(?:filing|filed).*?(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
                    r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}).*?(?:filing|filed)',
                    r'(?:date.*?filing|filing.*?date).*?(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
                ]
                
                for pattern in date_patterns:
                    matches = re.findall(pattern, all_text, re.IGNORECASE)
                    if matches:
                        # Take the first reasonable date match
                        for match in matches:
                            if '/' in match or '-' in match:
                                filing_date = match
                                print(f"DEBUG: Found filing date via regex: {filing_date}")
                                break
                        if filing_date != "Not Available":
                            break
        except Exception as e:
            print(f"DEBUG: Exception in filing date extraction: {e}")
            filing_date = "Not Available"
        
        # 3. Extract Next hearing date with comprehensive strategies
        try:
            hearing_keywords = ['next date of hearing', 'next hearing date', 'next hearing', 'ndh', 'next date', 'hearing date', 'next listed']
            
            # Strategy 1: Check tables first
            tables = result_soup.find_all('table')
            for table in tables:
                rows = table.find_all('tr')
                for row in rows:
                    cells = row.find_all(['td', 'th'])
                    if len(cells) >= 2:
                        label = cells[0].get_text(strip=True).lower()
                        value = cells[1].get_text(strip=True).strip()

                        
                        if any(keyword in label for keyword in hearing_keywords) and value:
                            # Validate date format
                            if any(char.isdigit() for char in value):
                                next_hearing = value
                                print(f"DEBUG: Found next hearing in table: {next_hearing}")
                                break
                if next_hearing != "Not Available":
                    break
            
            # Strategy 2: Check divs, spans, and paragraphs
            if next_hearing == "Not Available":
                for element in result_soup.find_all(['div', 'span', 'p', 'td']):
                    text = element.get_text(strip=True)
                    for keyword in hearing_keywords:
                        if keyword in text.lower() and ':' in text:
                            parts = text.split(':')
                            if len(parts) >= 2:
                                candidate = parts[1].strip()
                                if any(char.isdigit() for char in candidate) and len(candidate) < 50:
                                    next_hearing = candidate
                                    print(f"DEBUG: Found next hearing via element: {next_hearing}")
                                    break
                    if next_hearing != "Not Available":
                        break
            
            # Strategy 3: Look for date patterns near hearing keywords
            if next_hearing == "Not Available":
                import re
                all_text = result_soup.get_text()
                # Look for common date patterns near hearing keywords
                hearing_patterns = [
                    r'(?:next.*?hearing|hearing.*?date).*?(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
                    r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}).*?(?:next.*?hearing|hearing)',
                    r'(?:ndh|next date).*?(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
                ]
                
                for pattern in hearing_patterns:
                    matches = re.findall(pattern, all_text, re.IGNORECASE)
                    if matches:
                        # Take the first reasonable date match
                        for match in matches:
                            if '/' in match or '-' in match:
                                next_hearing = match
                                print(f"DEBUG: Found next hearing via regex: {next_hearing}")
                                break
                        if next_hearing != "Not Available":
                            break
        except Exception as e:
            print(f"DEBUG: Exception in next hearing extraction: {e}")
            next_hearing = "Not Available"
        
        # 4. Extract most recent order/judgment PDF link
        try:
            # Use targeted BeautifulSoup selector to find all PDF links
            pdf_links = result_soup.find_all("a", href=lambda x: x and x.lower().endswith(".pdf"))
            print(f"DEBUG: Found {len(pdf_links)} PDF links")
            
            if pdf_links:
                # Take the first PDF link (assuming first is most recent in reverse chronological order)
                first_pdf = pdf_links[0]
                href = first_pdf['href'].strip()
                print(f"DEBUG: Raw PDF href: {href}")
                
                # Ensure the PDF link is absolute
                if href.startswith('/'):
                    pdf_link = f"https://delhihighcourt.nic.in{href}"
                elif href.startswith('http'):
                    pdf_link = href
                else:
                    pdf_link = f"https://delhihighcourt.nic.in/{href}"
                print(f"DEBUG: Final PDF link: {pdf_link}")
            else:
                pdf_link = "Not Available"
                print("DEBUG: No PDF links found")
        except Exception as e:
            print(f"DEBUG: Exception in PDF extraction: {e}")
            pdf_link = "Not Available"
        
        # Clean up session data
        try:
            del _web_sessions[session_id]
        except Exception:
            pass
        
        # Debug: Print final extracted data
        print(f"DEBUG: Final extracted data:")
        print(f"  Parties: '{parties}'")
        print(f"  Filing Date: '{filing_date}'")
        print(f"  Next Hearing: '{next_hearing}'")
        print(f"  PDF Link: '{pdf_link}'")
        
        return {
            "parties": parties,
            "filing_date": filing_date,
            "next_hearing": next_hearing,
            "pdf_link": pdf_link,
            "raw_html": raw_html
        }
        
    except requests.exceptions.RequestException as e:
        raise ConnectionError(f"Network error occurred: {str(e)}")
    except Exception as e:
        if isinstance(e, (ValueError, ConnectionError)):
            raise
        else:
            raise ConnectionError(f"Unexpected error occurred: {str(e)}")
