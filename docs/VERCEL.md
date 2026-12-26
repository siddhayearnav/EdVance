# Running EDVANCE on Vercel

This is the setup for a demo on Vercel's free (Hobby) plan. Docker and manual setup (see [SETUP.md](SETUP.md)) are unchanged.

Nothing deploys until someone creates a Vercel project for this repository. After that, every push to `main` deploys; other branches do not (`git.deploymentEnabled` in `vercel.json`).

Two rules of the free plan to know first:

- It is [only for personal or non-commercial use](https://vercel.com/terms), and anyone with the link can register, so use it with sample data, not real applicants' documents.
- For a private repository, [the latest commit must be authored by the Vercel account's owner](https://vercel.com/docs/deployments/troubleshoot-project-collaboration), with that GitHub account connected in Vercel. Merging pull requests on GitHub with "Create a merge commit" does this.

## How it differs from the Docker setup

Vercel pauses the API between requests and keeps no files on its disk, so there is no always-on worker.

| Part | Docker | Vercel |
|---|---|---|
| Website | Next.js container | Next.js, built by Vercel |
| API | FastAPI container | The same image. It runs `backend/scripts/start_vercel.sh` when it finds `VERCEL=1`; `vercel.json` sends `/api/*` to it |
| Document checks | Celery worker + Redis | Inside the submit request. No Redis needed. |
| Uploads | Private volume | Private Vercel Blob store (`STORAGE_BACKEND=vercel_blob`) |
| Database | PostgreSQL container | Neon (any hosted PostgreSQL works) |
| Upload limit | 10 MB | 4 MB, because Vercel refuses requests over 4.5 MB |
| Email | Sent in the background | Sent before the response |
| Migrations and seed data | `migrate` container | `python -m app.release`, on every start; does nothing once the database is current |

`start_vercel.sh` sets `SERVERLESS=true` along with the production settings. In that mode the API refuses to start with a worker queue, local storage or a larger upload limit.

A check that is still reading documents after 200 seconds stops and goes to manual review, because the free plan ends requests at 300 seconds. Documents already read are kept, so running the check again continues from there.

## Setting it up

1. **Project:** import the GitHub repository in Vercel as one project, from the repository root, with the framework preset **Services**. The first deployment fails until the steps below are done.
2. **Database:** add Neon from the Vercel Marketplace, on its free plan, in Singapore (the API runs there too, see `regions` in `vercel.json`). Connect it to the project for **Production** only. This sets `DATABASE_URL`.
3. **File storage:** create a Blob store with **private** access in Singapore and connect it to the project for **Production** only. This sets `BLOB_STORE_ID`. The API then signs in with the short-lived token that Vercel adds to each request.
4. **Environment variables**, for Production:

   | Variable | Value |
   |---|---|
   | `PORT` | `8000` |
   | `ENVIRONMENT` | `production` |
   | `SECRET_KEY` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
   | `STORAGE_ENCRYPTION_KEY` | `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Keep a copy: without it, uploaded documents cannot be read. |
   | `SEED_ADMIN_PASSWORD` | password for `admin@edvance-demo.in` |
   | `SEED_MANAGER_PASSWORD` | password for `manager@edvance-demo.in` and `officer@edvance-demo.in` |

   Keep "Automatically expose System Environment Variables" on. Links in email use the project's production address from there, unless `APP_BASE_URL` is set.
5. **Redeploy**, then open `/api/health` on the project's address.

The staff addresses are written in this repository, so choose strong passwords. They are only read when the database is empty; change them in the app after that.

### Optional

- **Email:** off by default, so "Forgot password" sends nothing and an administrator resets passwords. To turn it on, set `EMAIL_BACKEND=smtp` and the `SMTP_*` and `EMAIL_FROM` settings from [SETUP.md](SETUP.md#email). A failed message is retried when someone next changes something in the app, not on a timer.
- **Demo applications:** `python scripts/seed_demo.py --base-url https://<project>.vercel.app`. Do not do this with email turned on, because the applicants' addresses are made up.

## Free plan limits

Checked in December 2026.

| Limit | What it means here |
|---|---|
| [4 hours of CPU a month](https://vercel.com/docs/functions/usage-and-pricing) | A check of six documents took about 10 seconds on one CPU in testing when they were clean files, and reading six phone photos took 20 to 40 seconds. Very roughly, that is 350 to 1,000 checks. Past the limit the site is paused, usually for up to 30 days. |
| [1 GB of files, 2,000 uploads a month](https://vercel.com/docs/vercel-blob/usage-and-pricing) | Around 300 applications of six documents a month |
| [Neon: 1 GB, 100 compute hours a month](https://neon.com/faqs/managed-postgres-databases-free-tier) | It sleeps after 5 idle minutes, so the first visit is slow. An open tab checks for notifications every 30 seconds and keeps it awake. |
| Beta features | [Services](https://vercel.com/docs/services) and [containers](https://vercel.com/docs/functions/runtimes/container) are both in beta |

## Not tested

This has been run in a container with stand-ins for Vercel's proxy and Blob storage, not on Vercel itself.
