# ⚡ QUICK START GUIDE (Windows)

## 🚀 5-Minute Setup

### Step 1: Check Prerequisites (1 min)

```powershell
# Open PowerShell and verify installations
node --version    # Should be 18.0.0 or higher
npm --version     # Should be 9.0.0 or higher
python --version  # Should be 3.8 or higher
```

❌ **Missing something?** Download from:
- Node.js: https://nodejs.org (LTS 18+)
- Python: https://python.org (3.8+)

### Step 2: Frontend Setup (2 min)

```powershell
# Navigate to frontend directory
cd frontend

# Install dependencies
npm install

# Create environment file
Copy-Item .env.example .env.local

# OR manually create .env.local with:
# NEXT_PUBLIC_API_URL=http://localhost:5000
```

### Step 3: Backend Setup (1 min)

```powershell
# In root directory (new PowerShell window)
# Install Python dependencies
pip install -r requirements.txt

# Build C engine (if you have Make installed)
# Otherwise skip this step, backend will handle it
make build
```

### Step 4: Start Development (1 min)

**Terminal 1 - Frontend:**
```powershell
cd frontend
npm run dev
```

**Terminal 2 - Backend:**
```powershell
python server.py
```

### Step 5: Access the App

🌐 Open browser: **http://localhost:3000**

Done! 🎉

---

## 📋 Installation Issues?

### Node.js not found
```powershell
# Reinstall Node.js from https://nodejs.org
# Restart PowerShell after installation
```

### npm install fails
```powershell
# Clear npm cache
npm cache clean --force

# Delete node_modules and try again
rmdir -Force -Recurse node_modules
npm install
```

### Python not found
```powershell
# Add Python to PATH
# Open "Environment Variables" → Edit → Add Python install path
# OR reinstall with "Add to PATH" checked
```

### Port 3000 already in use
```powershell
# Find and kill process on port 3000
netstat -ano | findstr :3000
taskkill /PID <PID> /F
```

### Port 5000 already in use
```powershell
# Find and kill process on port 5000
netstat -ano | findstr :5000
taskkill /PID <PID> /F
```

---

## 🔧 Common Commands

```powershell
# Frontend commands
cd frontend
npm run dev          # Start development server
npm run build        # Build for production
npm start            # Start production server
npm run lint         # Check code quality

# Backend commands
python server.py     # Start backend server
make build          # Build C engine
python -m pytest    # Run tests (if available)
```

---

## 🌐 Project URLs

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:5000
- **API Docs**: Check `server.py` for endpoints

---

## 📝 First Steps

1. ✅ Open http://localhost:3000
2. ✅ Click "URL Analyzer"
3. ✅ Enter a URL (e.g., `google.com`)
4. ✅ Click "Analyze"
5. ✅ See results in real-time

---

## 🎯 Next Steps

### For Development
- Check `frontend/README.md` for details
- Explore components in `frontend/src/components/`
- Modify Tailwind config in `frontend/tailwind.config.ts`

### For Deployment
- See `DEPLOYMENT_GUIDE.md`
- Build production bundle: `npm run build`
- Deploy to Vercel/AWS/Azure

### For Customization
- Edit colors in `frontend/tailwind.config.ts`
- Modify API calls in `frontend/src/lib/api.ts`
- Update backend URL in `.env.local`

---

## 🆘 Still Having Issues?

1. Check browser console (F12) for errors
2. Check terminal output for stack traces
3. Verify ports 3000 and 5000 are available
4. Clear browser cache (Ctrl+Shift+Del)
5. Try restarting both servers

---

## 📧 Contact

**Samarth**
- Email: samarth123mahesh@gmail.com
- Phone: +91 8970440622

---

## 🎓 Learn More

- **Frontend Docs**: `frontend/README.md`
- **Implementation**: `IMPLEMENTATION_SUMMARY.md`
- **Deployment**: `DEPLOYMENT_GUIDE.md`
- **Original README**: `README.md`

---

**Happy hacking! 🔒🚀**
