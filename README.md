# ระบบเช็คชื่อ รร.สอนพิเศษครูหมวย · KM Attendance

ระบบสำหรับเจ้าหน้าที่ (staff/admin) ของโรงเรียนกวดวิชา: จัดการนักเรียน, ออก/พิมพ์บัตรนักเรียนที่มี QR,
สแกนเช็คชื่อเข้า-ออกด้วยกล้อง หรือพิมพ์รหัส/ชื่อนักเรียน, เช็คชื่อแบบแมนนวล, แก้ไข/ลบการเช็คชื่อ, แดชบอร์ดปฏิทิน, ตารางเรียน, ผ่อนชำระ และรายงานรายได้แบบตาราง

Staff-only attendance system: students CRUD, printable QR student cards, webcam scanning or check-in by
student ID / name, manual check-in, edit and delete check-ins, a calendar dashboard, timetable,
installments and table reports.

## Stack
- **Backend:** FastAPI + SQLModel (SQLAlchemy) + SQLite (WAL) + Alembic · argon2 passwords · JWT in an httpOnly cookie (or `Authorization: Bearer`)
- **Frontend:** React + Vite + TypeScript + Tailwind v4 + shadcn/ui-style components · `html5-qrcode`
- Datetimes are stored as UTC; business dates (`attend_date`) and display use `Asia/Bangkok`. No raw SQL, so moving to Postgres later only needs a new `APP_DATABASE_URL`.

## Project layout / โครงสร้าง

```
backend/
  app/
    controllers/    # HTTP only (FastAPI routers): parse request -> call service -> response. No DB queries.
    services/       # business rules: scan in/out, duplicate window, hours rounding, card reissue, audited edits, dashboard
      card_render.py  # pure rendering of card PNG / QR / A4 PDF (no DB)
      photo_storage.py
    repositories/   # every database query (SQLModel sessions)
    schemas.py      # DTOs: request/response models
    models.py       # tables (5 tables of phase 1)
    deps.py         # dependency wiring: session -> repositories -> services, auth guards
    errors.py       # domain errors (NotFound, Conflict, ...) mapped to HTTP codes in main.py
    security.py     # argon2 + JWT
    cli.py          # create-admin, forgotten-checkouts
  alembic/          # migrations (render_as_batch=True for SQLite)
  tests/            # pytest
frontend/           # React app (pages: Login, Scan, Students + detail/packages, Courses, Dashboard, Card print)
```

Request flow: `controller -> service -> repository -> SQLModel`. Services receive repositories through
FastAPI dependencies (`app/deps.py`), so they can be unit-tested with real or fake repositories
(see `tests/test_services_unit.py`).

## Tables
- Phase 1: `staff_users`, `students`, `student_cards`, `attendance`, `attendance_edits`
- Phase 2: `courses`, `enrollments` (a package a student bought), `quota_ledger` (append-only quota movements)
- Phase 3: `teachers`, `rooms`, `classes` (recurring weekly class), `class_sessions` (one lesson on one date)
- Phase 4: `teacher_pay_adjustments` (bonus / deduction lines, voided never deleted); `quota_ledger.amount` (money returned on a refund)
- Phase 5: `payments` (money received per package, installments, voided never deleted); `enrollments.price_paid` renamed to `price` (agreed course price). Migration 0006 turns every existing package into one payment of its full price.

See `app/models.py`. All links are real foreign keys (migrations 0003/0004 rebuild the SQLite tables with `batch_alter_table`; existing rows are kept, see `test_upgrade_preserves_existing_rows`).

## Setup / การติดตั้ง

There are two ways to run the system:

| | For | What runs |
|---|---|---|
| **A. Local dev (Windows)** | developing, trying things on a laptop | Python venv + Vite dev server (two terminals) |
| **B. Docker** | the school's server (home server / mini PC) | one container: API + built website on port 8000 |

### A. Local development on Windows / เครื่องพัฒนา

Requirements: **Python 3.12+** and **Node.js 22+** (LTS). ต้องมี Python และ Node.js ก่อน

**1. Backend (terminal 1)**

```powershell
cd backend
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

Open `backend\.env` and set `APP_SECRET_KEY` to a long random string (แก้ `APP_SECRET_KEY` เป็นข้อความสุ่มยาวๆ). One way to make one:

```powershell
.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Create the database and the first admin. The command asks for a password. สร้างฐานข้อมูลและบัญชีเจ้าของ (ระบบจะถามรหัสผ่าน):

```powershell
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m app.cli create-admin --username admin --name "ครูหมวย"
```

Start the API on port 8001 (the Vite dev server forwards `/api` there):

```powershell
.venv\Scripts\uvicorn app.main:app --reload --port 8001
```

**2. Frontend (terminal 2)**

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The webcam only works on `http://localhost` or HTTPS (กล้องใช้ได้เฉพาะ localhost หรือ HTTPS).

**Demo data (optional) / ข้อมูลทดลอง** goes in its own database file, so it never mixes with real data:

```powershell
cd backend
$env:APP_DATABASE_URL="sqlite:///./data/demo.db"
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m app.cli create-admin --username admin --name "ครูหมวย"
.venv\Scripts\python -m app.cli seed-demo --full
.venv\Scripts\uvicorn app.main:app --reload --port 8001
```

Close that terminal (or `Remove-Item Env:APP_DATABASE_URL`) to go back to the real `data\app.db`.

### B. Production with Docker / ใช้งานจริงด้วย Docker

Requirements: Docker with Compose (Docker Desktop on Windows/macOS, Docker Engine on Linux).

