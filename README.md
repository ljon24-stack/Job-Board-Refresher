# Capital Job Board

A black-and-white GitHub Pages site for entry-level and associate jobs. No API keys or build dependencies are required. The refresh uses Python 3 and curl.

## Publish on GitHub

1. Extract the ZIP. Put the contents of the extracted project at the root of a GitHub repository with a `main` branch. Include the hidden `.github` folder. GitHub Pages is available for public repositories on GitHub Free.
2. In the repository, open **Settings → Pages** and select **GitHub Actions** as the source.
3. Open **Actions → Refresh jobs and publish → Run workflow**. If GitHub asks you to enable workflows, enable them first. The finished deployment shows the URL. For a standard project site it is `https://YOUR-USERNAME.github.io/YOUR-REPOSITORY/`.

The workflow checks feeds daily at **11:23 UTC** (6:23 a.m. Eastern Standard Time or 7:23 a.m. Eastern Daylight Time). The schedule runs on the default branch. GitHub can delay scheduled runs and automatically disables schedules in inactive public repositories after 60 days. If that happens, re-enable the workflow from **Actions** and run it manually.

## Criteria and coverage

- **Work setup** — Hybrid jobs with a DC or Northern Virginia worksite, plus fully remote jobs tied to the area or advertised for U.S. or worldwide candidates. Check the original posting for location restrictions and office days.
- **Pay** — The lower end of the listed annual salary range must be at least $70,000. Postings with undisclosed pay and hourly-only rates are skipped. If a feed supplies several salary bands, the lowest starting point must clear the threshold.
- **Experience** — Junior, associate, and early-career titles, or descriptions with experience requirements starting at three years or less. The matcher excludes common senior, management, internship, realtor, and agent titles. Experience and role labels are inferred from public posting text where structured data is absent.
- **Job type** — Full-time or contract. Contract administration is a career category and does not imply contract employment.
- **Career areas** — Sales, real estate operations, China relations, Japan relations, foreign relations, contracts, business administration and development, research, procurement, and specialist roles.

The feed covers selected employer career sites and Remotive. Change `scripts/boards.json` to subscribe to more public employer boards. Use the board slug for Greenhouse and `ashby/BOARD-SLUG` for Ashby. Sources can have no eligible openings on a given day. Listings are removed when a successful source refresh no longer returns them. If a source fails, the workflow uses its last cached matches where available and labels them “Refresh pending.”

## Preview or refresh locally

```sh
python3 scripts/refresh.py
python3 -m http.server 8000 --directory site
```

Open [localhost:8000](http://localhost:8000). Opening the HTML directly from disk can prevent the browser from loading the JSON feed.

## Documentation

- [GitHub Pages publishing source](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
- [GitHub Actions schedule](https://docs.github.com/en/actions/writing-workflows/choosing-when-your-workflow-runs/events-that-trigger-workflows#schedule)
- [Greenhouse Job Board API](https://docs.greenhouse.io/job-board)
- [Ashby Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api)
- [Remotive public API and attribution terms](https://remotive.com/remote-jobs/api)
