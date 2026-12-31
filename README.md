# SnapCircle

SnapCircle is a FastAPI backend for sharing event photos. Each user registers with a live face capture. When an organizer uploads event photos, the backend finds every face in them and matches each face to a registered member. Each member can then list and download only the photos they appear in.

## Demo

An organizer uploads four photos, and each member sees only the photos they are in (with voice and subtitles):

https://github.com/user-attachments/assets/c9ec9734-8606-4152-84a5-07350b7fd786

<details>
<summary>Seven more short videos</summary>

**Register with a face scan**

https://github.com/user-attachments/assets/9fec87c5-b89f-4c04-8c66-cd9519762097

**Log in with a password and an email code**

https://github.com/user-attachments/assets/f51a9a90-6713-4146-bb8c-8791e39db582

**Create an event**

https://github.com/user-attachments/assets/37fbc5fb-6280-4475-90b0-f33ca6c2edfa

**Join an event with its code**

https://github.com/user-attachments/assets/7059dfa7-acb5-446a-96c6-c4f1ee4233ff

**Join late and still get the earlier photos**

https://github.com/user-attachments/assets/22f18608-765e-4e7e-8673-c2c67df7d822

**Manage the people of an event**

https://github.com/user-attachments/assets/da26cee4-3599-4418-807b-b3ebaaeb76d7

**The app on a phone screen**

https://github.com/user-attachments/assets/c7a9548b-a45c-456c-b8b0-f869cca9e29f

</details>

Recorded on the real app with a temporary database. The members are invented, the camera shows a photo of a model instead of a live person, emails go to a local test mailbox, and waiting times are cut (about 197 seconds in the face scan video and 93 in the upload video).

## Screenshots

| **Start page**<br><img src="docs/images/home.jpg" alt="SnapCircle start page" width="400"> | **Face scan**<br><img src="docs/images/face_scan.jpg" alt="Live face scan with a progress ring" width="400"> |
|---|---|
| **Create an event**<br><img src="docs/images/create_event.jpg" alt="Form for a new event with a preview" width="400"> | **Finding faces after an upload**<br><img src="docs/images/finding_faces.jpg" alt="Upload progress: 1 of 4 photos checked" width="400"> |
| **A member sees only their own photos**<br><img src="docs/images/your_photos.jpg" alt="Event page with the three photos of one member" width="400"> | **Joined late, photos already there**<br><img src="docs/images/joined_late.jpg" alt="Photos uploaded before this member joined" width="400"> |
| **The organizer manages people**<br><img src="docs/images/people.jpg" alt="Menu to make a member a co-organizer or remove them" width="400"> | **On a phone**<br><img src="docs/images/phone.jpg" alt="My photos page on a phone" width="200"> |

