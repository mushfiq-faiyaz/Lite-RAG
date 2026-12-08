# New Clinic Setup Guide

This guide walks you through setting up a brand-new clinic from start to finish. You do **not** need to know how to code—just follow each step in order.

---

## Step 1: Copy the Folder & Remove the Old Clinic's Data

1. **Copy the whole project folder** and rename the new copy after the new clinic (for example, `Oakwood Dental Bot`).
2. Open the new folder and **delete these 3 things**:
   - **`.git` folder** (this may be hidden—turn on "Hidden items" in File Explorer to see it). Deleting it removes the old GitHub link so you don't accidentally overwrite the previous clinic.
   - **Everything inside the `docs` folder** (keep the empty `docs` folder itself).
   - **The entire `chroma_db` folder** (this holds the old clinic's searchable knowledge).

---

## Step 2: Add the New Clinic's Documents

1. Put the new clinic's information files into the **`docs`** folder.
2. Accepted file types: **`.txt`** or **`.pdf`** (for example: `treatments.txt`, `fees.txt`, `team.txt`, `policies.pdf`, `faq.txt`).
3. Make sure the documents are up to date with the new clinic's treatments, prices, team bios, and policies.

---

## Step 3: Edit the Clinic Settings File (`client_config.py`)

Open **`client_config.py`** in Notepad, VS Code, or any text editor.
This is the **only** code file you need to edit. Every section has a plain-English heading and comment explaining what to put there:

1. **Clinic Identity & Contact Details**:
   - `CLINIC_ID` (short lowercase ID with underscores, e.g. `"oakwood_dental"`)
   - `CLIENT_NAME` (the clinic's display name)
   - `CLINIC_CITY` (the city/town shown on the test page)
   - `CLINIC_PHONE`, `CLINIC_EMAIL`, `CLINIC_ADDRESS`
2. **Booking & Privacy Links**:
   - `BOOKING_URL` (their online booking link, or `""` if they don't have one—when left empty, patients go straight to the booking request form; when set, patients first choose between **"Book online"** and **"Ask the clinic to contact me"**)
   - `PRIVACY_URL` (link to their privacy policy page)
3. **Branding, Colours & Logo Avatar**:
   - `PRIMARY_COLOR` and `ACCENT_COLOR` (hex colour codes, e.g. `"#1A1A1A"`)
   - `BOT_AVATAR_LETTER` (the single letter shown in the round bot icon, e.g. `"O"`)
   - `BOT_AVATAR_IMAGE_URL` (optional link to a small square logo image, or leave `""`)
   - `POWERED_BY_TEXT` (small label on the welcome notice)
4. **Greeting & Quick Action Buttons**:
   - `WELCOME_MESSAGE` (first message the bot types)
   - `TEASER_BUBBLE_TEXT` (small speech bubble next to the chat button)
   - `GREETING_REPLY` (reply when someone just says "hi")
   - `QUICK_ACTIONS` (the suggested question buttons)
5. **Opening Hours**:
   - `OPENING_HOURS_WEEKDAY`, `OPENING_HOURS_SUMMARY`, `OPENING_HOURS_EVENING`, `OPENING_HOURS_WEEKEND`, `OPENING_HOURS_EMERGENCY`
6. **Emergency Wording**:
   - `EMERGENCY_NUMBER` (e.g. `"999"` in the UK, `"911"` in the US)
   - `EMERGENCY_RESPONSE`, `LEGAL_NOTICE_TEXT`, `FOOTER_NOTICE_TEXT`
7. **Popular Prices (Instant Quick Answers)**:
   - `BROAD_PRICING_RESPONSE`, `POPULAR_PRICES_BULLETS`, and `SPECIFIC_QUICK_PRICES`
8. **Booking / Lead Form Treatments**:
   - `LEAD_FORM_TREATMENTS` (the dropdown list in the booking request form)
9. **Plan Limits & Message Caps**:
   - `MAX_SESSION_LIMIT`, `MAX_DAILY_LIMIT`, `LIMIT_REACHED_MESSAGE`
   - `CHAT_RATE_LIMIT`, `LEAD_RATE_LIMIT`

Save **`client_config.py`** when finished.

---

## Step 4: Set Up the Clinic's Own Database & Secrets (`.env`)

1. **Create a new Neon database** (at neon.tech):
   - Create a new project for this clinic.
   - Copy the **Pooled connection string** (the one with `-pooler` in the address, starting with `postgresql://...`).
2. Open the **`.env`** file in your project folder (if you don't see one, make a copy of `.env.example` and rename it `.env`).
3. Fill in these values:
   - `DATABASE_URL` = the new Neon `-pooler` connection string.
   - `ADMIN_PASSWORD` = a strong, unique password for this clinic's `/dashboard` login.
   - `DASHBOARD_SECRET` = any long random string of letters and numbers (used to keep dashboard logins secure).
   - `LEAD_NOTIFY_EMAIL` = the email address where new booking/patient requests should be sent.
   - `ALLOWED_ORIGINS` = the clinic's live website address(es), separated by commas with **no trailing slash** (for example: `https://oakwooddental.co.uk,https://www.oakwooddental.co.uk`).
   - `GROQ_API_KEY`, `COHERE_API_KEY`, `OPENROUTER_API_KEY` = your AI provider API keys.
   - `RESEND_API_KEY` = your Resend API key for sending lead alert emails.

> **Important:** Never share `.env` or upload it to GitHub. The `.gitignore` file already blocks `.env` from being uploaded.

---

## Step 5: Rebuild the Knowledge Base

Open a terminal / PowerShell inside the new clinic's folder and run:

```powershell
python ingest.py
```

Wait until you see: `✅ Success! Database rebuilt with ... chunks.`

*(If you ever update the clinic's files in `docs/` later, just delete `chroma_db` and run `python ingest.py` again.)*

---

## Step 6: Test Everything on Your Computer

1. Start the local server:
   ```powershell
   uvicorn api:app --reload
   ```
2. Open your browser and go to **`http://127.0.0.1:8000`**:
   - Check that the test page shows the new clinic's name and city.
   - Click the chat bubble and check the colours, avatar letter/logo, greeting, quick buttons, and legal notice.
   - Ask about **opening hours**, **prices**, **phone/email/address**, **emergency**, and a **specific treatment** from their documents.
   - Click **Book Appointment** and submit a test booking request (if `BOOKING_URL` is set, verify that it lets you choose **"Book online"** or **"Ask the clinic to contact me"**; if `BOOKING_URL` is empty, verify that it opens the booking request form directly).
   - Check that the email arrives at `LEAD_NOTIFY_EMAIL`.
3. Go to **`http://127.0.0.1:8000/dashboard`**:
   - Check that the clinic's name and colours appear.
   - Log in with the `ADMIN_PASSWORD` from `.env`.
   - Confirm your test request appears, try changing its status, and delete the test request so the dashboard is clean.

Press **Ctrl + C** in the terminal to stop the local server when done.

---

## Step 7: Upload to GitHub & Put It Online (Render)

1. **Create a new GitHub repository** for this clinic.
2. In your terminal inside the clinic's folder, run:
   ```powershell
   git init
   git add .
   git status
   ```
   Check the list from `git status` to make sure **`.env` is NOT listed**. Then commit and push to your new GitHub repo:
   ```powershell
   git commit -m "Initial setup for clinic"
   git branch -M main
   git remote add origin https://github.com/YOUR_USERNAME/YOUR_NEW_REPO.git
   git push -u origin main
   ```
3. **Create a new Web Service on Render** (render.com):
   - Connect your new GitHub repository.
   - **Runtime / Environment:** Choose **Docker**.
   - **Health Check Path:** Set to `/health`.
   - **Environment Variables:** Copy every key and value from your `.env` file into Render's Environment Variables section.
   - Click **Create Web Service** and wait for the build to finish.
4. **Update `ALLOWED_ORIGINS` on Render**:
   - Once Render gives you the live address (e.g. `https://oakwood-dental.onrender.com`), make sure `ALLOWED_ORIGINS` in Render includes both the clinic's website **and** the Render URL (comma-separated, no spaces, no trailing slash).
5. **Embed the chat widget on the clinic's website**:
   - Paste this single line before `</body>` on their website (replacing `YOUR-RENDER-URL` with the live Render address):
     ```html
     <script src="https://YOUR-RENDER-URL.onrender.com/widget.js"></script>
     ```
6. **Final live test**:
   - Open `https://YOUR-RENDER-URL.onrender.com/health` (should show `{"status":"ok"}`).
   - Open the clinic's live website, send one chat message, and submit one test booking request to confirm everything works end-to-end. Then delete the test request from `https://YOUR-RENDER-URL.onrender.com/dashboard`.
