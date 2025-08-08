#!/usr/bin/env python3
"""
Extract and analyze the form from the Delhi High Court case number page
"""

from bs4 import BeautifulSoup

def extract_form_details():
    """Extract form details from the saved HTML"""
    
    with open('case_page_judgments_case_number.html', 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    soup = BeautifulSoup(html_content, 'html.parser')
    
    # Find the form
    form = soup.find('form', {'id': 'search1'})
    
    if not form:
        print("❌ Form with id 'search1' not found")
        return
    
    print("✅ Found form with id 'search1'")
    print(f"Action: {form.get('action')}")
    print(f"Method: {form.get('method')}")
    print()
    
    # Extract all form elements
    print("🔍 Form Elements:")
    print("=" * 50)
    
    # Find all inputs
    inputs = form.find_all('input')
    print(f"Input fields: {len(inputs)}")
    for i, inp in enumerate(inputs, 1):
        name = inp.get('name', 'No name')
        input_type = inp.get('type', 'text')
        placeholder = inp.get('placeholder', '')
        value = inp.get('value', '')
        print(f"  {i}. Input: name='{name}', type='{input_type}', placeholder='{placeholder}', value='{value[:50]}...'")
    
    print()
    
    # Find all selects
    selects = form.find_all('select')
    print(f"Select fields: {len(selects)}")
    for i, sel in enumerate(selects, 1):
        name = sel.get('name', 'No name')
        sel_id = sel.get('id', 'No id')
        options = sel.find_all('option')
        print(f"  {i}. Select: name='{name}', id='{sel_id}', options={len(options)}")
        
        # Show first few options
        if options:
            print(f"     Sample options:")
            for j, opt in enumerate(options[:5]):
                value = opt.get('value', '')
                text = opt.get_text(strip=True)
                print(f"       - value='{value}', text='{text}'")
            if len(options) > 5:
                print(f"       ... and {len(options) - 5} more options")
    
    print()
    
    # Find any hidden fields
    hidden_inputs = form.find_all('input', {'type': 'hidden'})
    print(f"Hidden fields: {len(hidden_inputs)}")
    for i, inp in enumerate(hidden_inputs, 1):
        name = inp.get('name', 'No name')
        value = inp.get('value', '')
        print(f"  {i}. Hidden: name='{name}', value='{value[:50]}...'")
    
    print()
    
    # Look for CAPTCHA elements
    print("🔒 CAPTCHA Elements:")
    print("=" * 50)
    
    # Look for CAPTCHA images within the form
    captcha_imgs = form.find_all('img')
    print(f"Images in form: {len(captcha_imgs)}")
    for i, img in enumerate(captcha_imgs, 1):
        src = img.get('src', '')
        alt = img.get('alt', '')
        img_id = img.get('id', '')
        print(f"  {i}. Image: src='{src}', alt='{alt}', id='{img_id}'")
    
    # Look for CAPTCHA input fields
    captcha_fields = form.find_all('input', lambda tag: 'captcha' in str(tag).lower())
    print(f"CAPTCHA input fields: {len(captcha_fields)}")
    for i, inp in enumerate(captcha_fields, 1):
        name = inp.get('name', 'No name')
        placeholder = inp.get('placeholder', '')
        print(f"  {i}. CAPTCHA input: name='{name}', placeholder='{placeholder}'")
    
    print()
    print("🎯 SUMMARY:")
    print("=" * 50)
    
    # Provide actionable summary
    case_type_field = form.find('select', {'name': 'case_type'}) or form.find('select', {'id': 'case_type'})
    case_number_field = form.find('input', {'name': 'case_number'})
    year_field = form.find('select', {'name': 'year'}) or form.find('select', {'id': 'year'})
    captcha_input = form.find('input', {'name': 'captchaInput'})
    
    print(f"✅ Case Type field: {'Found' if case_type_field else 'NOT FOUND'}")
    if case_type_field:
        print(f"   name='{case_type_field.get('name')}', id='{case_type_field.get('id')}'")
    
    print(f"✅ Case Number field: {'Found' if case_number_field else 'NOT FOUND'}")
    if case_number_field:
        print(f"   name='{case_number_field.get('name')}', placeholder='{case_number_field.get('placeholder')}'")
    
    print(f"✅ Year field: {'Found' if year_field else 'NOT FOUND'}")
    if year_field:
        print(f"   name='{year_field.get('name')}', id='{year_field.get('id')}'")
    
    print(f"✅ CAPTCHA input: {'Found' if captcha_input else 'NOT FOUND'}")
    if captcha_input:
        print(f"   name='{captcha_input.get('name')}'")
    
    # Check for submit button
    submit_btn = form.find('input', {'type': 'submit'}) or form.find('button', {'type': 'submit'})
    print(f"✅ Submit button: {'Found' if submit_btn else 'NOT FOUND'}")
    if submit_btn:
        print(f"   name='{submit_btn.get('name')}', value='{submit_btn.get('value')}'")

if __name__ == "__main__":
    extract_form_details()
