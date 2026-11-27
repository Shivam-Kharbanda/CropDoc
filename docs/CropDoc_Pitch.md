# CropDoc — From "What disease is this?" to "What should I do, and will it work?"

> 7th-semester Minor Project · CSE Department · UIET, Panjab University, Chandigarh
> Team: Swati (UE233104), Shivam (UE233093), Vivek (UE233115)

---

## 0. The pitch in 60 seconds

A farmer who spots yellow or brown patches on a leaf does not really have one question. They have five:

1. **What is it?**
2. **How sure are you?** A wrong answer means buying the wrong chemical.
3. **How bad is it, and will it spread?**
4. **What exactly do I spray, how much, and is it even worth the money?**
5. **Did my spray work, and is this disease spreading around my village?**

A photo-identification app (Google Lens, a general AI chatbot) answers only the first question, and it gives no indication of how often that answer is wrong.

**CropDoc answers all five.** It names the disease with a trained deep-learning model. It then states, with a **statistical guarantee (99 %)**, how sure it is, and refuses to give advice on photos it does not recognise. It measures how much of the leaf is damaged, checks the weather for spread risk, and turns the treatment into **grams per tank, a spray calendar, a cost and a "worth it or not" verdict**. It also **blocks sprays that would leave residue at harvest**, **tracks whether the spray actually worked** over repeat scans, and **pools scans from many farms into an outbreak early-warning map**, so every diagnosis also tells the farmer whether neighbours have the same disease and lets them **warn the village on WhatsApp in one tap**.

**One sentence:** CropDoc is a crop-health decision system, not a disease-name generator.

---

## 1. The problem

### 1.1 What goes wrong for farmers today

| Real situation | Why it hurts |
|---|---|
| Leaf diseases are spotted late or misidentified | Many look alike (early blight vs late blight vs target spot). The wrong diagnosis leads to the wrong product, wasted money and a lost crop. |
| An expert (agriculture officer, Krishi Vigyan Kendra) is not available on the spot | Decisions get delayed by days. For fast diseases like tomato late blight, days matter. |
| Pesticide is overused "to be safe" | Extra cost, soil and water damage, residue on food, and resistance in the pathogen. Overuse is a known concern in Punjab. |
| Dose confusion | Labels say "2.5 g per litre". The farmer has a 15-litre knapsack and 2 acres, so the conversion is left to guesswork. |
| Spraying too close to harvest | Every product has a pre-harvest interval (PHI). Ignoring it leaves unsafe residue on the produce. |
| No feedback loop | After spraying, nobody tells the farmer whether it worked. A resistant pathogen keeps spreading while the farmer keeps buying the same product. |
| Diseases spread across farms | Spores travel kilometres on wind and rain (late blight sporangia, rusts). One farmer cannot see that three neighbours already have the disease. |

### 1.2 Why "just use Google Lens / any AI" is not enough

This was our teacher's challenge. It is a fair one, so here is the direct answer:

| Capability | Google Lens / general AI | CropDoc |
|---|---|---|
| Names a likely disease | Yes | Yes (99.18 % test accuracy on 38 classes) |
| Says *how sure* it is, with a mathematical guarantee | No — a confident-sounding answer every time | **Yes** — conformal prediction set with a 99 % guarantee, verified at 98.9 % on unseen photos |
| Admits "I don't know this photo" | No | **Yes** — energy-based out-of-distribution check; treatment withheld |
| Measures damage (% of leaf) | No | Yes — OpenCV lesion segmentation into 4 severity bands |
| Shows *why* it decided | No | Yes — Grad-CAM heat map and lesion overlay |
| Treatment plan that changes with severity | Generic text, if any | Yes — 38-class knowledge base, severity-aware, organic option |
| Weather-based spread risk for *your* farm | No | Yes — 0–100 score, 5-day outlook, best day to spray |
| Grams per tank, cost, worth-it verdict | No | **Yes** — spray calculator with benefit-cost ratio |
| Blocks sprays that break the pre-harvest interval | No | **Yes** — harvest-safety lock |
| Tells you whether your spray worked | No — it has no memory of your field | **Yes** — before/after severity tracking per field |
| Warns you that neighbouring farms have the disease | No — it sees one photo | **Yes** — community outbreak clustering, alerts, and a check on every diagnosis |
| Learns from farmers' corrections | No | **Yes** — active-learning review queue and export for retraining |

The last five rows **cannot be built by a single-photo tool**. They need statistics about the model itself (trust), repeat visits (tracking), many farmers together (outbreaks) or agronomic data joined with money and dates (calculator). That is the innovation.

---

## 2. What happens when a farmer uploads a photo