```bash
cp backend/.env.example backend/.env      # set APP_SECRET_KEY, APP_SCHOOL_NAME
docker compose up -d --build              # build the image and start it in the background
docker compose exec app python -m app.cli create-admin --username admin --name "ครูหมวย"
```

The site is now on http://localhost:8000 (only on this machine). What the container does:
- builds the React app, then serves it and the API from one Python process on port 8000;
- runs `alembic upgrade head` every time it starts, so a new version upgrades the database by itself;
  **never edit a migration that a released version already has**: a database already at that revision
  skips it (that is how v1.0.3 missed `course_type_changes`, fixed by 0012). Add a new migration instead;
- keeps everything that changes in the `km-data` volume (`/app/backend/data`): `app.db`, student photos and the uploaded logo;
- has Thai fonts (Garuda, Noto Sans Thai) and `libraqm` so the PNG/PDF cards render Thai correctly;
- runs as a normal user (uid 1000), not root, and reports its health from `/api/health` (`docker ps` shows `healthy`).

Useful commands / คำสั่งที่ใช้บ่อย:

```bash
docker compose logs -f app                # see the log
docker compose restart app
docker compose down                       # stop (the data volume stays)
docker compose exec app python -m app.cli forgotten-checkouts
```

#### HTTPS with Tailscale (needed for the webcam) / เปิด HTTPS ด้วย Tailscale

The webcam needs HTTPS on any address other than localhost. On the server:

```bash
sudo tailscale serve --bg 8000            # https://<machine>.<tailnet>.ts.net
```

