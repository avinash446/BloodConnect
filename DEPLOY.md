> **Render use madtha iddre `DEPLOY_RENDER.md` odi** (permanent database, admin auto-create, email verification).

# BloodConnect – Website link

## Website link (FREE, PythonAnywhere – MySQL support ide)
Link hege irutte: `https://YOURNAME.pythonanywhere.com`  (https automatic)

1. https://www.pythonanywhere.com → "Beginner" (free) account create madi. Username = link alli baruva hesaru.
2. **Files** tab → "Upload a file" → BloodConnect.zip upload. **Consoles → Bash** open madi:
   ```
   unzip BloodConnect.zip
   cd BloodConnect
   mkvirtualenv bcenv --python=python3.10
   pip install -r requirements.txt
   ```
3. **Databases** tab → MySQL password set madi → database create madi, hesaru `bloodconnect`
   (full name `YOURNAME$bloodconnect` aagutte). Host: `YOURNAME.mysql.pythonanywhere-services.com`
4. Bash alli tables create madi:
   ```
   export DB_HOST=YOURNAME.mysql.pythonanywhere-services.com
   export DB_USER=YOURNAME
   export DB_PASSWORD=your_mysql_password
   export DB_NAME='YOURNAME$bloodconnect'
   python database.py        # admin email/password kEltade
   python seed_demo.py       # optional demo data
   ```
5. **Web** tab → "Add a new web app" → *Manual configuration* → Python 3.10.
   - Source code & Working directory: `/home/YOURNAME/BloodConnect`
   - Virtualenv: `/home/YOURNAME/.virtualenvs/bcenv`
   - **WSGI configuration file** open madi, ella delete madi idu haaki:
     ```python
     import os, sys
     sys.path.insert(0, "/home/YOURNAME/BloodConnect")
     os.environ["DB_HOST"] = "YOURNAME.mysql.pythonanywhere-services.com"
     os.environ["DB_USER"] = "YOURNAME"
     os.environ["DB_PASSWORD"] = "your_mysql_password"
     os.environ["DB_NAME"] = "YOURNAME$bloodconnect"
     os.environ["SECRET_KEY"] = "any-long-random-text-here"
     os.environ["FORCE_HTTPS"] = "1"
     os.environ["FLASK_DEBUG"] = "0"
     from wsgi import application
     ```
   - **Static files**: URL `/static/` → Directory `/home/YOURNAME/BloodConnect/static`
6. Green **Reload** button nokku → `https://YOURNAME.pythonanywhere.com` open aagutte. Ee link yaarige beku share madbahudu.

Note: free account 3 months-ge once "Run until 3 months from today" button click madbeku (site off aagbaradu andre).

## Local alli run madodu (hage ide)
`python app.py` → http://127.0.0.1:5000
