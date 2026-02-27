# Life Hacker by Anurag

A consulting interview prep app with habit tracking, Daily Focus, CRM Kanban, case analytics, behavioral stories, and issue trees.

## Local development

```bash
pip install -r requirements.txt
cp .env.example .env   # optional: for SECRET_KEY, etc.
python app.py
```

Open **http://127.0.0.1:5000** (use 127.0.0.1, not localhost, on macOS).

---

## Deploy to the web (Render)

Deploy so friends can access it at a public URL.

### 1. Push your code to GitHub

```bash
cd /Users/anuragterala/Downloads/flask_app
git init
git add .
git commit -m "Initial commit"
# Create a repo at github.com, then:
git remote add origin https://github.com/YOUR_USERNAME/life-hacker.git
git push -u origin main
```

### 2. Deploy on Render

1. Go to [render.com](https://render.com) and sign up (free).
2. Click **New** → **Web Service**.
3. Connect your GitHub repo (`life-hacker` or whatever you named it).
4. Configure:
   - **Name:** `life-hacker` (or any name)
   - **Environment:** `Python 3`
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `gunicorn app:app`
5. Under **Environment**, add:
   - `SECRET_KEY` = any random string (e.g. run `python -c "import secrets; print(secrets.token_hex(32))"` and paste it)
6. Click **Create Web Service**.

After a few minutes, Render will give you a URL like `https://life-hacker-xxxx.onrender.com`. Share that with your friends.

### Notes

- **Free tier:** The app may sleep after ~15 minutes of inactivity; the first visit after that can take 30–60 seconds to wake up.
- **Data:** Each deploy resets the SQLite database (data is ephemeral). For long-term data, you’d need to add PostgreSQL later.
