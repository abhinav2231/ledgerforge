# Aura Workforce OS (LedgerForge)

## Run this project in 10 steps (Windows)

1. Clone the repository: `git clone https://github.com/abhinav2231/ledgerforge.git`
2. Navigate into the project directory: `cd ledgerforge`
3. Create a virtual environment: `python -m venv .venv`
4. Activate the virtual environment: `.venv\Scripts\activate`
5. Install dependencies: `pip install -r requirements.txt`
6. Create your environment file: `copy .env.example .env`
7. Seed the initial database: `python -m scripts.seed_example`
8. Start the FastAPI server: `uvicorn app.main:app --reload`
9. Open `http://127.0.0.1:8000/docs` in your browser and test `GET /departments`
10. Run the automated test suite: `pytest`
 