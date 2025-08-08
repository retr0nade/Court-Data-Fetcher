#!/usr/bin/env python3
"""
Debug script to test case retrieval functionality
"""

import sys
import traceback

def test_delhi_hc_connection():
    """Test basic connection to Delhi HC website"""
    try:
        import requests
        print("🔍 Testing Delhi High Court website connection...")
        
        response = requests.get("https://delhihighcourt.nic.in/app/case-number", timeout=10)
        print(f"✅ Connection successful! Status: {response.status_code}")
        print(f"📄 Response size: {len(response.text)} characters")
        
        if "case_type" in response.text and "_token" in response.text:
            print("✅ Form structure looks correct")
            return True
        else:
            print("❌ Form structure may have changed")
            return False
            
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        return False

def test_scraper_function():
    """Test the scraper function with minimal parameters"""
    try:
        print("\n🔧 Testing scraper function...")
        from scraper import fetch_case_details
        
        # This will fail at CAPTCHA stage, but we can see if the initial setup works
        try:
            result = fetch_case_details("W.P.(C)", "1234", "2023")
            print("✅ Function executed successfully")
            return True
        except ValueError as e:
            if "captcha" in str(e).lower():
                print("✅ Function works - stopped at CAPTCHA (expected)")
                return True
            else:
                print(f"❌ Function failed with: {e}")
                return False
        except Exception as e:
            print(f"❌ Unexpected error: {e}")
            traceback.print_exc()
            return False
            
    except ImportError as e:
        print(f"❌ Import error: {e}")
        return False

def main():
    print("=" * 60)
    print("DEBUGGING CASE RETRIEVAL SYSTEM")
    print("=" * 60)
    
    # Test 1: Basic connection
    connection_ok = test_delhi_hc_connection()
    
    # Test 2: Scraper function
    if connection_ok:
        scraper_ok = test_scraper_function()
    else:
        print("\n⚠️ Skipping scraper test due to connection issues")
        scraper_ok = False
    
    print("\n" + "=" * 60)
    print("DIAGNOSIS:")
    print("=" * 60)
    
    if connection_ok and scraper_ok:
        print("✅ System appears to be working correctly!")
        print("💡 The issue might be:")
        print("   - CAPTCHA solving (user needs to enter correct code)")
        print("   - Specific case not found")
        print("   - Website temporarily down")
    elif connection_ok and not scraper_ok:
        print("⚠️ Connection works but scraper has issues")
        print("💡 Check the detailed error above")
    elif not connection_ok:
        print("❌ Basic connection to Delhi HC website failed")
        print("💡 Possible causes:")
        print("   - Internet connection issues")
        print("   - Website is down/blocked")
        print("   - Firewall/proxy blocking")
    
    print("\n🔧 Next steps:")
    print("   1. Try the website manually: https://delhihighcourt.nic.in/app/case-number")
    print("   2. Check your internet connection")
    print("   3. Try searching with a real case number")

if __name__ == "__main__":
    main()
