# BloodConnect Mobile UI Update

## What changed
- Added mobile-first Hospital Login, Hospital Registration, and Admin Login shortcut cards to the home screen.
- Fixed the dashboard hamburger menu being hidden on phone-sized screens.
- Improved drawer layering, backdrop, Escape-key closing, and automatic closing after choosing a menu link.
- Improved small-screen spacing, safe-area handling, and horizontal scrolling for wide tables.
- Updated the service-worker cache version so deployed devices fetch the new CSS and JavaScript.

## Deploy
1. Extract this ZIP.
2. Replace the old project folder with the `BloodConnect` folder from this ZIP (keep a backup first).
3. From inside the project folder, run:
   `git add .`
   `git commit -m "Improve mobile app UI and navigation"`
   `git push origin main`
4. Wait for the hosting platform to finish deploying.
5. On the phone, fully close the installed BloodConnect app and open it again. If old styling remains, open the website once in Chrome and refresh, then reopen the app.

## Important
- Existing Flask routes, database logic, login processing, donor/hospital records, and request workflows were not intentionally changed.
- Admin login still requires an administrator account configured/created by the project; the new button is only a direct entry point and does not create an admin account.
- Hospital registration may still require the existing verification/approval workflow.