```
Farmer (phone or laptop) — leaf photo + optional GPS / place / field
          │
          ▼
Website (React)  ───────────────►  Backend (FastAPI)
                                    1. Validate the file (real image? ≤10 MB? JPEG/PNG/WebP/BMP)
                                    2. Leaf-likeness check (is this even a plant?)
                                    3. EfficientNet-B0 → disease + top-3 alternatives
                                    4. TRUST LAYER → conformal prediction set, OOD check, verdict
                                    5. OpenCV → % leaf damaged → severity band
                                    6. Grad-CAM → heat map of what the model looked at
                                    7. Knowledge base → severity-aware treatment plan
                                    8. OpenWeather → spread-risk score + 5-day outlook
                                    9. Save scan (if signed in): photo, field, GPS, trust data
          ◄──────────────────────────────
Farmer sees: diagnosis · "How sure is the model?" · severity · heat map ·
             treatment plan · spray calculator · weather risk ·
             "Spreading near you?" · feedback question
          │
          └─► Later: rescan the same field (calendar reminder) → "Is my spray working?"
              Meanwhile: every confident, geotagged scan feeds the outbreak map
```

---

## 3. Feature by feature: what, why, what problem it solves, how

### 3.1 Disease detection (the AI model)

- **What:** recognises **38 conditions on 14 crops**: 26 diseases and 12 "healthy" classes. The crops are Apple, Bell Pepper, Blueberry, Cherry, Corn (maize), Grape, Orange, Peach, Potato, Raspberry, Soybean, Squash, Strawberry and Tomato. Pathogen mix: 19 fungal, 4 bacterial, 2 viral, 1 pest, 12 healthy.
- **Why needed:** the starting point of every later decision.
- **Problem solved:** fast first-level diagnosis without waiting for an expert.
- **How:** EfficientNet-B0 trained by **transfer learning** (it starts from ImageNet knowledge and is re-trained on leaf photos). Details and numbers are in Section 4.
- **Output:** the disease, a model score, and the next two most likely alternatives (top-3).

### 3.2 Photo quality checks

- **What:**
  - Only real images are accepted (JPEG, PNG, WebP, BMP, up to 10 MB). A renamed `.exe` is rejected.
  - A **leaf-likeness** check: if fewer than **12 %** of pixels look like plant tissue, the photo is flagged as "not a leaf".
  - If the top score is below **55 %**, the result is marked low-confidence.
- **Why needed:** a model always picks *some* class, even for a selfie.
- **Problem solved:** garbage in no longer produces confident garbage out. Treatment advice is withheld for such photos.

### 3.3 Severity measurement

- **What:** the percentage of the leaf that is damaged, plus a band:
  - **Healthy** < 2 %
  - **Mild** 2–10 %
  - **Moderate** 10–30 %
  - **Severe** ≥ 30 %
- **Why needed:** the same disease needs a different response at 3 % than at 40 %.
- **Problem solved:** avoids over-spraying mild cases and under-reacting to severe ones. It also provides the number that treatment tracking (3.9) is built on.
- **How:** classic computer vision (OpenCV), not AI. The leaf is separated from the background, the discoloured lesion areas are found, and damaged area is divided by leaf area. Lesion count and largest lesion are reported too. A lesion overlay image marks the damaged spots.
- **Why classic CV here:** it is transparent and measurable (verified on drawn leaves with *known* lesion areas in the tests), and it needs no extra labelled data.

### 3.4 "What the model looked at" (Grad-CAM)

- **What:** a heat map over the photo showing which regions drove the decision.
- **Why needed:** a black-box answer is hard to trust.
- **Problem solved:** the farmer, teacher or examiner can see whether the model looked at the lesions or at the background. It is a sanity check and a teaching tool.
- **How:** Gradient-weighted Class Activation Mapping on the last convolutional block of EfficientNet-B0.

### 3.5 Severity-aware treatment plan (knowledge base)

- **What:** for every one of the 38 classes:
  - symptoms;
  - favourable weather;
  - chemical products (dose, method, spray interval, pre-harvest interval);
  - organic and biological options;
  - fertiliser support;
  - prevention;
  - immediate actions per severity level.
- **Size of our knowledge base (`treatments.json`):** **99 chemical entries, 106 organic/biological entries, 105 fertiliser entries, 198 prevention tips, 133 symptom descriptions.**
- **Why needed:** a diagnosis is useless without "what do I do now?".
- **Problem solved:** gives a concrete, staged plan:
  - **Mild:** organic plus a protectant.
  - **Moderate:** a systemic plus a protectant.
  - **Severe:** a full rotation of products.
  - **Viral diseases:** clearly marked as not curable; the products listed target the insect that spreads the virus.
  - **"Prefer organic":** pushes chemicals to a fallback.
  - **Spray schedule:** rounds and interval, plus safety rules.