Every device on your tailnet (the front-desk tablet, the owner's phone) can then open that address. Keep
`APP_COOKIE_SECURE=true` (the compose file's default). Set `APP_COOKIE_SECURE=false` only if you open the
site over plain `http://` on a local network.

#### Update to a new version / อัปเดตเวอร์ชันใหม่

```bash
git pull
docker compose up -d --build              # migrations run on start; data is kept
```

#### Backup and restore / สำรองและกู้ข้อมูล

`km-backup` (inside the image) writes two files into `data/backups/` and keeps the newest 14 of each (`KM_BACKUP_KEEP`):

- `app-<time>.db`: an online SQLite backup of the database, safe even during check-ins
- `files-<time>.tar.gz`: student photos (`photos/`) and the uploaded logo

On the server `data/backups/` is the folder `/opt/kru-muay/backups` (a bind mount, outside the `km-data` volume), so the
backups survive even if the volume is deleted. `km-backup` also runs automatically before every Watchtower update.

```bash
docker compose exec app km-backup              # by hand; prints the new file names
```

Nightly at 02:30 on the server (`crontab -e`):

```bash
30 2 * * * cd /opt/kru-muay && docker compose exec -T app km-backup nightly >/dev/null
```

The folder is still on the same disk as the database: copy it off the machine as well, for example to Google
Drive with `rclone sync /opt/kru-muay/backups gdrive:kru-muay-backups` in the same cron, or to a USB disk.

Restore: stop the app, delete the old `app.db-wal` / `app.db-shm` (left over if the app stopped badly, they
would be replayed onto the restored file), copy the database back in (and the photos if needed), start again.
A `cleanup-<time>.db` (made before a Clean up delete) is restored the same way.

```bash
docker compose stop app
docker compose run --rm --no-deps --entrypoint sh app -c "rm -f data/app.db-wal data/app.db-shm"
docker compose cp backups/app-20261222-023000-nightly.db app:/app/backend/data/app.db
docker compose run --rm --no-deps --entrypoint sh app -c "tar -xzf data/backups/files-20261222-023000-nightly.tar.gz -C data"   # photos + logo
docker compose start app
```

**กู้ข้อมูล:** หยุดแอป → ลบไฟล์ `app.db-wal` กับ `app.db-shm` เก่าทิ้งก่อน (ถ้าแอปดับกลางคันไฟล์นี้อาจค้าง แล้วจะไปทับข้อมูลที่กู้มา)
→ copy ไฟล์ backup `.db` กลับเป็น `app.db` → ถ้าต้องการรูปด้วยให้แตกไฟล์ `files-....tar.gz` → เปิดแอป ตามคำสั่ง 5 บรรทัดด้านบน
(ไฟล์ `cleanup-....db` ที่ได้ตอนลบคอร์สใน Clean up ก็กู้แบบเดียวกัน)

On the dev machine (`docker-compose.yml` in the repo root) there is no bind mount: the backups stay in the volume,
copy them out with `docker compose cp app:/app/backend/data/backups ./backups`.

**Move the current Windows data into Docker / ย้ายข้อมูลเดิมเข้า Docker:** `docker compose up -d`, then
`docker compose stop app`, `docker compose cp backend/data/app.db app:/app/backend/data/app.db` (and
`backend/data/photos`, `backend/data/logo.png` if you have them), then `docker compose start app`.

Keep the data in the Docker volume (or a folder on a Linux server). Do not bind-mount a Windows folder for
the database: SQLite's locking does not work through it and the app crashes.

### Settings (`backend/.env`) / ค่าตั้งระบบ

| Variable | Default | What it does |
|---|---|---|
| `APP_SECRET_KEY` | dev value | Signs login tokens. **Must** be a long random string in production. |
| `APP_DATABASE_URL` | `sqlite:///./data/app.db` | Database. Docker fixes it to `/app/backend/data/app.db`. |
| `APP_DATA_DIR` | `./data` | Photos, the uploaded logo, SQLite files. Docker: `/app/backend/data`. |
| `APP_SCHOOL_NAME` | `รร.สอนพิเศษครูหมวย` | Name on the site and on the cards. |
| `APP_STUDENT_CODE_PREFIX` | `KM-` | Student codes: KM-0001, KM-0002, ... |
| `APP_TIMEZONE` | `Asia/Bangkok` | Business dates and display. |
| `APP_DUPLICATE_SCAN_SECONDS` | `60` | A second scan within this time is ignored. |
| `APP_JWT_EXPIRE_MINUTES` | `720` | How long a login lasts (12 h). |
| `APP_COOKIE_SECURE` | `false` (`true` in compose) | `true` when the site is served over HTTPS. |
| `APP_CARD_FONT_PATH`, `APP_CARD_FONT_BOLD_PATH` | auto | A `.ttf` with Thai + Latin for the PNG/PDF cards. |
| `APP_CARD_LOGO_PATH` | – | A fixed logo file. Normally the owner uploads the logo in Settings. |

## Tests / การทดสอบ

```powershell
cd backend
.venv\Scripts\python -m pytest            # API, services, migrations (fresh temp database per test)
```

```powershell
cd frontend
npm test                                  # vitest
npm run build                             # type check + production build
```

```bash
docker build -t km-attendance .           # the same image CI builds
```

## CI/CD (GitHub Actions)

`.github/workflows/ci.yml` runs on every push to `main`/`master`, on pull requests, and by hand:

1. **backend**: Python 3.13, `pip install`, `pytest`
2. **frontend**: Node 24, `npm ci`, `npm test`, `npm run build`
3. **docker** (after both pass): builds the image, starts it, checks `/api/health` and `km-backup`.
4. **CD, only for a tag `v*`**: pushes the image to `ghcr.io/<owner>/<repo>` with the tags `1.2.0`, `1.2`,
   the commit sha and `latest`, using the built-in `GITHUB_TOKEN` (no secrets to set up). The server's
   Watchtower sees the new `latest` within 5 minutes and updates itself.

Release a version / ปล่อยเวอร์ชันใหม่ขึ้น server:

```powershell
git tag v1.0.0
git push origin v1.0.0
```

Pushes to `main` only test and build; nothing reaches the server until you tag. The workflow starts once the
repository is on GitHub (`git remote add origin ...` and push).

## Deploy to the server (CD) / ติดตั้งบนเครื่อง server

The server pulls new versions itself (pull-based): no SSH, no open ports, GitHub never logs into it.
Commands for Ubuntu / Debian; run them on the server.

**1. Docker and Tailscale**

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER          # log out and in again
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

**2. Let the server read the image** (only if the GitHub package is private; a public one needs no login).
On GitHub: Settings → Developer settings → Personal access tokens → Tokens (classic) → scope **`read:packages` only**.

```bash
docker login ghcr.io -u <github-user>          # paste the token as the password
```

For a public package still create the file Watchtower reads: `mkdir -p ~/.docker && [ -f ~/.docker/config.json ] || echo '{}' > ~/.docker/config.json`.

**3. Server folder with the compose file and `.env`**

```bash
sudo mkdir -p /opt/kru-muay && sudo chown $USER /opt/kru-muay && cd /opt/kru-muay
mkdir -p backups && sudo chown 1000:1000 backups   # the app runs as uid 1000 and writes backups here
curl -fsSLo docker-compose.yml https://raw.githubusercontent.com/<owner>/<repo>/master/deploy/docker-compose.yml
curl -fsSLo .env https://raw.githubusercontent.com/<owner>/<repo>/master/deploy/.env.example
```

(For a private repo copy the two files with `scp` or a USB stick instead: `deploy/docker-compose.yml` and
`deploy/.env.example` → `.env`.) Then edit `.env`:

```bash
KM_IMAGE=ghcr.io/<owner>/<repo>        # lower case
KM_TAG=latest                          # follow every release; a fixed version (1.2.0) stops auto-updates
APP_SECRET_KEY=<long random string>    # python3 -c "import secrets; print(secrets.token_urlsafe(48))"
APP_SCHOOL_NAME=รร.สอนพิเศษครูหมวย
```

**4. First run**

```bash
docker compose up -d
docker compose ps                      # km-attendance "healthy", km-watchtower "Up"
docker compose exec app python -m app.cli create-admin --username admin --name "ครูหมวย"
sudo tailscale serve --bg 8000         # https://<machine>.<tailnet>.ts.net  (HTTPS for the webcam)
```

Add the nightly backup cron from "Backup and restore" above (backups land in `/opt/kru-muay/backups`). Moving the current data in: see "Move the
current Windows data into Docker".

**Updates** happen by themselves after `git push origin vX.Y.Z`: Watchtower backs up the database
(`km-backup pre-update`), pulls the image, restarts the app (migrations run on start) and deletes the old image.
`docker logs km-watchtower` shows what it did. (Watchtower here is the maintained fork `nickfedor/watchtower`; the
original `containrrr/watchtower` is archived and does not start on Docker Engine 29+.) Watchtower only touches containers labelled for it, never other
containers on the server.

**Deploy by hand / อัปเดตทันทีไม่ต้องรอ 5 นาที:**

```bash
cd /opt/kru-muay && docker compose pull && docker compose up -d
```

**Roll back / ย้อนเวอร์ชัน:** set `KM_TAG` in `.env` to the previous version (for example `1.1.0`, or a commit
sha), then `docker compose up -d`. A fixed tag stops Watchtower from moving it forward; set `KM_TAG=latest`
again once a fixed release is out. If the new version had already changed the database, restore the
`pre-update` backup too (see "Backup and restore").

### Example: a real server setup / ตัวอย่างติดตั้งจริงทีละขั้น

ตัวอย่างนี้ใช้ user `pun` บน Ubuntu ที่ลง Docker และ Tailscale แล้ว และเคย `docker login ghcr.io` แล้ว
ใช้โฟลเดอร์ `/opt/kru-muay` ก็ได้ หรือโฟลเดอร์ธรรมดาใน home เช่น `~/kru-muay` ก็ได้ ทำงานเหมือนกัน
(ตัวอย่างนี้ใช้ `~/kru-muay` เลยไม่ต้อง sudo ตอนสร้างโฟลเดอร์)

**บน server ต้องมีแค่นี้** สคริปต์ `entrypoint.sh` กับ `km-backup` อยู่ใน image แล้ว ไม่ต้องเอาไป

```
~/kru-muay/
├── docker-compose.yml   ← deploy/docker-compose.yml จาก repo
├── .env                 ← deploy/.env.example แล้วกรอกค่า
└── backups/             ← โฟลเดอร์ว่าง ไฟล์ backup จะมาอยู่ที่นี่
```

**1. สร้างโฟลเดอร์** (บน server)

```bash
mkdir -p ~/kru-muay/backups && cd ~/kru-muay
sudo chown 1000:1000 backups
```

ทำไมต้อง `chown 1000:1000`: แอปใน container ไม่ได้รันเป็น root แต่รันเป็น user หมายเลข 1000 (ปลอดภัยกว่า)
โฟลเดอร์ `backups` เป็นโฟลเดอร์จริงของ server ที่ต่อเข้าไปใน container (bind mount) user 1000 จึงต้องมีสิทธิ์เขียน
ถ้า user ของคุณบน server เป็น uid 1000 อยู่แล้ว (ดูด้วย `id -u`) คำสั่งนี้ไม่เปลี่ยนอะไร ถ้าไม่ได้ทำ `km-backup` จะแจ้งว่าเขียนไม่ได้

**2. เอาไฟล์ขึ้น server** (บน laptop ในโฟลเดอร์โปรเจกต์ PowerShell)

```powershell
scp deploy/docker-compose.yml deploy/.env.example pun@<server>:~/kru-muay/
```

**3. ตั้ง `.env`** (บน server)

```bash
cd ~/kru-muay
mv .env.example .env
openssl rand -hex 32          # ก๊อปผลลัพธ์ไปใส่ APP_SECRET_KEY
nano .env
chmod 600 .env
```

ตัวอย่าง `.env` ที่กรอกแล้ว:

```bash
KM_IMAGE=ghcr.io/punmung-66/supplementaryschool
KM_TAG=latest
APP_SECRET_KEY=3f9c1e7a5b2d4c8e9f0a1b2c3d4e5f60718293a4b5c6d7e8f9012a3b4c5d6e7f   # ใช้ของคุณเอง ห้ามใช้ค่านี้
APP_COOKIE_SECURE=true
APP_SCHOOL_NAME=รร.สอนพิเศษครูหมวย
```

ชื่อ image กับ tag แยกกัน: ที่ GitHub แสดงเป็น `ghcr.io/punmung-66/supplementaryschool:babd9561...` ส่วนหน้า `:`
คือชื่อ image (`KM_IMAGE` ไม่เปลี่ยนตลอด) ส่วนหลัง `:` คือ tag (`KM_TAG`) แต่ละเวอร์ชันมีหลาย tag ให้เลือก:
`1.0.0`, `1.0`, commit sha ยาว และ `latest`

**4. เปิดระบบ**

```bash
docker compose pull
docker compose up -d
docker compose ps                     # km-attendance (healthy), km-watchtower Up
curl -s http://127.0.0.1:8000/api/health    # {"ok":true}
docker compose exec app python -m app.cli create-admin --username admin --name "ครูหมวย"
sudo tailscale serve --bg 8000
tailscale serve status                # https://<เครื่อง>.<tailnet>.ts.net ← เปิดจากแท็บเล็ต/มือถือ
docker compose exec app km-backup     # ลอง backup แล้ว ls backups/
```

**5. backup ทุกคืนตี 2 ครึ่ง** (`crontab -e`)

```
30 2 * * * cd ~/kru-muay && docker compose exec -T app km-backup nightly >/dev/null
```

**ปล่อยเวอร์ชันใหม่** (บน laptop) แล้วรอ CI ผ่าน server จะอัปเดตเองภายใน 5 นาที (backup ให้ก่อน):

```powershell
git tag v1.0.1
git push origin v1.0.1
```

ไม่อยากรอ: บน server `cd ~/kru-muay && docker compose pull && docker compose up -d`

**ย้อนกลับไปเวอร์ชันก่อน** (บน server): แก้ `.env` เป็น `KM_TAG=1.0.0` แล้ว

```bash
docker compose up -d
```

`KM_TAG` ที่เป็นเลขเวอร์ชันจะไม่ถูก Watchtower อัปเดตต่อ แก้ปัญหาเสร็จและออกเวอร์ชันใหม่แล้วค่อยเปลี่ยนกลับเป็น `KM_TAG=latest`
ถ้าเวอร์ชันใหม่แก้ฐานข้อมูลไปแล้ว ให้กู้ไฟล์ `backups/app-...-pre-update.db` ด้วย (ดู "Backup and restore")

**Other ways (not set up):** a GitHub runner installed on the server (deploys at once, but only safe for a
private repo), or GitHub-hosted jobs that join the tailnet with `tailscale/github-action` and run
`docker compose pull && up -d` over Tailscale SSH (needs SSH on the server and secrets in GitHub).

## How it works / กติกาหลัก
- **Scan:** first scan of the day = check-in (`present`/`qr`). Next scan = check-out, `billable_hours` = duration rounded to the nearest 0.5 h (1h14m → 1.0, 1h15m → 1.5). More scans → "สแกนออกไปแล้ว". Scans within `APP_DUPLICATE_SCAN_SECONDS` (default 60) of the last one are ignored as duplicates. The day is the Bangkok date (a scan at 23:30 UTC counts on the next Bangkok day).
- Unknown token → 404, revoked card → 410, inactive student → 403.
- If a student was marked ลา/ขาด and then scans, the record becomes `present` and the change is logged.
- **Manual check-in:** pick a student + date (past allowed, not future), times or ลา/ขาด. One record per student per day; fix existing ones with edit.
- **Edit:** staff/admin can change status, check-in/out, hours, note. A reason is required; every changed field writes an `attendance_edits` row (old → new, who, when). Changing times recalculates hours unless hours are entered explicitly.
- **ลืมสแกนออก:** records from earlier days with check-in but no check-out are left open (the system doesn't guess a time) and are flagged on the dashboard / `GET /api/attendance/forgotten-checkouts` until staff edit them.
- **Cards:** QR contains only a random token (`secrets.token_urlsafe`), no personal data. Reissuing (lost card) revokes the old card.
  Print from **Students → select → พิมพ์บัตร** (HTML, A4 2×5 cards of 85.6×54 mm; print at 100% with background graphics, or "Save as PDF").
  A server-side PDF (`/api/cards/pdf?student_ids=1,2`) and PNG preview also exist.

## Phase 2: courses, packages and quota / คอร์ส แพ็กเกจ โควตา
- **Course** = what you sell: name, subject (empty = pooled package for any subject), level, price, quota unit (`session` = ครั้ง or `hour` = ชั่วโมง), quota amount, valid days (empty = never expires), whether an absence deducts.
- **Enrollment (package)** = a course sold to a student: quota and price can be changed at the sale (promotions). `expires_at` = start of the day after the last valid day (Bangkok).
- **Quota ledger**: remaining = `SUM(delta)`. Rows: `purchase` (+quota), `attend` (−usage), `adjust` / `refund` (staff, reason required). Rows are never edited or deleted; corrections are new rows, so the history always explains the balance.
- Status is computed: `active`, `low` (≤ 2 left), `used_up` (≤ 0), `expired`.
- **Deduction**
  - present → 1 session (booked at check-in) or `billable_hours` (booked when hours are known: check-out / manual entry)
  - leave → 0 · absent → 1 session only if the course has "absent deducts"
  - editing status / hours / package of an attendance writes compensating ledger rows to the right amount
- **Which package?** packages valid on that day with quota left, soonest-expiring first; staff can change it in the edit dialog or choose it in manual check-in. No usable package → no deduction (pay-per-visit; staff can enter a `fee`).
- **Several classes a day:** one attendance row per student per day *per package*. After a student checks out, the next scan (outside the duplicate window) checks in again only if they have another usable package not used today; otherwise "สแกนออกไปแล้ว".
- **Make-up (ชดเชย):** manual check-in can point to a leave record (`makeup_for_id`); it uses that leave's package and deducts normally. A leave can be made up once.
- Scan result shows the package and remaining quota with warnings (low / used up / expired / no package). The dashboard lists packages that need attention.

## Phase 3: timetable / ตารางเรียน ตารางสอน
- **Classes** repeat weekly (`weekday` 0 = จันทร์ … 6 = อาทิตย์) from `start_date` to `end_date` (optional). **Sessions** are created from them for any date range when a page asks for it (`POST /api/schedule/generate`, also done automatically by the calendar and at scan time); this is idempotent (unique `class_id + session_date`).
- Editing a class affects sessions not created yet. A single session can be cancelled or get another teacher / room / time (เช่น ครูลา มีคนสอนแทน). One-off and make-up sessions have no class.
- **Conflicts** (same teacher or same room at overlapping times) are shown as warnings, not blocked. Cancelled sessions don't count.
- **Who belongs to a class:** set the class on the student's package (sell dialog or "กำหนดคลาสประจำ" on the student page; `PATCH /api/enrollments/{id}`).
- **Scan:** if the package's class has a (not cancelled) session that day, the attendance gets `session_id` + `teacher_id`; otherwise both stay empty. When a student has several usable packages, the one whose class is on today, nearest the current time, is used first.
- **คลาสวันนี้** (`/today`): each session with expected students vs scans: มาแล้ว / ลา / ยังไม่มา / **ไม่มา** (red, after the session has ended); walk-ins linked to the session are shown as "นอกคลาส". Refreshes every 30 s.
- **Teacher timetable** (`/timetable/:id`): weekly or monthly, prints A4 landscape (browser → Save as PDF).
- **Teacher login:** a `teacher` user must be linked to a teacher (`POST /api/users` with `role: "teacher", teacher_id`). Teachers only see their own timetable; every other API returns 403.
- Demo teachers (optional, not a migration): `python -m app.cli seed-demo` → หมวย, Ben, OTWO, โอม.

## Phase 4: accounts and money / บัญชีผู้ใช้ รายได้ ค่าสอน
- **Roles:** `admin` = owner: everything, incl. money reports and accounts. `staff`: attendance, students, courses, schedule; no money reports, no accounts. `teacher`: own timetable only. The last active admin cannot be disabled or demoted.
- **บัญชีผู้ใช้** (`/users`, admin): create, disable, reset password, link a teacher account to a teacher.
- **Revenue** (Phase 4 page, replaced in Phase 6 by the two report tables; the data stays in `GET /api/reports/revenue`), cash basis, Bangkok dates:
  - package payments (full or installments, not voided), on the Bangkok date of `paid_at`;
  - pay-per-visit fees = `attendance.fee` of visits without a package, on `attend_date`;
  - refunds = ledger rows `refund` that carry an `amount` (enter it in "ปรับยอด → คืนเงิน" on the student page; quota change may be 0), negative.
  - Grouped per day, per course and per teacher (teacher of the package's class; for fees the teacher of the visit). Unknown → "ไม่ระบุครู".
- **Teacher pay** (`/reports/teacher-pay`, admin), per month, counted up to today:
  - every session that is not cancelled and where at least one student was present, paid to the session's teacher (a substitute gets it). A session nobody attended (all absent / on leave / no record) is listed grey as "ไม่มีนักเรียน - ไม่คิดค่าสอน" and not paid. Staff mark "ขาด" / "ลา" per student on the คลาสวันนี้ page or in the session dialog;
  - every present visit with a teacher but no session ("สอนเดี่ยว": choose the teacher in manual check-in / edit), hours = billable hours;
  - `session` pay = lines × rate, `hour` pay = hours × rate; plus adjustments (bonus +, deduction −, reason required; void keeps who/when/why).
- **Export:** each report → Excel (`.xlsx`, Thai text, one sheet per teacher for pay) and a print layout (browser → Save as PDF).
- **Dashboard:** owner sees this month's revenue and teacher pay; everyone sees "ค่าเรียนรายครั้งที่ยังไม่ได้กรอก" (present, no package, no fee) and can enter the fee inline (logged as an edit).

## Phase 5: installments and profit / ผ่อนชำระ กำไร
- A package has an agreed **price**; money comes in as **payments** (sell dialog "จ่ายวันนี้", default = full price; later installments with "ชำระเงิน" on the student page). Status: จ่ายครบ / ผ่อนอยู่ / ยังไม่จ่าย, paid total, outstanding. Payments can't exceed the price. Only the owner can void a payment (reason kept).
- **Unit price** = price ÷ quota (per hour for hour courses, per session for session courses). Money available (payments − refunds) ÷ unit price = paid units.
- **Coverage (FIFO):** used classes are walked oldest first; each is "จ่ายแล้ว" until the paid units run out, a class can be "จ่ายบางส่วน", and the rest is "ยังไม่จ่าย". A later payment covers the oldest unpaid class first and the leftover carries (ทบ) to the next ones / future quota ("จ่ายล่วงหน้าเหลือ").
- The scan screen shows a red warning when the class just used is not covered by payment. The dashboard and the student list show who owes money and who has taken classes not paid for yet.
- **Revenue report** shows two things side by side: cash received (by payment date) and **earned revenue** (units used × unit price + pay-per-visit fees, by class date). **Profit** = earned − teacher pay for the same days, with profit per teaching hour, per course and per teacher. Monthly bonuses / deductions count when the whole month is in the range. Decimal maths, rounded to 2 dp for display only.

## Phase 6: easier to use / ใช้งานง่ายขึ้น
- **Look:** left sidebar (menu button on phones), Poppins + Prompt fonts bundled with the app (no internet needed), English for menus, headings and buttons; Thai stays for warnings and explanations.
- **Theme** (`/settings`, owner): primary colour (presets or any colour) and light / dark mode, saved on the server (`app_settings`, migration **0007**) so every device looks the same. `GET /api/settings/theme` is public so the login page uses it too.
- **Search** on every list, done on the server with `?q=` (all words must match, any order, ignores case): students, courses, teachers, rooms, classes, users, the dashboard's day records, and both report tables.
- **Check-in page:** camera scan, or type a student ID (`KM-0001`) or nickname/name and pick from the list → same rules as a QR scan (`POST /api/scan` with `student_code` or `student_id`). The USB-scanner box is gone.
- **Delete a check-in** (admin + staff, with a confirm dialog): the quota comes back as a new ledger row "ลบการเช็คชื่อวันที่ …"; reports and payment coverage follow automatically.
- **Reasons are optional** when editing a check-in, adjusting quota or voiding a payment. The edit-history panel is gone from the screen (edits are still logged in `attendance_edits`).
- **Reports** (owner), each one table with search, date range (This month / Last month / This year / Custom), Excel and Print:
  - **Revenue by course** (`/reports/courses`): students, check-ins, sessions, hours, revenue earned from check-ins, teacher pay, net, total row. Pay-per-visit is its own row; monthly bonus/deduction is its own row.
  - **Check-in revenue** (`/reports/checkins`): one row per present check-in: date, student, course or pay-per-visit, teacher, hours, quota used, amount, payment state (จ่ายแล้ว / บางส่วน / ยังไม่จ่าย by FIFO coverage).
  - Teacher pay page and the old cash/outstanding data endpoints are kept.
- **Demo data** (`seed-demo --full`): Oct 1 → yesterday, modelled on the paper notebook: teachers หมวย / Ben / OTWO / โอม, 3 rooms, 4 courses (incl. a 22-session package and an hourly one), 6 weekly classes, 20 students with nicknames, ~84 % present, leave/absent, make-ups, holidays, a substitute, walk-ins at 250 ฿/hr, installments, renewals and a bonus. It refuses to run if the database already has students. **Use a separate database:**

```powershell
cd backend
$env:APP_DATABASE_URL="sqlite:///./data/demo.db"
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m app.cli create-admin --username admin --name ครูหมวย
.venv\Scripts\python -m app.cli seed-demo --full
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```
Close that window (or `Remove-Item Env:APP_DATABASE_URL`) to go back to the real database.

- LINE notifications are not done yet: they need a LINE Official Account and channel token.

## Phase 7: check-in drives courses and pay / เช็คชื่อเป็นตัวตัดคอร์สและคิดค่าสอน

Run `alembic upgrade head` (migration 0008, keeps all old data).

- **Check-in first, course on the spot or later.** A scan / check-in by ID is always recorded. On the result card (and on the Dashboard)
  each check-in has a course picker + "Pay per visit (รายครั้ง)". No usable course → pay-per-visit is ticked; one → it is picked;
  several → left unassigned. Ticking pay-per-visit disables the course picker, deducts nothing, and sets a fee
  (Settings → rate per hour × hours, default 250 ฿/hr, editable per visit).
- **Dashboard:** unassigned check-ins are yellow with "ยังไม่ระบุคอร์ส" and an inline picker; assigned ones are green.
  "Unassigned only" filter, a count badge in the menu and header, a course board and a course filter.
- **Quota** is deducted only while a course is assigned; changing the course or switching to pay-per-visit moves it with
  compensating ledger rows (the ledger stays append-only).
- **Teacher pay** comes from check-ins: hourly teachers get billable hours × rate *per student*, per-session teachers get
  the rate per check-in. Teacher of a check-in = picked by staff, else the student's course teacher, else the course's usual teacher.
  Past monthly totals now follow this rule.
- **Schedule** is only a weekly board (teacher, room, day, time); per-date sessions are gone from the app (old rows kept).
- **Delete** teachers / courses / rooms / classes / a student's course: deleted if never used, otherwise archived
  (hidden from lists and pickers, history keeps the name).
- **Courses** default to hours and have a usual teacher; a student's course can be edited (price, last valid day, teacher, note).
- **Logo** upload / delete in Settings (PNG/JPG/SVG ≤ 2 MB, stored in `APP_DATA_DIR`); without one the school name is shown.
  SVG logos are not drawn on the PNG card.
- **Dates** are DD/MM/YYYY with the Buddhist year (21/12/2569) everywhere, Excel included; times are 24h.

## Phase 8: no overflow, per-visit payments, no course teacher / ไม่มีเรียนเกินคอร์ส จ่ายรายครั้ง ครูเลือกตอนเช็คชื่อ

Run `alembic upgrade head` (migration 0009, keeps all old data).

- **A course never goes below 0.** When a check-out uses more than what is left, the course is used up and the extra hours
  become a per-visit charge (rate per hour × extra hours; for a session course that is used up, the whole visit).
  Fixing the check-in / check-out time recomputes it: if the corrected time fits the course, the per-visit part disappears.
  Migration 0009 tops old negative balances back to 0 (without charging anything retroactively).
- **Per-visit charges** (pay-per-visit and overflow) are unpaid by default. Tick "Paid" on the check-in, or record partial
  payments in Payments, where each one is its own card ("รายครั้ง dd/mm/yyyy"). Unticking voids those payments.
  Old pay-per-visit check-ins count as paid. Course packages keep using installments.
- **Courses have no teacher.** Staff pick the teacher at each check-in; none = "School · ไม่มีค่าสอน" (no teacher pay,
  the profit is the school's).
- **Add payment** starts blank and must be more than 0. Clicking a student's name in Payments opens the student page.
- **Students** list is paginated (20 a page, search and status filter across all pages).
- **Check-in revenue:** a student search box, plus Today / Yesterday ranges.
- **Dashboard** (top to bottom): status cards → check-ins still to sort out (course not chosen, pay-per-visit price
  missing) → calendar with Manual check-in (uses the picked date) → that day's check-ins with used / amount / paid,
  editable and deletable → outstanding → "Courses left per student" (used up / expired / low first, search).
- **Payments can be edited or deleted** (staff and owner) from Payments and the student page. Only the saved values are
  kept; there is no edit history. Unticking "Paid" deletes that per-visit payment.
- **First name is optional** (the nickname is enough). Edit in the Students list opens the student page.

## Phase 9: end course, delete students and courses / จบคอร์ส ลบนักเรียน ลบคอร์ส

Run `alembic upgrade head` (migration 0010, keeps all old data).

- **End course** (student page, replaces "Change"): paid vs what was used (check-ins × price per session / hour).
  Paid more → the difference is recorded as a refund; used more → the rest stays owed in Payments. What is left is
  taken off and the course can no longer be picked at check-in. Carrying the money into a new course is done by hand
  (add the new course and record the payment).
- **Delete student**: type the nickname to confirm. Refused while anything is owed. The student disappears from lists,
  search and check-in; every check-in and payment stays, so revenue and teacher pay do not change.
- **Delete course**: type the course name to confirm. Refused while a student still takes it (end their course first).
  History is kept; it just can't be picked any more.
- **Dashboard**: all check-ins of the month under the calendar (search, a day filter, 20 a page, edit / delete in place);
  clicking a calendar day opens that day in a window. "Courses left per student" is paginated. A reload button.

## Phase 10: courses with no make-up classes / คอร์สไม่ชดเชย

Migration 0011 (runs by itself in Docker). Every existing course stays "make-up allowed" (the default).

- **Course form → "No make-up (ไม่ชดเชย)"**, a checkbox (unticked = make-up allowed). It can be changed later:
  Save first shows which earned-revenue figures change (per month and per student) and leaves with no time
  (Add time); Confirm switches every student still taking the course (not the ones ended with End course),
  re-books their leaves / absences, and logs who changed it and when.
- **In a no-make-up course a leave (ลา, also "cancel" by the student) or an absence (ขาด) costs quota as if the
  student came**: 1 session, or for an hour course the hours of the leave's time (Leave from → Leave to).
  **Every leave needs its time range** (all courses), so the hours are known if the course type changes.
  Such a leave can't be made up later.
- That use counts as earned revenue and is not refunded by End course. A leave never runs over into a per-visit
  charge. Teacher pay is unchanged: no pay when no student was present.
- If the school or the teacher cancels, record nothing: no quota is taken.
- Make-up courses work as before (leave free and can be made up; "absent costs 1 session" still optional).

## Phase 11: camera photos, camera switch, form drafts

- **Student photo by camera**: the student page and the Add student form have **Upload** (a file) and **Camera**
  buttons. Camera shows a live picture cropped to the card's photo shape; Take photo → Retake / Use photo.
  With more than one camera there is a camera list and a switch button (the choice is remembered).
- **Check-in page**: with more than one camera, pick the camera or press **Switch camera** while scanning
  (remembered on that device). Front cameras are mirrored, back cameras not; the Mirror box still works.
- **Half-filled forms are kept** in this browser (never sent to the server): add/edit student, add/edit course,
  add a course to a student, Manual check-in, record / edit a payment. Reopening the form shows
  "กู้ข้อมูลที่กรอกค้างไว้" with a **ล้างฟอร์ม** button. Cancel keeps the draft; Save clears it; drafts expire
  after 7 days and are all wiped at Log out. Photos are not kept in drafts.
- Cameras need https (or localhost) and the browser's permission to use the camera.

## Phase 12: several classes a day, several teachers, copy / move check-ins

- **The same course more than once a day** (09–11 and 16–18): after a check-out, the next scan is a new check-in
  ("รอบที่ 2 วันนี้") and takes from the course again. A scan while a check-in is open checks out; a double scan
  within `APP_DUPLICATE_SCAN_SECONDS` books nothing. Two check-ins of one student can't overlap in time.
- **Multiple teachers (หลายครู)** in a check-in (Edit / Manual check-in / Copy): a row per teacher with the time
  they taught (inside the check-in's in–out, no overlaps, breaks allowed). Quota and revenue still come from the
  whole check-in. Teacher pay per part: an hourly teacher gets the hours of their part, a per-session teacher one
  whole session; time nobody covers has no teacher pay. Earned revenue is split between the teachers by time.
  Stored in `attendance_teachers` (migration 0013); check-ins with one teacher are unchanged.
- **Dashboard, one student picked:** each day shows its check-ins ("16:00–17:00 course · teacher", green present,
  orange leave, red absent). Right-click → **Copy check-in**, then click the day to paste (a new check-in, takes
  from the course). **Drag** a check-in to another day = **move** it (for a wrong day; nothing taken again). Both
  open a small window to change the times or teachers first; a day still to come is refused. Phones: the Copy /
  Move buttons in the check-in lists.

## Phase 13: Clean up (delete finished courses)

- **Admin → Clean up** lists every course: how many students finished and paid in full, and who still holds it and
  why (still studying, money owed, not checked out). "Finished" = End course, used up, or expired.
- A course can be deleted only when every student's course of it is finished and fully paid (or it has no
  students). Several at once: tick them, **Download Excel** (a copy of everything that goes), **Delete selected**,
  type the course name (or "ลบ N คอร์ส") to confirm.
- Deleting removes the course, its student courses, their check-ins, quota rows, payments / refunds and its
  timetable slots. Students stay. Before that the database is backed up to `data/backups/cleanup-<time>.db`
  and an Excel copy is written next to it (`cleanup-<time>.xlsx`): restore from those if needed.
- The money reports keep their totals: before deleting, the reports are worked out with and without the
  course and the difference is kept per day / course / teacher (`purged_totals`, migration 0014). Teacher pay
  shows one summary line per teacher and course ("สรุปจากคอร์สที่ลบแล้ว"); single check-in lines are gone.
- Size: SQLite is fine for years here (about 10-20 MB a year at 50 check-ins a day); Clean up is for tidy lists.

## Phase 14: exact course money, version number

- Money from a course is always price x used / quota, rounded to satang only at the end: 7,000 ฿ / 24 hrs used
  in full is exactly 7,000 ฿ (it used to be 24 x 291.67 = 7,000.08 and showed 0.08 ฿ owed). Paid units,
  money owed, End course, Payments coverage, revenue reports and Clean up all use the same helpers
  (`app/services/money.py`: `value_of`, `units_for`, `allocate`). Per check-in amounts are cut from the
  package's running total, so the check-ins of one course add up to its price to the satang.
- End course shows "เรียนไป 24 ชม. จาก 24 ชม. (ใช้ครบ = ราคาคอร์ส)"; the price per hour is only a hint.
- The sidebar shows the running version under the user name. CI builds the image with
  `APP_VERSION` = the git tag (`v1.1.0`) or `<branch>-<sha>`; run from source it shows `dev`.
  `/api/health` returns it (`{"ok": true, "version": "v1.1.0"}`). Nothing to update by hand: push a tag.

## Deploy without Docker (Linux service)

The Docker way above ("Deploy to the server") is recommended. Without Docker:

```bash
cd frontend && npm ci && npm run build        # FastAPI serves frontend/dist on the same port
cd ../backend && .venv/bin/alembic upgrade head
APP_COOKIE_SECURE=true .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
sudo tailscale serve --bg 8000
```

Run uvicorn as a service (systemd). Install `libraqm0 fonts-tlwg-garuda-ttf fonts-noto-core` so the PNG/PDF cards
render Thai and Latin text correctly.

## Decisions & notes
- Auth: JWT (12 h) in an httpOnly cookie so `<img>` photo/QR URLs work; Bearer header also accepted (tests/CLI). Teachers get 403 in phase 1.
- Students get codes `KM-0001`, `KM-0002`, … (prefix via `APP_STUDENT_CODE_PREFIX`).
- Photos are resized to max 800 px JPEG under `data/photos`.
- On this Windows machine Pillow has no text-shaping library (raqm), so the **server-side** PNG/PDF can drop Thai tone marks above upper vowels (e.g. ชื่อ). The browser print page renders Thai correctly and is the recommended way to print.
