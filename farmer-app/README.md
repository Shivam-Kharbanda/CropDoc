# CropDoc Farmer App

A standalone farmer-facing prototype built with React, Vite, Tailwind CSS and Lucide icons.

## Safety / scope
This app uses browser-local demo accounts, demo weather data and sample disease predictions. It is not connected to the CropDoc team's ML backend yet. Demo predictions are explicitly labeled and should not be treated as diagnoses.

## Run locally
1. Install Node.js (18+ recommended).
2. Open a terminal in this folder.
3. Run:
   ```bash
   npm install
   npm run dev
   ```
4. Open the URL printed by Vite.

## Build
```bash
npm run build
```

## Pages
- Landing page
- Registration / login
- Dashboard
- Disease scanner (image upload + camera capture)
- Demo result and care guidance
- Scan history with search/filter/delete
- My Farm crop list
- Treatment guide
- Weather and alerts

All app data is stored in localStorage for this prototype. The demo prediction helper in `src/utils.js` is the intended integration point for the existing CropDoc FastAPI disease-prediction endpoint.
