# CropDoc – Smart Crop Disease Detection & Treatment Recommendation

Take a photo of a sick leaf and get the disease name, how serious it is, what to spray, and whether the
coming weather will spread it.

7th-semester Minor Project · CSE Department · UIET, Panjab University, Chandigarh
Team: Swati (UE233104), Shivam (UE233093), Vivek (UE233115)

Full description of the project: [docs/PROJECT_OVERVIEW.md](docs/PROJECT_OVERVIEW.md)

| Folder | Contents |
|---|---|
| `frontend/` | Website – React, Vite, Tailwind CSS |
| `backend/` | Server – FastAPI, MongoDB, treatment knowledge base, weather risk, PDF/CSV reports |
| `ml/` | Python package `cropdoc` – training, prediction, Grad-CAM heat map, severity |
| `docs/` | Project overview |

## What you need

- **Python 3.13** (3.11 and 3.12 also work). Very new Python versions may not have PyTorch builds yet.
- **Node.js 18 or newer** (with npm)
- **Git**
- **MongoDB Community Server** – optional. Without it the app keeps data in memory, and the data is lost
  when the server stops.

## Setup on a new laptop

The commands are for Windows PowerShell. Differences for macOS/Linux are shown in the comments.

**1. Download the code**

```powershell
git clone https://github.com/VivekSingla20/CropDoc.git
cd CropDoc
```

**2. Python environment (server and AI)**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
python -m pip install --upgrade pip
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r ml/requirements.txt -r backend/requirements.txt
pip install -e ml
```

- If PowerShell refuses to run `Activate.ps1`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.
- The `torch` line installs the CPU-only build, which is all the app needs. To train on an NVIDIA graphics
  card, use the install command from https://pytorch.org/get-started/locally/ instead.

**3. Website**

```powershell
cd frontend
npm ci
npm run build
cd ..
```

**4. Settings (optional – the app runs without this step)**

```powershell
Copy-Item backend\.env.example backend\.env      # macOS/Linux: cp backend/.env.example backend/.env
```

Then edit `backend/.env`:

- `OPENWEATHER_API_KEY` – free key from https://openweathermap.org/api. Weather and spread risk need it.
- `SECRET_KEY` – a long random string, for example from
  `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- `MONGODB_URI` / `MONGODB_DB` – only if MongoDB is not at `mongodb://localhost:27017`.

**5. Start the app**

```powershell
cd backend
python -m uvicorn app.main:app --port 8000
```

Open http://localhost:8000 (API documentation: http://localhost:8000/docs). Every laptop starts with an
empty database, so register a new account to save scans.

For live editing of the website, keep the server running, run `npm run dev` in `frontend/` in a second
terminal, and open http://localhost:5173.

**6. Run the tests**

```powershell
cd backend
python -m pytest
cd ..\ml
python -m pytest
```

## The detection model

Only the small **demo model** is in the repository (`ml/runs/demo/best.pt` – 8 classes, trained on
computer-drawn leaves). The server uses it until the real model is trained. It gives correct-looking results
only for the sample pictures in `ml/data/demo/test/<class>/`, not for real leaf photos.

To train the real 38-class model, download PlantVillage (about 3 GB, not in the repository) and train:

```powershell
cd ml
git clone --depth 1 --filter=blob:none --sparse https://github.com/spMohanty/PlantVillage-Dataset.git data/plantvillage_raw
git -C data/plantvillage_raw sparse-checkout set raw/color
python scripts/prepare_dataset.py --source data/plantvillage_raw/raw/color --output data/PlantVillage
python -m cropdoc.train --config configs/efficientnet_b0.yaml        # with an NVIDIA graphics card
python -m cropdoc.train --config configs/efficientnet_b0_cpu.yaml    # CPU only (shorter schedule)
```

The trained model is saved as `ml/runs/efficientnet_b0/best.pt`, and the server uses it automatically the
next time it starts. Training output is not uploaded to GitHub by default. To share a trained model, add it
by hand with `git add -f ml/runs/efficientnet_b0/best.pt` (GitHub refuses files larger than 100 MB).

## Not included in this repository

- `backend/.env` – private settings; create it from `backend/.env.example`.
- The PlantVillage dataset – see above.
- Uploaded leaf photos and database contents. The demo account mentioned in the project overview exists
  only on the original laptop.
- `reference repo/` – an outside project that was used only as a guide.
