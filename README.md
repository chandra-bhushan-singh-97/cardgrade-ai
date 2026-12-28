# CardGrade AI – Authenticity Screening MVP

Phone-first starter for a human-in-the-loop trading-card authenticity workflow.

## What works in this MVP
- Next.js web screen with file upload and browser live-camera capture.
- FastAPI endpoint accepting front and back images.
- Local image storage and SQLite database by default.
- Basic resolution, blur, brightness and card-boundary quality checks.
- Inspection history and report payload.
- Supports `sports`, `pokemon_tcg` and `other_tcg` categories.

## What it does NOT do
This starter does **not** classify cards as genuine or counterfeit, compare against a verified reference database, detect printing forgeries, authenticate materials, or issue certificates. Its output is a capture-quality assessment and an inspection record only. Do not interpret `good` capture quality as authenticity.

## Run backend (Python 3.11+ recommended)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
API docs: http://localhost:8000/docs

## Run frontend (Node 20+)
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:3000

Camera access requires localhost or HTTPS and browser permission. On a phone, open the app through an HTTPS deployment or a secure local-network setup; plain HTTP on a remote IP may block camera access.

## API
- `GET /health`
- `POST /api/v1/inspections` – multipart: `category`, `front`, `back`, optional `card_name`, `set_name`, `card_number`
- `GET /api/v1/inspections`
- `GET /api/v1/inspections/{public_id}`

## Database tables
- `users`
- `card_references`
- `inspections`

Tables are created automatically for local development. Use Alembic migrations before production.

## Next engineering steps
1. Add authentication and organisation/tenant isolation.
2. Move image files to private S3 storage and use signed URLs.
3. Add a `reference_images` and `inspection_findings` table rather than storing all findings in JSON.
4. Build expert review and audit history.
5. Add reference matching only after obtaining licensed, verified reference images.
6. Train/evaluate category-specific anomaly models using physical-card-level train/test splits.
7. Add controlled-light/macro capture for features that phone RGB images cannot establish.

## Security notes
Local demo only. Add authentication, file-content verification, malware scanning, rate limits, strict upload quotas, private storage, retention controls and audit logging before exposing it publicly.


## Raw and slabbed inspection modes

The inspection form now records `inspection_mode` as either `raw` or `slabbed`.
This is workflow metadata only. The current application still performs capture-quality
checks and does not authenticate a card, grading label, certification number, or slab.

Existing SQLite/PostgreSQL databases receive an additive `inspection_mode` column
when the API routes load. New databases receive the column from the SQLAlchemy model.


## OCR-based card identification (experimental)

When the user clicks Create Inspection, the backend now runs EasyOCR on the front and
back images and stores OCR text plus conservative rule-based suggestions in
`quality_report.identification`. For slabbed mode it also looks for grading-company
and certification-number text. These are OCR observations only, not certification
verification, card authentication, reference matching, or counterfeit detection.

Install the added dependency with `pip install -r requirements.txt`. The first OCR
request may download model weights and can take longer than subsequent requests.
