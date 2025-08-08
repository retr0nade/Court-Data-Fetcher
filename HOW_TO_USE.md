# 🔧 How to Use the Court Data Fetcher

## ⚠️ **IMPORTANT: CAPTCHA Workflow**

The Delhi High Court scraper **requires manual CAPTCHA solving**. Here's the correct process:

### **Step-by-Step Process:**

1. **Start the Flask App**
   ```bash
   cd court_data_fetcher
   python app.py
   ```
   ▶️ **Keep this terminal window open and visible!**

2. **Open Website**
   - Go to: http://localhost:5000
   - Select "Delhi High Court"
   - Fill in your case details
   - Click "Search Case"

3. **Watch the Terminal!** 👀
   - The browser will show "loading" or may appear to hang
   - **Look at your terminal window** where Flask is running
   - You'll see:
     ```
     Fetching case search form...
     Extracted CSRF token: ...
     CAPTCHA saved as 'captcha.png'
     
     Please check the CAPTCHA image file 'captcha.png' and enter the code below:
     Enter CAPTCHA code: 
     ```

4. **Solve the CAPTCHA**
   - Open the file `captcha.png` (in the court_data_fetcher folder)
   - Type the CAPTCHA code in the **terminal** (not the browser)
   - Press Enter

5. **Get Results**
   - The search will complete
   - Browser will show the results page

---

## 🐛 **Common Issues & Solutions**

### **"Website hangs when I click search"**
- ✅ **Solution**: Check the terminal - CAPTCHA prompt is waiting for input

### **"Nothing happens after I click search"**
- ✅ **Solution**: The Flask app terminal is waiting for CAPTCHA input
- Look for the prompt: `Enter CAPTCHA code:`

### **"I can't find captcha.png"**
- ✅ **Check**: `court_data_fetcher/captcha.png` 
- ✅ **Backup**: Use any image viewer to open it

### **"Invalid CAPTCHA error"**
- ✅ **Solution**: Try again - CAPTCHAs can be hard to read
- ✅ **Tip**: Enter exactly what you see (case-sensitive)

---

## 🎯 **Quick Test**

1. Start Flask: `python app.py`
2. Open: http://localhost:5000
3. Select: Delhi High Court
4. Enter: Case Type=W.P.(C), Number=1234, Year=2023
5. Click: Search Case
6. **Switch to terminal** and enter CAPTCHA
7. View results!

---

## 💡 **Pro Tips**

- **Keep terminal visible** while using the website
- **CAPTCHA appears in terminal**, not browser
- **Wait for prompts** - don't refresh the browser
- **Real case numbers** work better than test numbers
- **Try different case types** if one doesn't work

---

## 🔄 **If It Still Doesn't Work**

1. **Check internet connection**
2. **Try the website manually**: https://delhihighcourt.nic.in/app/case-number
3. **Restart Flask app**: Ctrl+C, then `python app.py` again
4. **Use eCourts instead**: Select "eCourts (General)" for automated search

---

**The system is working correctly - you just need to watch the terminal for CAPTCHA prompts! 🎉**