### 3.6 Weather-based spread risk

- **What:** live weather and a 5-day forecast for the farm (OpenWeather). From them:
  - a **0–100 spread-risk score** (Low < 25, Moderate 25–50, High 50–75, Very High ≥ 75);
  - a day-by-day outlook;
  - the best day to spray.
- **Why needed:** fungal and bacterial diseases explode in specific conditions (for example late blight: cool, humidity above 90 %, about 10 hours of leaf wetness).
- **Problem solved:** the farmer knows *when* the danger peaks and avoids spraying just before rain.
- **How:** rule-based plant-pathology logic (temperature window, humidity, rain, leaf wetness, wind) compared with each disease's favourable conditions from the knowledge base. It is deliberately not AI, because the rules are known science and must be explainable. Weather answers are cached for 10 minutes to stay within the free API limit.

### 3.7 ★ Trust layer: "How sure is the model?" (conformal prediction plus out-of-distribution detection)

**The problem it solves.** A model's softmax score (for example "89 %") is *not* the probability of being right. Models are routinely over-confident, especially on photos unlike their training data. In agriculture, a confident wrong answer costs money and crop.

**What we built.**

1. **Conformal prediction set** (split-conformal, LAC score). The model returns a *set* of diseases calibrated so that **the true disease is inside the set at least 99 % of the time** for photos like those it was calibrated on.
   - One disease in the set → **Statistically confident**.
   - Several → **One of several possibilities**. The farmer sees the list, and the treatment plan carries a caution to compare symptoms.
   - None clears the bar → **Lower certainty**. The best guess is shown and flagged for confirmation.
2. **Out-of-distribution check** (energy score). Photos that look unlike anything in training (another crop, a disease the model never learned) are marked **Not recognised**, and the treatment plan is withheld.
3. **Uncertainty score** (normalised entropy, 0–1). Used to pick which scans to ask the farmer about (see 3.8).

**How it is calibrated.** We ran `python -m cropdoc.calibrate` on the real 38-class model.

