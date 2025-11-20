# SecureBox – Online Code Execution & Evaluation Platform

SecureBox is a web-based platform designed to securely execute user-submitted code inside an isolated sandbox environment.  
It uses a FastAPI backend, a Windows sandbox runner, and a React-based frontend.

---

## 🚀 Features
- Secure isolated execution  
- Automatic submission & result handling  
- Timeout-protected code execution  
- Modern React UI  
- Clean API structure  
- Easy to extend  

---

## 📁 Project Structure

```
SecureBox/
│
├── Backend/
│   ├── main.py                # FastAPI application entry point
│   ├── sandbox_worker.py      # Executes code safely inside isolated sandbox
│   ├── requirements.txt       # Backend Python dependencies
│   └── ...                    # Other backend helper files / routes
│
├── Frontend/
│   ├── src/
│   │   ├── App.js             # Main React component & layout
│   │   ├── components/        # UI components (Editor, Output, Navbar)
│   │   ├── api/
│   │   │   └── submit.js      # Sends code to backend API
│   │   └── ...                # Other frontend files
│   ├── package.json           # Frontend dependencies & scripts
│   └── ...                    # React configuration files
│
├── .gitignore                 # Files ignored by Git (node_modules, .env, etc.)
└── SampleCode.txt             # Example code file for testing execution
```

---

## 🧠 How It Works (Short Overview)

1. **User writes code** in the editor and clicks **Run**.  
2. Frontend sends the program to backend (`submit.js`).  
3. Backend generates a submission ID and runs the code in `sandbox_worker.py`.  
4. The sandbox executes the program inside a temporary directory.  
5. The result (output/error/time) is returned to the frontend.  

---

## 🛠 Tech Stack
- **Frontend:** React  
- **Backend:** FastAPI (Python)  
- **Execution:** Windows Sandbox Worker (subprocess)  
- **Other:** UUID-based submission tracking  

---

## 👨‍💻 Team Information

| Role | Name |
|------|------|
| **Team Lead (Main Logic + IPC Integration in OS)** | **Nivedan Belwal** |
| **Backend API Handling** | **Rachit Singh** |
| **Frontend Development** | **Sneha** |
| **UI/UX & Documentation** | **Rashi Negi** |

---

## 📦 Installation Guide

### 🔧 Backend Setup
```bash
cd Backend
pip install -r requirements.txt
uvicorn main:app --reload
```

### 🎨 Frontend Setup
```bash
cd Frontend
npm install
npm start
```

---
*This project is for learning purpose only*

