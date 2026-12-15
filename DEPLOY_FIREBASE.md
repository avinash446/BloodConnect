# BloodConnect – Firebase deploy (Render beda)

Firebase Hosting static site mathra serve madutte. Flask app **Google Cloud Run** alli run aagutte, Firebase Hosting adara munde URL
(`https://<project>.web.app`) kodutte. Database ge **TiDB Cloud (free MySQL)** use madtivi (Cloud Run disk temporary, so SQLite bedi).

> Cloud Run use madalu Firebase **Blaze plan** (card kodbeku) beku. Small college project ge usually ₹0 (free tier jaasti ide).
> Budget alert set madi: Google Cloud Console -> Billing -> Budgets.

## 0. Local alli run madodu (test ge)
```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
DB_ENGINE=sqlite EMAIL_DEV=1 python3 app.py        # http://127.0.0.1:5000  (OTP terminal alli print aagutte)
DB_ENGINE=sqlite python3 seed_demo.py               # optional demo data (password Demo@1234)
```
(`mysql` module error baradu andre `pip install -r requirements.txt` modalu madi, ಅಥವಾ `DB_ENGINE=sqlite` haaki.)

## 1. Database – TiDB Cloud
1. https://tidbcloud.com -> free Starter instance -> Connect -> General. Host, port (4000), user (`xxxx.root`), password note madi.
2. DB name `test` (default) use madbahudu. Tables app start aadaga auto create aagutte.

## 2. Email (OTP) – Brevo
DEPLOY_RENDER.md alli Step 2 thara: Brevo API key + verified sender email.

## 3. Firebase / Google Cloud setup (once)
1. https://console.firebase.google.com -> **Add project** -> Blaze plan ge upgrade.
2. Tools install: Node.js, then
   ```bash
   npm i -g firebase-tools
   firebase login
   ```
   Google Cloud CLI: https://cloud.google.com/sdk/docs/install  then `gcloud auth login`.
3. `.firebaserc` alli `YOUR-FIREBASE-PROJECT-ID` badalu nimma project id haaki.
4. APIs on madi:
   ```bash
   gcloud config set project YOUR-FIREBASE-PROJECT-ID
   gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
   ```

## 4. Flask app na Cloud Run ge deploy (project folder alli)
```bash
gcloud run deploy bloodconnect --source . --region asia-south1 --allow-unauthenticated \
  --set-env-vars "DB_ENGINE=mysql,DB_HOST=<tidb-host>,DB_PORT=4000,DB_USER=<xxxx.root>,DB_PASSWORD=<pwd>,DB_NAME=test,DB_SSL=1,FORCE_HTTPS=1,FLASK_DEBUG=0,SECRET_KEY=<long-random-text>,ADMIN_EMAIL=<your-email>,ADMIN_PASSWORD=<strong-password>,BREVO_API_KEY=<key>,MAIL_FROM=<verified-sender>"
```
(Password alli comma ಇದ್ರೆ env vars Cloud Console -> Cloud Run -> bloodconnect -> Edit -> Variables alli haaki.)
Service name `bloodconnect` ಮತ್ತು region `asia-south1` (Mumbai) `firebase.json` jothe match aagirbeku.

## 5. Firebase Hosting connect
```bash
firebase deploy --only hosting
```
Mugidmele `https://YOUR-PROJECT-ID.web.app` open madi. `/health` alli `"db": "ok"` baralli check madi.

## Update madodu
Code badalayisidre: step 4 command matte run madi (env vars already ide, `--set-env-vars` matte beda: `gcloud run deploy bloodconnect --source . --region asia-south1`).

## Problems
- **Login agalla / logout aagtha ide:** Hosting `__session` cookie mathra forward madutte – app already ade use madutte, idu sari. Cloud Run URL (`*.run.app`) direct bedi, `.web.app` use madi.
- **503 "database" page:** env vars sari illa -> `/health` nodi.
- **OTP mail barlla:** Brevo key / MAIL_FROM check madi, Cloud Run logs nodi: `gcloud run services logs read bloodconnect --region asia-south1`.
