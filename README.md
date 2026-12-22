# Engineering Job Board

A personal job board for aerospace and mechanical engineering internships, entry-level jobs and research positions. A GitHub Action runs every morning, collects new postings, and publishes them to a GitHub Pages website.

## What's on the site

- **Job postings**: every relevant posting found that day, newest first, with filters for internships, full-time and research roles, postings new this week, jobs near Virginia/DC/Maryland or remote, and aerospace & defense employers. Click **Mark applied** after you apply.
- **Company career pages**: links to 140+ aerospace, defense, aviation, national lab and mechanical/energy employers.
- **Job boards & fellowships**: saved LinkedIn, Indeed, USAJobs and Handshake searches, plus space fellowships.
- **My applications**: everything you marked as applied, with a status and notes, downloadable as a spreadsheet. This is saved in your browser, so use the same browser each time.

## Cover letters

Each posting has a **Cover letter** button. The first time, it asks you to load your cover letter file. Your letters are saved in your own browser only. They are never uploaded and are not in this repository. The button picks the Aerospace, Mechanical or Research version, fills in the company, the position and a line about what the company works on, and lets you edit before downloading a Word file. The company descriptions live in `docs/company_focus.json`.

## Where the postings come from

- Company job boards hosted on Greenhouse, Ashby and Lever (SpaceX, Anduril, Joby, Relativity and many startups)
- Workday career sites (Boeing, Northrop Grumman, RTX, Blue Origin, Leidos)
- The SimplifyJobs internship and new-grad lists on GitHub

Companies like Lockheed Martin and NASA don't offer a feed, so they appear as links only.

## Changing things

- **Add a company**: edit `data/companies.json`. Give it a `name`, `group` and `careers` link. If you know its Greenhouse/Ashby/Lever board name, add it under `try`.
- **Change which jobs count**: edit the word lists near the top of `scripts/fetch_jobs.py`.
- **Run it now**: on GitHub, open **Actions → Update job postings → Run workflow**.

## Setup (one time)

1. Settings → Pages → Source: **Deploy from a branch**, branch `main`, folder `/docs`.
2. Settings → Actions → General → Workflow permissions: **Read and write**.