| Measure | Value |
|---|---|
| Calibration photos (held-out validation split, never used in training) | **8,263** |
| Guarantee level (chosen automatically from the model's accuracy) | **99 %** (α = 0.01) |
| Model's own top-1 error on calibration photos | **0.59 %** |
| Probability threshold for a disease to enter the set | **0.495** |
| **Coverage on 8,137 unseen test photos** | **98.9 %** (target 99 %; the gap is sampling noise) |
| Answers that are a single disease (test) | **99.5 %** |
| Photos with no class above the bar → "Lower certainty" (test) | **0.5 %** |
| Genuine photos wrongly flagged as unfamiliar (OOD threshold) | **1 %** by design (99th percentile of validation energy) |

**Why we choose α automatically.** On the first run we used a fixed 90 % guarantee. For a 99 %-accurate model this forced **9.6 % of genuine photos** into empty sets. The maths "spends" the spare error budget that way. So the tool now picks the strictest level the model can honour: candidates 99, 98, 95 and 90 %, with α at least the model's error and enough calibration photos. **This is a real finding from our own experiment, and worth presenting.**

**Why it matters for the pitch.** The guarantee is model-agnostic and needs no retraining. It turns "the AI said so" into a **measurable promise**. No photo-ID app gives this.

### 3.8 ★ Active-learning loop: "Help the model learn"

- **What:**
  - After every scan the farmer can answer "Was this correct?" and name the real disease.
  - Scans the trust layer flags as uncertain (not confident, or entropy ≥ 0.35) go into a **review queue** on the Dashboard, most uncertain first.
  - The Dashboard shows labelled examples, corrections, flagged scans and the model's most common field mistake ("predicted X → actually Y").
  - Maintainers listed in `ADMIN_EMAILS` can download all farmer-confirmed photos as a ZIP with one folder per disease plus a `manifest.csv`, ready to merge into training data.
- **Why needed:** our training data are lab photos. Real field photos differ, and the only way to close that gap is real labelled field data.
- **Problem solved:** the model improves where it is weakest, instead of collecting random photos. Asking about the *most uncertain* cases is the standard active-learning strategy because those labels teach the most.
- **Privacy:** guests' scans are never stored, a farmer only sees their own review queue, and the public summary shows totals only.

### 3.9 ★ Treatment tracking: "Is my spray working?"

- **What:**
  - The farmer creates **fields** (for example "North block, tomato"), files scans under a field, and logs each spray (date, product, notes).
  - The Field page shows the **damage-over-time chart** with spray dates marked.
  - It also gives a verdict:

| Verdict | Meaning |
|---|---|
| **Recovered** | Damage fell below 2 %; stop curative sprays |
| **Improving** | Damage fell by more than max(2 points, 25 % of the starting value) |
| **Contained** (after a spray) | Damage holding steady; old spots stay visible even when a spray works, so "not spreading" counts as success |
| **Not working** | Damage rose despite the spray. The app suggests products with a **different active ingredient** (possible resistance), checks coverage and rain wash-off, and recommends confirming with the KVK |
| **Spreading – no treatment logged** | Start treatment now |
| **Too early to judge** | Scan taken under 4 days after the spray; products need about 4–7 days |
| **Rescan to see** | Spray logged, no scan after it yet; next rescan date shown (7 days after the spray) |

- **Also handled:**
  - **Remind me** saves the next rescan date to the phone's calendar (`.ics` file), so the farmer does not have to remember to come back;
  - a warning if different diseases appear in one field ("confirm the diagnosis");
  - a warning if a scan's crop does not match the field's crop;
  - low-confidence or unrecognised scans are excluded from the trend, with the reason shown;
  - deleting a field keeps its scans in history.
- **Why needed:** this is the step after diagnosis that no app supports.
- **Problem solved:** stops farmers from repeatedly buying a product the pathogen has become resistant to, and stops them abandoning a spray that is actually working.
- **Limits:** up to 50 fields per farmer and 100 sprays per field.

### 3.10 ★ Community outbreak early warning

- **What:**
  - An **Outbreaks map**. Every confident, geotagged disease scan becomes an anonymous report.
  - Reports of the same disease within **5 km** are grouped (single-linkage clustering, equivalent to DBSCAN with min-samples 1).
  - If **2 or more different farms** are in a group, it is shown as an **outbreak** (red). Otherwise it is an isolated report (amber). Each shows the number of reports and farms, and the trend this week vs last.
  - **"Check my farm"** (GPS or village name, radius 10/25/50 km) lists the diseases reported by *other* farms nearby, with a **pressure score (0–100)**. Each report is weighted by:
    - **distance** (decays with distance);
    - **recency** (half-life 5 days);
    - **severity** (Mild 0.6, Moderate 1.0, Severe 1.4).
  - The score is blended **60 % nearby cases + 40 % local weather risk**. Nearby cases supply the spores; the weather decides whether they infect. Prevention tips for each disease are shown.
  - **On every diagnosis:** when the scan has a location (GPS, or a place name the weather service can find), a **Spreading near you** card says how many other farms within **25 km** reported the *same* disease in the last **14 days**, or that this is the first report nearby. **Warn neighbours on WhatsApp** opens a ready-made message (disease, number of farms nearby, a prevention tip) to forward to the village group.
- **Why needed:** airborne diseases cross field boundaries. By the time a farmer sees spots, the neighbours often already had them.
- **Problem solved:** early, preventive action (a protectant spray before infection), which is cheaper and more effective than curing. The WhatsApp message carries the warning even to neighbours who do not use the app.
- **Trust safeguards:**
  - only **confident** diagnoses count, so one uncertain photo cannot raise a false alarm;
  - healthy, low-confidence, "not recognised" and impossible coordinates (for example 0, 0) are ignored.
- **Privacy safeguards:**
  - positions are rounded to about **2 km**;
  - circles are never drawn smaller than 3 km;
  - no names are shown and distances are rounded to whole kilometres;
  - a farmer's own scans appear only to them and never trigger their own alerts.

### 3.11 ★ Spray calculator, "worth it?" check and harvest-safety lock

- **What (shown under every treatment plan):**
  - **Quantities:** field size in **acre/killa, hectare or kanal** (8 kanal = 1 acre), tank size (default 15 L knapsack) and spray volume (default 200 L per acre) give the **water per round, number of tanks, amount per tank and total for the field** for each product. Mixtures like Bordeaux (copper sulphate + lime) are handled. Doses not given per litre ("as per label", "g per kg seed", "kg per ha") are flagged instead of guessed. **95 of 99 chemical entries and 75 of 106 organic entries convert automatically.**
  - **Calendar:** rounds rotate between products, at the interval from the knowledge base. **Add to my calendar** downloads every round (with the mix per tank) plus a rescan reminder 7 days after the first round as an `.ics` file, which phones open in their calendar app with a 7 AM reminder.
  - **Cost:** the farmer enters prices (₹ per kg or litre) and optional labour per acre per round, and gets the programme total.
  - **Is it worth spraying?** With the crop's value per acre, it estimates:
    1. untreated loss = value × worst-case loss % (from the knowledge base) × severity factor (Mild 0.3, Moderate 0.6, Severe 1.0) × weather factor (0.5 + 0.5 × risk/100, or 0.75 without weather);
    2. crop saved = loss × efficacy (70 % for curable diseases, 30 % for viral ones, because sprays only slow the insect vector);
    3. the verdict:

       | Return per ₹1 spent | Verdict |
       |---|---|
       | ₹2 or more | **Worth spraying** |
       | ₹1–2 | **Borderline** (organic or spot treatment) |
       | Under ₹1 | **Costs more than it saves** |

       Every assumption is listed on screen.
  - **Harvest-safety lock:** with a harvest date, every product gets its "last safe spray date" (harvest minus PHI). A round that would break the PHI is **swapped** to a product with a shorter PHI, or **dropped** with a warning. All 99 chemical entries carry a PHI.
- **Why needed:** this is where farmers actually lose money and health: wrong doses, unnecessary sprays and residue at harvest.
- **Problem solved:** fewer and better-timed sprays, correct doses, safe produce, and a rupee-based reason to spray or not. This directly addresses pesticide overuse.

### 3.12 Supporting features

| Feature | Purpose |
|---|---|
| **Batch scan** (up to 10 photos) | Survey a field row by row in one go |
| **Accounts** (register, sign in, profile with farm location and crops, change password) | Personal history; changing the password logs out old sessions; disabled accounts are blocked |
| **Guest mode** | Anyone can scan without an account; nothing is stored |
| **History** (search, severity filter, detail page, delete, file under a field) | Record keeping; deleting a scan also deletes its photo and feedback |
| **PDF report and CSV export** | Show to an agriculture officer or keep offline. The PDF follows the same safety rule as the screen: no product list for unrecognised or low-quality photos, and a note for uncertain ones. CSV is protected against spreadsheet-formula injection |
| **Dashboard** | Total scans, healthy vs diseased, trend over time, top diseases, severity mix, crops, pathogen types, recent scans, model card with calibration status, farmer-reported accuracy, learning card |
| **Disease Library** | All 38 conditions, searchable by disease, crop, symptom or scientific name |
| **Model card** | Which crops the model knows, its accuracy, and whether it is calibrated, so nobody expects answers for crops it never saw |

---

## 4. The AI model in detail

### 4.1 Why EfficientNet-B0?

| Reason | Detail |
|---|---|
| Accuracy per parameter | EfficientNet scales depth, width and resolution together; B0 is the smallest member with strong accuracy |
| Small and CPU-friendly | **≈ 4.06 million parameters** with our 38-class head; trains and runs on a laptop **without a GPU** |
| Transfer learning | Pre-trained on ImageNet; edge and texture features carry over to lesions |
| Explainable | Works directly with Grad-CAM |
| Alternative kept | ResNet-50 is supported by the same code for comparison |

### 4.2 Data

| Item | Value |
|---|---|
| Dataset | **PlantVillage** (Mohanty et al., 2016) — **54,305** labelled leaf photos, 38 classes |
| Split | **37,905 train / 8,263 validation / 8,137 test** (about 70 / 15 / 15) |
| Leakage prevention | Photos of the *same physical leaf* (from the dataset's leaf map) are kept in the same split, so the test set never contains a leaf the model trained on |
| Class balance | Balanced sampler during training, so rare classes are not ignored |
| Demo set | 320 computer-drawn leaves, only to check the pipeline end to end |

### 4.3 Training setup

| Setting | Value | Why |
|---|---|---|
| Image size | 128 × 128 | Fits CPU training time |
| Epochs | 4 (backbone frozen for epoch 1) | First the new head learns, then the whole network is fine-tuned |
| Optimiser | AdamW, learning rate 0.001 (head) / 0.0002 (backbone), weight decay 0.0001 | Gentle updates to the pre-trained layers |
| Schedule | Cosine with 1 warm-up epoch | Smooth convergence |
| Regularisation | Dropout 0.3, label smoothing 0.1, gradient clipping 1.0 | Less over-confidence and over-fitting |
| Augmentation | Horizontal flip 0.5, vertical flip 0.2, rotation ±25°, colour jitter 0.2, random resized crop (0.7–1.0), Gaussian blur 0.1, random erasing 0.15 | Copes with imperfect real photos |
| Batch / seed | 32 / 42 | Reproducible |
| Hardware / time | AMD Ryzen 7 5700U laptop CPU, no GPU — **about 83 minutes** of training | Shows the project is runnable without special hardware |
| Hyper-parameter search | Optuna support included (optional) | Systematic tuning |

### 4.4 Training curve

| Epoch | Train accuracy | Validation accuracy | Validation macro-F1 |
|---|---|---|---|
| 1 | 63.4 % | 84.4 % | 81.9 % |
| 2 | 91.5 % | 98.5 % | 98.1 % |
| 3 | 97.7 % | 99.3 % | 99.1 % |
| 4 | 98.7 % | **99.4 %** | **99.1 %** |

(Train accuracy is below validation accuracy because augmentation makes training photos deliberately harder.)

### 4.5 Results on the held-out test set (8,137 photos never seen in training)

| Metric | Value |
|---|---|
| **Accuracy** | **99.18 %** |
| **Top-3 accuracy** | **99.96 %** |
| Macro precision | 98.98 % |
| Macro recall | 98.71 % |
| **Macro F1** | **98.83 %** |
| Classes with perfect F1 | 12 of 38 |
| Hardest classes (F1) | Corn Cercospora / Gray leaf spot 89.6 %, Potato healthy 93.3 %, Corn Northern leaf blight 94.6 %, Tomato early blight 95.3 %, Tomato late blight 97.0 % |

The hardest classes are the visually similar ones. Corn gray leaf spot and northern leaf blight are both elongated grey-brown lesions. This is exactly where the trust layer helps: when the model cannot separate them, it lists both.

### 4.6 Honest note

PlantVillage photos are taken in controlled conditions (one leaf, plain background). Accuracy on real field photos will be lower. We do not hide this; we built for it:

- the **trust layer** says "Lower certainty" or "Not recognised" instead of guessing;
- the **active-learning loop** collects real labelled field photos;
- a **PlantDoc fine-tuning** config (real field photos) is ready for the next step.

---

## 5. Technology choices: what and why

| Layer | Technology | Why we chose it |
|---|---|---|
| Frontend | React 18, Vite 5, Tailwind CSS 3, React Router 6 | Fast single-page app, mobile-friendly, quick builds |
| Charts | Recharts | Dashboard, weather and field-trend charts |
| Map | Leaflet + React-Leaflet, OpenStreetMap tiles | Free, open map; no API key needed |
| Icons / HTTP | Lucide React, Axios | Light and consistent |
| Backend | Python 3.13, FastAPI, Uvicorn, Pydantic | Same language as the ML code; async; automatic API docs at `/docs`; strict input validation |
| Database | MongoDB (Motor / PyMongo), with an in-memory fallback | Flexible documents for scans and fields; the demo runs even without MongoDB |
| Security | bcrypt password hashing, JWT tokens with versioning | Passwords never stored in plain text; a password change revokes old logins |
| Weather | OpenWeather API (httpx), cached 10 min | Free tier; current weather plus 5-day forecast and place search |
| Reports | ReportLab | PDF diagnosis report |
| Deep learning | PyTorch, torchvision | Industry standard; EfficientNet and ResNet built in |
| Vision | OpenCV, NumPy, Pillow | Severity segmentation, image handling |
| Evaluation | scikit-learn, Matplotlib, Seaborn, TensorBoard | Metrics, confusion matrix, training curves |
| Tuning | Optuna | Automatic hyper-parameter search |
| Uncertainty | Our own `cropdoc.trust` module (NumPy only) | Conformal prediction and energy OOD; no heavy library needed |
| Testing | pytest, ESLint | Reliability and code quality |

---

## 6. System architecture

```
frontend/  React website — Detect, Dashboard, History, Scan detail, Fields, Field detail,
           Outbreaks, Weather & Risk, Disease Library, Profile, Sign in, Register
backend/   FastAPI server — 42 API endpoints (documented at /docs)
           routers: predict, history, feedback, plots (fields), outbreaks, spray, learning,
                    weather, treatments, dashboard, auth, health
           services: inference, knowledge, risk, weather, tracking, outbreaks, spray, reports, storage
           data/treatments.json (knowledge base)
ml/        "cropdoc" Python package — data prep, training, evaluation, Grad-CAM, severity,
           trust (conformal + OOD), calibration CLI, export
MongoDB    users, predictions (scans), feedback, plots (fields with spray log)
```

- One command runs everything: the backend also serves the built website on port 8000.
- If no trained model is found, the API still starts and explains how to train one. If MongoDB is down, it falls back to memory and says so in the footer.

---

## 7. Quality, safety and privacy

| Area | What we did |
|---|---|
| **Automated tests** | **171 backend tests** (38 of them for the new features) and **104 ML tests** (16 for the trust layer), all passing. Tests use synthetic leaves with *known* lesion areas so severity is checked against real numbers. |
| Input validation | File type checked by content, not extension; size limits; limits on field names, spray dates (not future, not over a year old), area, tank size, prices, harvest date, map radius and time window |
| Access control | Every scan, field and spray log is private to its owner; another farmer's scan or field returns "not found" |
| Privacy | Guest scans are never stored; deleting a scan deletes its photo and feedback; outbreak data is anonymised and rounded to about 2 km |
| Safety in advice | Treatment withheld for unrecognised or low-quality photos, on screen and in the PDF report; cautions on ambiguous diagnoses; viral diseases marked incurable; harvest-safety lock; "the label wins" note; decision-support disclaimer on every page |
| Robustness | Weather, Grad-CAM, severity and uncertainty failures never break a diagnosis; each part degrades gracefully |

---

## 8. Who benefits

| User | Benefit |
|---|---|
| Small and medium farmers | Fast diagnosis, exact doses, fewer wasted sprays, safe harvest, proof of whether a spray worked |
| Villages / farmer groups | Early warning when a disease is spreading nearby, and a one-tap WhatsApp message to pass it on |
| Agriculture officers / KVKs | PDF reports, field history, a map of where diseases are appearing |
| Researchers / model maintainers | A growing set of farmer-labelled field photos, focused on the model's mistakes |
| Environment and consumers | Less unnecessary pesticide, no spraying inside the pre-harvest interval |

---

## 9. Limitations and future work

| Limitation today | Planned next step |
|---|---|
| Trained on lab photos (PlantVillage) | Fine-tune on PlantDoc field photos (config ready) and on farmer-labelled exports |
| 14 crops; no wheat, rice or cotton (Punjab's main crops) | Add wheat yellow rust, rice blast and bacterial blight, and cotton leaf curl from public datasets |
| English-only interface | Punjabi/Hindi text and voice (speech-to-text plus answers grounded in our knowledge base) |
| Needs internet | Export the model to ONNX and run it in the browser for offline diagnosis |
| Website only (WhatsApp is used only to share outbreak warnings) | Full WhatsApp bot interface, because farmers already use WhatsApp |
| Outbreak map needs many users | Pilot with a farmer group or KVK to seed reports |
| Product prices typed by the farmer | Optional local price list per district |
| Weather needs a free OpenWeather key | Already handled: the app works without it and explains what is missing |

---

## 10. Suggested 5-minute demo

1. **Detect:** press the GPS button, then upload a tomato late-blight leaf. Point out the diagnosis, then the **"How sure is the model?"** card ("99 % guarantee, single answer"), then severity %, the Grad-CAM heat map and the severity-aware plan. The **Spreading near you** card shows whether other farms nearby reported the same disease, with the **Warn neighbours on WhatsApp** button.
2. **Uncertain photo:** upload a confusing photo. The card shows **several possibilities** or **Not recognised**, and the treatment is withheld. *"Google Lens would have given a confident answer here."*
3. **Spray calculator:** 2 acres, 15 L tank, prices, crop value. Show the **tanks, grams per tank, cost and "worth spraying" verdict**. Set a harvest date 6 days away and show rounds **swapped or blocked** by the PHI lock. Press **Add to my calendar** to put the rounds and the rescan reminder in the phone's calendar.
4. **Fields:** open a field with a before/after scan and a logged spray. Show the chart and the **"Not working → switch active ingredient"** verdict.
5. **Outbreaks:** press GPS under "Check my farm". Show the **hotspot map** and the **pressure score** blending nearby farms and weather.
6. **Dashboard:** the **"Help the model learn"** queue and the calibration line on the model card.

---

## 11. Likely examiner questions and answers

**Q: Isn't this just an image classifier?**
The classifier is one of eleven parts. Uncertainty guarantees, severity, weather risk, dosing economics, harvest safety, treatment tracking and community outbreak detection are what make it a decision system. None of them can come from a single photo.

**Q: What does "99 % guarantee" mean exactly?**
For new photos from the same distribution as the 8,263 calibration photos, the set the model returns contains the true disease at least 99 % of the time. We verified 98.9 % on 8,137 separate test photos. It is a property of conformal prediction and does not depend on the model being perfect.

**Q: Why not just use the softmax score?**
Softmax scores are not calibrated probabilities; models are over-confident, especially on unfamiliar photos. Our model was trained with label smoothing, so even correct answers often score about 0.8–0.9. Conformal calibration turns raw scores into a set with a measurable error rate.

**Q: How do you detect photos the model doesn't know?**
With the **energy score** of the model's raw outputs. Unfamiliar inputs produce higher energy. The threshold is the 99th percentile on validation photos, so only 1 % of genuine photos are wrongly flagged. A separate leaf-likeness check catches non-plant photos.

**Q: Why did you choose 99 % and not 90 %?**
We first tried 90 %. Because our model is 99 % accurate, that setting produced empty answers for 9.6 % of genuine photos. We changed the tool to pick the strictest level the model can honour automatically. The result: 0.5 % "lower certainty" answers and 99.5 % single-disease answers.

**Q: How is severity calculated?**
OpenCV separates the leaf from the background and finds the discoloured regions. Damaged area divided by leaf area gives a percentage, which falls into 4 bands (2 / 10 / 30 % cut-offs).

**Q: How do you know a spray worked if old spots never disappear?**
That is why a stable damage level after spraying is reported as **Contained**, a success. Only a clear rise (more than 2 points or 25 % of the starting value), at least 4 days after spraying, counts as failure.

**Q: Can one farmer fake an outbreak?**
An outbreak needs reports from **two or more different farms** within 5 km, and only *confident* diagnoses count. A farmer's own reports never raise their own alert.

**Q: What about privacy on the map?**
Positions are rounded to about 2 km, circles are at least 3 km, there are no names, and distances are given in whole kilometres. Your own exact scans are visible only to you.

**Q: How did you choose the economics formula?**
It is transparent rather than "AI": the worst-case loss for each disease comes from the knowledge base and is scaled by severity, weather and treatment efficacy. Every assumption is shown on screen so the farmer can judge it. It is a decision aid, not a promise.

**Q: Will it work on real field photos?**
Lab accuracy (99.18 %) will not fully carry over. That is exactly why the trust layer flags uncertainty, why the feedback and active-learning loop exists, and why PlantDoc fine-tuning is the next step.

**Q: Why rule-based weather risk instead of AI?**
The infection conditions of each disease are established plant-pathology knowledge. Rules are explainable, need no training data and can be checked by an agronomist.

**Q: Does it need a GPU?**
No. Training took about 83 minutes on a laptop CPU, and the model itself answers in well under a second on the same CPU.

---

## 12. Glossary

| Term | Meaning |
|---|---|
| Transfer learning | Re-using a model trained on millions of general images and re-training it for leaves |
| EfficientNet-B0 | A compact, accurate convolutional neural network (≈ 4 million parameters here) |
| Macro-F1 | The average of per-class F1 scores; every disease counts equally, however common |
| Top-3 accuracy | The true disease is among the model's 3 highest guesses |
| Grad-CAM | A heat map of the image regions that most influenced the prediction |
| Conformal prediction | A method that turns model scores into answer sets with a guaranteed error rate |
| α (alpha) | The allowed error rate of the conformal set (α = 0.01 means a 99 % guarantee) |
| Out-of-distribution (OOD) | An input unlike the training data |
| Energy score | A number from the model's raw outputs; higher means less familiar |
| Active learning | Asking for labels on the examples the model is least sure about |
| PHI (pre-harvest interval) | Minimum days between the last spray and harvest |
| Single-linkage clustering | Grouping points where each is within a set distance (5 km) of another in the group |
| KVK | Krishi Vigyan Kendra, the district agricultural extension centre |

---

## 13. Numbers at a glance

| | |
|---|---|
| Crops / conditions | 14 / 38 (26 diseases + 12 healthy) |
| Pathogen types | 19 fungal, 4 bacterial, 2 viral, 1 pest |
| Dataset | 54,305 PlantVillage photos — 37,905 / 8,263 / 8,137 split |
| Model | EfficientNet-B0, ≈ 4.06 M parameters, 128 px input, 4 epochs, about 83 min on CPU |
| Test accuracy / top-3 / macro-F1 | **99.18 % / 99.96 % / 98.83 %** |
| Validation accuracy / macro-F1 | 99.41 % / 99.15 % |
| Conformal guarantee | **99 %**, calibrated on 8,263 photos; **98.9 %** achieved on 8,137 test photos |
| Single-disease answers / lower-certainty answers | 99.5 % / 0.5 % |
| OOD false-alarm rate | 1 % by design |
| Severity bands | < 2 % · 2–10 % · 10–30 % · ≥ 30 % |
| Low-confidence threshold / leaf-likeness threshold | 55 % / 12 % plant pixels |
| Knowledge base | 99 chemical · 106 organic/biological · 105 fertiliser entries · 198 prevention tips · 133 symptom descriptions |
| Dose auto-conversion | 95 / 99 chemical, 75 / 106 organic |
| Spread-risk bands | Low < 25 · Moderate 25–50 · High 50–75 · Very High ≥ 75 |
| Outbreak rules | 5 km clustering, ≥ 2 farms, 5-day half-life, 60/40 cases/weather blend, about 2 km privacy rounding; same-disease check on every diagnosis within 25 km / 14 days |
| Tracking rules | Healthy < 2 %; change > max(2 points, 25 %); judge after ≥ 4 days; rescan at 7 days |
| Spray economics | Severity factor 0.3 / 0.6 / 1.0; efficacy 70 % (30 % viral); worth it at ≥ ₹2 saved per ₹1 |
| Uploads | JPEG/PNG/WebP/BMP, ≤ 10 MB, batch ≤ 10 |
| API | 42 endpoints |
| Tests | 171 backend + 104 ML, all passing |
