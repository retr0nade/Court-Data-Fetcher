# Court Data Fetcher - Usage Guide

## 🚀 **Getting Started**

### **1. Start the Application**
```bash
cd court_data_fetcher
python app.py
```

The website will be available at: **http://localhost:5000**

---

## 🌐 **Website Features**

### **Homepage (Step-by-Step Interface)**

1. **Select Court System**
   - **eCourts (General)**: Traditional eCourts portal
   - **Delhi High Court**: Live data with CAPTCHA ✨

2. **Fill Case Details**
   - Choose case type from dropdown
   - Enter case number
   - Enter filing year

3. **Submit Search**
   - For Delhi HC: You'll be prompted to solve a CAPTCHA
   - For eCourts: Direct search

---

## 🏛️ **Court Systems Supported**

### **1. eCourts (General)**
- **Case Types**: CIVIL, CRIMINAL
- **Features**: Automated browser-based search
- **Data Source**: eCourts High Court Services

### **2. Delhi High Court** ⭐
- **Case Types**: W.P.(C), CRL.A., CRL.M., FAO, ARB.P., etc.
- **Features**: Live CAPTCHA-based search
- **Data Source**: Official Delhi High Court website
- **Special**: Real-time data from https://delhihighcourt.nic.in

---

## 📋 **Example Usage**

### **Delhi High Court Search:**
1. Select "Delhi High Court"
2. Choose case type: `W.P.(C)`
3. Enter case number: `1234`
4. Enter filing year: `2023`
5. Click "Search Case"
6. **CAPTCHA will be downloaded** as `captcha.png`
7. **Check the terminal** - you'll be prompted to enter the CAPTCHA code
8. Enter the code and press Enter
9. View results on the website!

### **eCourts Search:**
1. Select "eCourts (General)"
2. Choose case type: `CIVIL`
3. Enter case number: `1234`
4. Enter filing year: `2023`
5. Click "Search Case"
6. Results will appear automatically

---

## 🎨 **Website Interface**

### **Modern Design Features:**
- ✅ **Responsive**: Works on desktop, tablet, and mobile
- ✅ **Interactive**: Smooth animations and transitions
- ✅ **Professional**: Clean, modern Bootstrap 5 design
- ✅ **User-Friendly**: Step-by-step guided interface
- ✅ **Informative**: Clear instructions and status indicators

### **Results Page Features:**
- 📊 **Comprehensive**: All case details in organized sections
- 📱 **Mobile-Friendly**: Optimized for all screen sizes
- 🖨️ **Printable**: Print-friendly formatting
- 📋 **Copy-to-Clipboard**: Easy sharing of case details
- 🔄 **Refresh**: Live data refresh for Delhi HC

---

## 🛠️ **Technical Details**

### **Backend:**
- **Flask**: Python web framework
- **BeautifulSoup**: HTML parsing
- **Requests**: HTTP client for web scraping
- **SQLite**: Local database for query logging

### **Frontend:**
- **Bootstrap 5**: Modern CSS framework
- **Bootstrap Icons**: Professional iconography
- **Vanilla JavaScript**: Interactive functionality
- **Responsive Design**: Mobile-first approach

### **Data Sources:**
- **Delhi HC**: https://delhihighcourt.nic.in/app/case-number
- **eCourts**: https://hcservices.ecourts.gov.in/hcservices/

---

## 🔧 **Troubleshooting**

### **Common Issues:**

1. **CAPTCHA Not Working (Delhi HC)**
   - Check that `captcha.png` is downloaded
   - Enter CAPTCHA exactly as shown (case-sensitive)
   - Try refreshing and getting a new CAPTCHA

2. **Case Not Found**
   - Verify case type, number, and year
   - Try different case type variations
   - Check if case exists on the court website

3. **Website Not Loading**
   - Ensure Flask app is running: `python app.py`
   - Check URL: http://localhost:5000
   - Verify all dependencies are installed

### **Dependencies:**
```bash
pip install Flask requests beautifulsoup4 python-dotenv
```

---

## 📞 **Support**

- **Website**: Running at http://localhost:5000
- **Data**: Sourced from official court websites
- **Accuracy**: Always verify important details with the court
- **Legal**: This is an independent service, not affiliated with any court

---

## 🎯 **Quick Test**

Try this sample search:
- **Court**: Delhi High Court
- **Case Type**: W.P.(C)
- **Case Number**: 1234
- **Year**: 2023

*Note: This may not return actual case data, but will test the complete workflow including CAPTCHA handling.*

---

**Enjoy using the Court Data Fetcher! 🚀**
