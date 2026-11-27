# CropDoc – Smart Crop Disease Detection & Treatment Recommendation

> 7th-semester Minor Project · CSE Department · UIET, Panjab University, Chandigarh
> Team: Swati (UE233104), Shivam (UE233093), Vivek (UE233115)
> This document describes the project as it stands on **1 October 2026**.

## Contents

1. [What is this project?](#1-what-is-this-project)
2. [What can the app do?](#2-what-can-the-app-do)
3. [Technologies used](#3-technologies-used)
4. [How the project is built, step by step](#4-how-the-project-is-built-step-by-step)
5. [What each part does (roles)](#5-what-each-part-does-roles)
6. [What happens when a farmer uploads a photo](#6-what-happens-when-a-farmer-uploads-a-photo)
7. [Folder guide](#7-folder-guide)
8. [Current situation – done and pending](#8-current-situation--done-and-pending)
9. [Timeline](#9-timeline)
10. [How to run the demo](#10-how-to-run-the-demo)

---

## 1. What is this project?

Plant diseases destroy a large part of farmers' crops every year. The first signs usually appear on the
**leaves** – spots, rust, mould, yellow patches. To save the crop, a farmer needs to know three things fast:

1. **Which disease is it?**
2. **How bad is it?**
3. **What should I do now?**

Normally this needs an agriculture expert. **CropDoc** is a website that answers these three questions from
**one photo of a leaf**. A deep-learning model (a kind of AI that learns from thousands of example photos)
recognises the disease, and the app then gives a practical treatment plan and a weather-based warning.

**In one line:** take a photo of a sick leaf → get the disease name, how serious it is, exactly what to spray,
and whether the coming weather will spread it.

The app is **decision support**. It does not replace an agriculture officer, and the website says so.

---

## 2. What can the app do?

| Feature | What it means in simple words |
|---|---|
| Disease detection | Upload or take a leaf photo. The model names the crop and the disease, shows how sure it is (confidence %), and lists the next two most likely answers. |
| Photo checks | Only real images are accepted (JPEG, PNG, WebP, BMP, up to 10 MB). It warns when the photo does not look like a leaf, and when the model is not confident (below 55%). |
| Severity | Measures how much of the leaf is damaged and gives a level: **Healthy** (under 2%), **Mild** (2–10%), **Moderate** (10–30%), **Severe** (30% or more). |
| "What the model looked at" | A heat map (Grad-CAM) shows which part of the leaf the model used to decide. A second image marks the damaged spots. |
| Treatment plan | Changes with the severity: what to do today, chemical sprays (dose, how to apply, days to wait before harvest), organic/biological options, fertiliser support, a spray schedule with safety rules, and prevention tips. Viral diseases are clearly marked as not curable (control the insect that spreads them). A "prefer organic" option is available. |
| Weather & spread risk | For the farm location, it gets the current weather and a 5-day forecast, then gives a spread-risk score from 0 to 100 (Low / Moderate / High / Very High), a day-by-day outlook, the best day to spray, and advice. |
| Batch scan | Analyse up to 10 photos in one go. |
| Accounts | Register, sign in, edit profile (farm location, crops grown), change password. Anyone can scan without an account, but results are only saved when signed in. |
| Scan history | Every saved scan with its photo, search and severity filter, a detail page per scan, delete, PDF report and CSV export. |
| Dashboard | Charts and numbers: total scans, healthy vs diseased, scans over time, most common diseases, severity mix, crops scanned, disease types, recent scans, model details and farmer-reported accuracy. |
| Disease library | Information on all 38 conditions: symptoms, weather that favours the disease, and a treatment plan for any severity. Searchable by disease, crop, symptom or scientific name. |
| Feedback | After a scan the farmer can answer "correct" or "wrong" (and name the real disease). This measures real-world accuracy and collects data to improve the model later. |
| How sure is the model? | Instead of a bare score, each result lists the diseases it could be with a statistical guarantee (conformal prediction, e.g. 99%). Photos unlike anything the model was trained on are marked "not recognised" and get no treatment plan, on screen or in the PDF report. |
| Help the model learn | The dashboard asks the farmer to confirm the scans the model was least sure about. Maintainers can download the farmer-labelled photos to retrain the model. |
| Fields (treatment tracking) | Scan the same field before and after spraying. The app compares the damaged leaf area and says whether the spray is working, suggests a different active ingredient if it is not, and when to rescan. "Remind me" adds the rescan date to the phone's calendar. |
| Outbreak map | Confident, located diagnoses from all farmers are grouped into hotspots on a map. "Check my farm" warns about the same disease at nearby farms (positions rounded to about 2 km). Every located diagnosis also says whether other farms within 25 km reported the same disease, with a button to warn neighbours on WhatsApp. |
| Spray calculator | Grams or ml per knapsack tank and for the whole field, the spray calendar, total cost, whether spraying pays off, and a harvest-safety lock based on each product's waiting period. "Add to my calendar" puts every round and a rescan reminder in the phone's calendar. |

**Crops covered (14):** Apple, Bell Pepper, Blueberry, Cherry, Corn (maize), Grape, Orange, Peach, Potato,
Raspberry, Soybean, Squash, Strawberry, Tomato – **38 conditions** in total (26 diseases + 12 "healthy" classes).

---

## 3. Technologies used

### Website (frontend)

| Technology | Used for |
|---|---|
| React 18 | Building the pages and screens |
| Vite 5 | Running the website while developing and building the final version |
| Tailwind CSS 3 | Styling – colours, layout, mobile-friendly design |
| React Router 6 | Moving between pages (Detect, History, Dashboard …) |
| Axios | Sending requests to the backend |
| Recharts | Charts on the dashboard and weather screens |
| Lucide React | Icons |
| ESLint | Checking the code for mistakes |
| Node.js + npm | Installing and running the frontend tools |

The look of the website follows screens designed with Google Stitch (a design tool). Only the visual style was used.

### Server (backend)

| Technology | Used for |
|---|---|
| Python 3.13 | Language of the backend and the ML part |
| FastAPI | Building the web API (the addresses the website calls) |
| Uvicorn | Running the API server |
| Pydantic | Checking that data going in and out has the right format |
| MongoDB (Motor / PyMongo) | Database for users, scans and feedback |
| PyJWT + bcrypt | Secure login – passwords are stored only as one-way hashes, users get a login token |
| httpx | Fetching weather data from OpenWeather |
| ReportLab | Creating the PDF diagnosis report |
| pytest | Automatic tests |

### AI / machine learning

| Technology | Used for |
|---|---|
| PyTorch + torchvision | Training and running the disease model (**EfficientNet-B0** is the main model; ResNet-50 is an alternative) |
| OpenCV | Measuring severity (finding the leaf and its damaged spots) and handling images |
| NumPy, Pillow | Working with image data |
| scikit-learn | Accuracy, F1 score, confusion matrix |
| Matplotlib, Seaborn | Graphs – training curves, confusion matrix |
| TensorBoard | Watching training progress |
| Optuna | Automatic search for good training settings (optional) |
| PyYAML | Training settings files |
| Ultralytics YOLOv11 | Optional leaf detector – not installed, switched off |

### Data and outside services

| Item | Used for |
|---|---|
| PlantVillage dataset (Mohanty et al., 2016) | 54,305 labelled leaf photos in 38 classes – the data the real model is trained on |
| PlantDoc dataset | Real farm photos for extra training – planned and optional, not downloaded yet |
| Demo dataset | 320 computer-drawn leaf images made by our own script, only to check that everything works |
| OpenWeather API | Live weather, 5-day forecast and place-name search (needs a free API key) |
| Treatment knowledge base | Our own file `treatments.json` with symptoms, products, doses, organic options, fertiliser and prevention for all 38 classes |

---

## 4. How the project is built, step by step

1. **Collect the data** – Get the PlantVillage photos (one folder per disease) and split them into
   training (70%), validation (15%) and testing (15%) sets.
2. **Train the AI model** – Start from EfficientNet-B0, a model already trained on millions of everyday
   images, and re-train it to recognise our 38 leaf classes. This is called *transfer learning*. During
   training, photos are randomly flipped, rotated and colour-changed so the model also copes with imperfect
   photos. The best version is saved as a file called `best.pt`.
3. **Test the model** – Measure accuracy and F1 score on photos the model has never seen, and draw a
   confusion matrix (which diseases get mixed up with each other).
4. **Measure severity** – Using OpenCV (normal image processing, not AI): separate the leaf from the
   background, find the damaged areas, and calculate the damaged percentage.
5. **Write the treatment knowledge** – For all 38 classes: symptoms, chemical and organic treatments with
   doses, fertiliser, prevention, and the weather each disease likes.
6. **Weather spread-risk rules** – Compare the real weather (temperature, humidity, rain, leaf wetness, wind)
   with each disease's favourite conditions and turn it into a 0–100 risk score. This part is rule-based,
   from plant-disease science, not AI.
7. **Build the backend** – A FastAPI server that joins everything together.
8. **Build the website** – The pages the farmer uses.
9. **Connect website and backend** – The website sends requests to `/api/...` and shows what comes back.
10. **Test** – Automatic tests for the backend and the ML code, plus checking every page in a browser.
11. **Final model and demo** – Train the full model, plug it into the app, and present.

---

## 5. What each part does (roles)

### Frontend – the website (`frontend/`)
What the user sees and clicks. It takes the photo (drag-and-drop, file picker or phone camera), sends it to
the backend, and shows the results: diagnosis, severity, heat map, treatment plan and weather risk. It never
runs the AI itself – it only shows what the backend sends back.

**Pages:** Detect (home), Dashboard, History, Scan detail, Weather & Risk, Disease Library, Disease detail,
Sign in, Register, Profile, and a "page not found" page.

### Backend – the server (`backend/`)
The "brain in the middle". It:
- checks every upload (is it a real image? is it too big?),
- asks the ML model for the diagnosis and the severity,
- builds the treatment plan from the knowledge base,
- gets the weather and calculates the spread risk,
- saves users, scans, photos and feedback,
- makes the PDF reports, CSV exports and dashboard numbers,
- keeps accounts secure (hashed passwords, login tokens, every user sees only their own data).

It has **27 API endpoints**, documented automatically at `/docs`. After the website is built, the backend
also serves the website itself, so one command runs the whole app.

### ML – the AI part (`ml/`)
Our Python package called `cropdoc`. It prepares the datasets, trains and tests the models, saves the trained
model, makes predictions (top 3 diseases with confidence), creates the Grad-CAM heat map and measures severity.
The backend uses it through one class, `DiseasePredictor`.

### Database – MongoDB
Stores users, saved scans and feedback (the leaf photos themselves are saved in `backend/uploads/`). If MongoDB
is not running, the app still works using temporary memory – the data is lost when the server stops, and the
footer shows "in-memory storage".

### Treatment knowledge base (`backend/app/data/treatments.json`)
Prepared agriculture information for all 38 classes: 99 chemical entries, 106 organic/biological entries,
105 fertiliser entries, plus symptoms, prevention, severity-wise actions and favourable weather. Both the
treatment plan and the weather risk come from this file.

### Weather service – OpenWeather
Gives the current weather, the 5-day forecast and place-name search. Answers are reused for 10 minutes to stay
within the free limit. It needs a free API key in `backend/.env`.

### Tests (`backend/tests/`, `ml/tests/`)
Automatic checks that run in under a minute: **132 backend tests** and **86 ML tests**, all passing.

### Reference repo (`reference repo/`)
An existing open-source project (crop-vs-weed detection with YOLOv7, by Daraan on GitHub). It solves a
different problem and none of its code runs in our app. It was used only as a guide for organising training
code: our settings search (`ml/cropdoc/hopt.py`) and two helpers in `ml/cropdoc/data.py` were written
following its approach.

### Design export (`frontend/stitch_export/`)
Screens generated with Google Stitch, used only as a visual reference. Its sample text and pictures were not used.

---

## 6. What happens when a farmer uploads a photo

```
Farmer (phone or laptop)
   |  leaf photo (+ farm location, optional)
   v
Website (React)  ------------------------------>  Backend (FastAPI)
                                                     1. check the file is a real image
                                                     2. ML model -> disease, confidence, top 3
                                                     3. OpenCV -> % of leaf damaged -> severity level
                                                     4. Grad-CAM -> heat-map picture
                                                     5. knowledge base -> treatment plan for that severity
                                                     6. OpenWeather -> weather -> spread-risk score
                                                     7. save scan in MongoDB + photo in uploads/
                                                        (only when signed in)
Website  <--------------------------------------  results
   |
   v
Farmer sees: disease, confidence, severity, heat map, treatment plan, weather risk
```

---

## 7. Folder guide

```
minor project/
├── frontend/            Website (React)
│   └── src/pages/          one file per page
├── backend/             Server (FastAPI)
│   ├── app/routers/        the API endpoints
│   ├── app/services/       model, weather, risk, reports and treatment logic
│   ├── app/data/           treatments.json (knowledge base)
│   ├── uploads/            saved leaf photos
│   ├── tests/              backend tests
│   └── .env                settings (database, model file, weather key)
├── ml/                  AI package "cropdoc"
│   ├── cropdoc/            training, prediction, Grad-CAM and severity code
│   ├── configs/            training settings files
│   ├── scripts/            download / prepare datasets, make demo dataset
│   ├── data/               PlantVillage and demo datasets
│   ├── runs/               trained models and their results
│   └── tests/              ML tests
├── docs/                this document
├── reference repo/      outside project, used only as a guide
└── .venv/               Python environment with all libraries installed
```

---

## 8. Current situation – done and pending

**Overall: about 85% complete.** The software (website + server + AI code) is about 98% done. The main thing
left is training the real AI model, which the team decided to do later.

### Progress by part

| Part | Status | Done |
|---|---|---|
| Backend (all features) | Done – 132 tests pass | 100% |
| Website and its connection to the backend | Done – every page checked in a browser | ~98% |
| ML code (training, testing, heat map, severity) | Done – 86 tests pass | 100% |
| PlantVillage data downloaded and split | Done | 100% |
| Treatment knowledge base (38 classes) | Done | 100% |
| **Real trained model (38 classes)** | Not done – the first training try was stopped early | 0% |
| Live weather | Code done and tested offline – needs an API key | ~70% |
| Project report / README | Not done | 0% |

### What works right now
- The whole app runs, and every page is connected to the real backend.
- It uses a small **demo model**: 8 classes (Corn common rust, Grape healthy, Potato early blight, Potato
  healthy, Squash powdery mildew, Tomato late blight, Tomato mosaic virus, Tomato healthy), trained on
  224 computer-drawn demo images. Validation accuracy 72.9%, test accuracy 75%.
- Because it learned from drawn images, the demo model gives wrong or unsure answers on **real** leaf photos.
  Example from testing: a real tomato late-blight photo came out as "Squash – Powdery Mildew" with 29%
  confidence. This is expected, and training the real model fixes it.
- The weather pages show setup instructions until an OpenWeather key is added.

### Work completed on 1 October 2026 (backend finished and connected to the website)
- Fixed a crash: the server would not start when settings were written as a comma-separated list (the format
  shown in `.env.example`).
- File paths in the settings now work no matter which folder the server is started from.
- The backend now serves the built website, so the whole app runs with one command on port 8000.
- History photos now show. Before, the browser could not send the login token with the picture request, so
  pictures failed to load.
- History search now gives the right page count, ignores upper/lower case, and is safe with special characters.
- New **scan detail page**: photo, diagnosis, treatment plan, PDF, delete and feedback.
- **Batch scanning** (up to 10 photos) added to the website.
- Feedback can now name the real disease and add a comment. It is one answer per scan, and the answer can be changed.
- **Change password** added. After a password change, old logins on other devices stop working. Disabled or
  deleted accounts are blocked.
- Profile: the farm location can be cleared, and the crop list now comes from the knowledge base.
- Disease names are now the same everywhere (for example "Huanglongbing", "Bell Pepper").
- Disease library search now also finds symptoms and scientific names.
- Dashboard days follow the user's local time (IST in India), and forecast days follow the farm's local date.
- Deleting a scan also deletes its photo and its feedback (privacy).
- The PDF report no longer crashes when severity is missing. The CSV export is protected against spreadsheet
  formula tricks.
- New "About the detection model" card (which crops the model knows and its accuracy). Farmer-reported
  accuracy was added to the dashboard.
- The code checker (ESLint) was set up. 38 new backend tests were added (94 → 132).
- The full flow was tested with real MongoDB in a browser: register, sign in, single and batch scans, history,
  scan detail, feedback, dashboard, disease library, profile, change password, delete, and guest mode.

### Pending
1. **Train the real 38-class model** on PlantVillage (postponed by the team). This laptop has no graphics
   card (GPU), so training is slow. A CPU-friendly settings file is ready: `ml/configs/efficientnet_b0_cpu.yaml`.
2. **Test the trained model** (accuracy, F1, confusion matrix) and **switch the app to it**: in `backend/.env`
   change `MODEL_CHECKPOINT` from `../ml/runs/demo/best.pt` to `../ml/runs/efficientnet_b0/best.pt`.
3. **Get a free OpenWeather API key**, put it in `backend/.env` as `OPENWEATHER_API_KEY=...`, and test weather
   and spread risk live.
4. **Test with real farm photos.** If accuracy on real photos is low, fine-tune on the PlantDoc dataset
   (optional – settings file ready: `ml/configs/plantdoc_finetune.yaml`).
5. **Optional extras** (only if time allows): automatic settings search with Optuna, exporting the model
   (TorchScript / ONNX), the YOLO leaf detector.
6. **Project report, README and final presentation.**

### Kept on purpose for the demo
- The demo model (`ml/runs/demo/best.pt`) and demo images (`ml/data/demo/`).
- The demo database `cropdoc_e2e` in MongoDB, with a sample account and saved scans.

---

## 9. Timeline

Dates for finished work come from the dates on the project files. Future steps are listed in order, without dates.

| When | What happened | Status |
|---|---|---|
| 12 Aug 2026 | First complete version built: ML code, demo dataset and demo model (8 classes), treatment knowledge base, backend API with tests, first version of the website | Done |
| 28 Sep 2026 | Project moved to this laptop; website redesign started using the Google Stitch design | Done |
| 29 Sep 2026 | Website redesign finished; Python environment (`.venv`) set up | Done |
| 30 Sep 2026 | Real PlantVillage data downloaded and split (38,013 train / 8,146 validation / 8,146 test). First training run on CPU started but was stopped before it finished, so no model was saved | Partly done |
| 1 Oct 2026 | Backend completed and fully connected to the website; bugs fixed, new features added, everything tested | Done |
| Next | Train the real 38-class model | Pending (postponed) |
| Next | Test the model and switch the app to it | Pending |
| Next | Add OpenWeather key and test the weather features | Pending |
| Next | Test with real farm photos; PlantDoc fine-tuning if needed | Pending / optional |
| Next | Optional extras (Optuna, model export, YOLO detector) | Optional |
| Last | Project report, README, presentation | Pending |

---

## 10. How to run the demo

1. MongoDB should be running. Without it the app still works, but in temporary memory.
2. Start the server (it runs both the website and the API). In PowerShell, from the project folder:

   ```powershell
   cd backend
   $env:MONGODB_DB = 'cropdoc_e2e'   # optional: use the demo database with sample scans
   ..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
   ```

3. Open **http://localhost:8000**. The API documentation is at http://localhost:8000/docs.
4. Sign in with the local demo account **e2e.farmer@example.com / Harvest2028**, or create a new account.
5. For correct-looking results with the demo model, upload pictures from `ml/data/demo/test/<class>/`
   (Corn, Grape, Potato, Squash or Tomato).
6. After changing website code, rebuild it with `npm run build` in `frontend/`. For live editing, run
   `npm run dev` in `frontend/` and open http://localhost:5173 (the backend must be running too).
