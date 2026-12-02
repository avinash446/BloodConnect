# BloodConnect – Android APK (GitHub Actions)

APK olage nimma Flask website (Render) ge connect aagi **full-screen app** tara open aagutte:
red status bar, bottom tab bar, pull-to-refresh, back button, splash screen, offline page.
Website UI change madidre (Render redeploy) **APK matte build madbekilla** – app alli auto update.

## 1. Render URL haaki
`android/app_url.txt` open madi, 2nd line alli nimma URL haaki (last alli `/` beda):
```
https://bloodconnect-abcd.onrender.com
```

## 2. GitHub ge upload madi
Repo **root** alli `app.py`, `android/`, `.github/` ella irbeku (BloodConnect folder olage ideyalla – adannu upload madi).
`.github/workflows/build-apk.yml` miss aagbaradu (hidden folder – git use madi push madi, athava GitHub alli
"Add file > Create new file" -> `.github/workflows/build-apk.yml` anta path type madi content paste madi).

## 3. APK build
GitHub -> **Actions** tab -> *Build Android APK* -> **Run workflow** (green). 4-6 min.
APK download:
- **Releases** (right side) -> *BloodConnect APK (latest)* -> `BloodConnect.apk`  (phone alli directly open madi), athava
- Actions run -> **Artifacts** -> `BloodConnect-apk`

Phone alli install: APK open -> "Install unknown apps" allow madi -> Install.

## Notes
- Render free plan: 15 min idle aadre sleep aagutte, first open ge ~50 sec bahudu (app alli "Server is waking up" kaanisutte).
- Same keystore use aaguttade, so new APK old app mele install aagutte (uninstall beda).
- Play Store ge publish madodidre `android/bloodconnect.keystore` badalu nimma private keystore use madi.