The names and emails are invented. The people in the pictures are models from free [Pexels](https://www.pexels.com/license/) photos.

## Status

- Runs end to end with Docker Compose on one computer: face capture from a webcam, registration, OTP login, events, photo matching, download and logout were all tested on the real stack.
- 118 automated tests, run against a real PostgreSQL database.
- Face matching was measured on 40 people: 118 of 120 right matches, no wrong ones.
- Not deployed to a server yet. HTTPS and a server setup are the next steps.

## How it works

1. **Face capture (WebSocket).** The client streams camera frames to `/api/v1/face_capture/ws/face-capture`. RetinaFace detects the face. The frame is accepted only if the face is big, sharp and steady enough. The crop is kept in Redis for 5 minutes under a temporary id.
2. **Register.** `POST /api/v1/users/register` creates the account with that temporary id. The face crop is read once (GETDEL), turned into a 512-d InsightFace (buffalo_l) embedding, and stored as a pgvector `vector(512)`.
3. **Login (2 steps).** Password check with a username or email, then a 6-digit OTP sent by email (SMTP) or SMS (Twilio). Login returns a short-lived JWT access token. A rotating refresh token is set as an httpOnly cookie, with reuse detection per token family.
4. **Events.** A user creates an event (with a group photo) and gets a join code. Others join with the code, and are matched to the photos uploaded before they joined. The organizer can add co-organizers.
5. **Photo upload.** The organizer or a co-organizer uploads photos. Each photo is saved under a server-generated name and sent to a Celery worker. The worker detects faces, computes embeddings and matches them by cosine similarity (threshold 0.47) against the event members.

## Tech stack

FastAPI (async), SQLAlchemy 2 (asyncpg), PostgreSQL 17 with pgvector, Alembic, Redis 8, Celery, RetinaFace + InsightFace, PyJWT, slowapi rate limiting, Hydra config, Docker Compose, pytest.

## Project layout

```
src/
  main.py            app, lifespan (DB + Redis), /health
  api/v1/endpoints/  routers: user (register, login, face capture), event (events, participants, photos)
  services/v1/       business logic (user, auth, event, face, Celery tasks)
  repository/        database access (SQLAlchemy)
  models/            ORM tables
  schemas/v1/        Pydantic request/response models
  core/              settings, security (password, OTP, JWT), logging
  db/                Postgres and Redis connections
  exception/         custom exceptions + global handlers
  tests/             unit and integration tests
alembic/             database migrations
config/              Hydra config for face capture
Docker/              Dockerfile.base, Dockerfile.api, Dockerfile.worker
```

Request flow: **router → service → repository**, wired with FastAPI `Depends`. Errors are custom exceptions with a status code, and they are returned as `{"Success": false, "error": "..."}`.

## Run with Docker

**1. Get the code**

```bash
git clone https://github.com/Harishkassa/Snapcircle.git
cd Snapcircle
```

**2. Download the face models** (about 400 MB; they are not in this repository or in the Docker images)

```bash
curl -L -o buffalo_l.zip https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip
unzip buffalo_l.zip -d buffalo_l
rm buffalo_l.zip
mkdir -p deepface_weights
curl -L -o deepface_weights/retinaface.h5 https://github.com/serengil/deepface_models/releases/download/v1.0/retinaface.h5
```

The `.onnx` files must be directly inside `buffalo_l/`. InsightFace shares its models for non-commercial research use only.

**3. Fill in the settings and start**

```bash
cp .env.example .env              # then fill in real values
docker build -f Docker/Dockerfile.base -t my-base-image:latest .
docker compose up --build
```

- Web pages: http://localhost:8000. Start with **Register**, which needs a camera.
- API: http://localhost:8000/api/v1. Docs: http://localhost:8000/docs
- Health: `GET /health` returns 200 when PostgreSQL and Redis both answer, otherwise 503.
- Services: `app` (FastAPI), `worker` (Celery), `db` (PostgreSQL with pgvector, built from `Docker/Dockerfile.db`), `cache` (Redis).
- The model folders `./buffalo_l` and `./deepface_weights` are mounted into the app and the worker.

Database migrations:

```bash
docker compose run --rm --no-deps app alembic upgrade head
```

- Back up first: `docker exec fastapi_postgres sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup.dump`
- A new, empty database: start the app once, which creates the tables, then run `alembic stamp head` in the same way.
- Alembic is in the image from this version on, so rebuild the base image first if yours is older.
- Coming from a version that stored embeddings as JSONB: stop `app` and `worker`, run `docker compose up -d --build db` (same data volume), run the migration, then start them again.

PostgreSQL and Redis are published on this computer only: `localhost:5434` and `localhost:6379`.

### Images on Docker Hub

After every merge to `main` that passes the tests, GitHub Actions builds two images and pushes them to Docker Hub: `myapp-api` and `myapp-worker`, tagged `latest` and with the commit id. They are meant for a server. They hold the code and libraries only, so they also need `.env`, PostgreSQL with pgvector, Redis and the face models. `docker-compose.yaml` builds from the code and does not use them.

## Tests

```bash
pytest src/tests
```

Most tests need PostgreSQL at the host in `.env`; Redis, Celery and the face models are replaced by fakes. **They drop every table in `TESTPOSTGRES_DB`**, so never point it at a database you want to keep.

## Checking the match threshold

```bash
docker compose run --rm --no-deps app python -m scripts.evaluate_match_threshold --people people --strangers test_images
```

Put photos in `people/<name>/`. The script compares same-person and different-person scores and shows what each threshold would keep and let in.

## Main endpoints

All routes are under `/api/v1`. The running app lists every route with its body at `/docs`.

| Area | Routes |
| --- | --- |
| Face capture | `WS /face_capture/ws/face-capture` |
| Users | register, get/update/delete own account, matched photos |
| Auth | `/users/auth/login/email-otp`, `/users/auth/login/mobile-otp`, `/users/auth/verify-otp`, `/users/auth/refresh`, `/users/auth/resend-otp/*`, `/users/logout`, `/users/forgot-password`, `/users/reset-password` |
| Events | create, get, update, delete, join by code, joined events |
| Members | list participants, add/remove co-organizer, remove participant, organizer step-down |
| Photos | upload event photos (organizer or co-organizer), download one photo or its thumbnail (organizer, co-organizer, or a member who is in it), the event's group photo (members) |

## Security notes

- Passwords are hashed with bcrypt, OTPs are stored hashed in Redis with a TTL, and refresh tokens are stored as SHA-256 hashes.
- An OTP is deleted after 5 wrong tries on the account, from any IP address (`OTP_MAX_TRIES`). A resent OTP starts again with 5. Only the newest OTP works, whether it was sent by email or SMS.
- Users can only change their own account, and see only the username of others. Only members can view an event. Only the organizer can edit or delete it.
- Login, forgot-password, resend-OTP and reset-password give the same answer for unknown and known emails.
- The refresh cookie is `httpOnly`, `SameSite=strict` and `Secure` (configurable with `COOKIE_SECURE`).
- Uploaded files never keep the client's filename.
- Login, OTP, upload, join and token routes are rate limited per IP, and the face-capture WebSocket limits connections, frame size and time. The IP is the real connection's; `X-Forwarded-For` is ignored. Behind a reverse proxy, start uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy ip>`, or every user will share one limit.

## Known limitations

- Face matching uses one fixed cosine threshold (0.47). On 40 people from the LFW dataset it found 98% of the right matches with no wrong ones, but relatives who look alike and dark event photos have not been tested.
- Photo uploads search the registered faces with an approximate index (HNSW), so in a very large event a match can occasionally be missed. A late joiner is compared with every unmatched face of the event instead, which misses nothing but gets slower as an event grows.
- The API and the worker each load the face models, about 2.6 GB of memory together. The worker runs one process for this reason.
- Photos are stored on the local disk. The S3 client in the code is not used yet.
- When a user account is deleted, the event member counts are not reduced.
