<div align="center">

# 📡 QA Job Radar

**Every QA, testing and test-automation job from 14 sources (plus every board Google Jobs covers), gathered into one ranked daily report.**

Stop checking ten job boards every morning. Run one command and get a single page with the jobs that match *your* skills and *your* location at the top.

![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![No login needed](https://img.shields.io/badge/logins-none%20needed-success)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)
![Sources](https://img.shields.io/badge/sources-14-blueviolet)
![Cost](https://img.shields.io/badge/cost-free-brightgreen)

<img src="docs/report-screenshot.png" alt="QA Job Radar daily report" width="900">

</div>

---

## ✨ What it does

<table>
<tr>
<td width="33%" valign="top">

### 🔎 Collects
Pulls jobs from remote job boards, company hiring pages, Hacker News, LinkedIn, Google Jobs, Reddit and public X posts in one run.

</td>
<td width="33%" valign="top">

### 🎯 Filters
Keeps only QA roles (QA, tester, SDET, test automation, Playwright, data quality…) and drops lookalikes such as food QC or clinical testing.

</td>
<td width="33%" valign="top">

### 📍 Checks location
Marks each job **yes / check / no** for where you live, so "Remote (US only)" doesn't waste your time.

</td>
</tr>
<tr>
<td valign="top">

### 🏆 Ranks
Scores every job against your own skills (Playwright, API, fintech…) and puts the best match first.

</td>
<td valign="top">

### 🆕 Remembers
Marks jobs you haven't seen before as **NEW**, so a daily run takes about 5 minutes to review.

</td>
<td valign="top">

### 📊 Reports
Writes an HTML page you can search and filter, plus an Excel file with clickable apply links.

</td>
</tr>
</table>

---

## 🚀 Quick start

**1. Get the code**

```bash
git clone https://github.com/Gundro1/qa-job-radar.git
cd qa-job-radar
pip install -r requirements.txt
```

**2. Run it**

| Windows | macOS / Linux |
|---|---|
| Double-click **`RUN_RADAR.bat`** | `sh run.sh` |

The report opens in your browser when the run finishes (about 10 minutes). It is saved in `reports/` as `QA_Jobs_<date>.html` and `.xlsx`.

That's it. Everything below is optional.

---

## 🌐 Sources

| Source | Covers | Setup |
|---|---|---|
| **Remotive · RemoteOK · Himalayas · Jobicy · Arbeitnow · We Work Remotely** | Remote jobs worldwide | none |
| **Greenhouse · Lever · Ashby** | Hiring pages of the companies you list (most startups and fintechs use one of these) | none |
| **Hacker News "Who is hiring"** | Monthly tech hiring thread | none |
| **LinkedIn** | Public job search, a few slow requests a day (no account used) | none |
| **Google Jobs** | Most ads from Indeed, LinkedIn, Glassdoor, Jobberman, beBee, Jooble, ZipRecruiter, Workable… | free API key ⬇️ |
| **X (Twitter)** | Public "we're hiring" posts, found through Google | same key ⬇️ |
| **Reddit** | r/QualityAssurance, r/softwaretesting, r/forhire and more | free API key ⬇️ |

### 🔑 Google Jobs and X: free SerpAPI key (5 minutes)

1. Sign up at **[serpapi.com](https://serpapi.com)** and choose the free plan (no card needed).
2. Copy your key from **[serpapi.com/manage-api-key](https://serpapi.com/manage-api-key)**.
3. Save it on your computer:

   ```bash
   # Windows (then open a NEW terminal)
   setx SERPAPI_KEY "your-key"

   # macOS / Linux (add to ~/.zshrc or ~/.bashrc)
   export SERPAPI_KEY="your-key"
   ```

Each run uses **3 searches**. A daily run uses about 90 a month, which fits the free plan.

### 🔑 Reddit: free API key (2 minutes)

Reddit blocks anonymous scripts, so the radar uses Reddit's official API.

1. Log in and open **[reddit.com/prefs/apps](https://www.reddit.com/prefs/apps)**, then click **create another app**.
2. Choose **script**, name it `qa-job-radar`, and set the redirect URI to `http://localhost:8080`.
3. Save the id shown under the app name and the secret:

   ```bash
   setx REDDIT_CLIENT_ID "your-id"          # Windows
   setx REDDIT_CLIENT_SECRET "your-secret"
   ```

> 🔒 Keys are read from your computer's environment, never from the code. Don't paste them into files you share or commit.

---

## ⚙️ Make it yours: `config.json`

| Setting | What it controls |
|---|---|
| `title_keywords` / `title_exclude` | What counts as a QA job |
| `good_locations` | Places open to you (defaults: worldwide, Africa, EMEA, Nigeria). Change these to your own country. |
| `cv_skills` | Your skills and their weight in the score (e.g. `"playwright": 3`) |
| `greenhouse` · `lever` · `ashby` | Companies to watch: the last part of their job-page URL (`boards.greenhouse.io/`**`stripe`**) |
| `linkedin_searches` | Keyword + location searches on LinkedIn |
| `reddit_subs` | Subreddits to read |
| `max_age_days` | Ignore jobs older than this |

Companies whose board name isn't found are listed in the run output, so you can fix or remove them.

### 📍 How location fit works

| Mark | Meaning |
|---|---|
| 🟢 **yes** | Worldwide, Anywhere, or a place in your `good_locations` |
| 🟠 **check** | Says only "Remote" or nothing: open the ad to see who can apply |
| 🔴 **no** | Tied to another country ("United States", "India", "US only", "Remote (US)") |

Nothing is deleted. The HTML page hides 🔴 by default; untick the box to see everything.

---

## ⏰ Run it every morning

**Windows (Task Scheduler)**

```powershell
$a = New-ScheduledTaskAction -Execute "$PWD\RUN_RADAR.bat" -WorkingDirectory "$PWD"
$t = New-ScheduledTaskTrigger -Daily -At 8am
Register-ScheduledTask -TaskName "QA Job Radar" -Action $a -Trigger $t -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable)
```

**macOS / Linux (cron)**

```bash
crontab -e
# add:
0 8 * * * cd /path/to/qa-job-radar && sh run.sh
```

Once a day is the sweet spot: fresh jobs, within free API limits, and polite to LinkedIn.

---

## 🧠 How it works

```mermaid
flowchart LR
    A[Job boards<br/>APIs & RSS] --> D
    B[Company boards<br/>Greenhouse · Lever · Ashby] --> D
    C[LinkedIn · Google Jobs<br/>Reddit · HN · X] --> D
    D[Collect] --> E[Keep QA roles]
    E --> F[Remove duplicates<br/>& old jobs]
    F --> G[Location fit<br/>yes · check · no]
    G --> H[Score vs your skills]
    H --> I[📊 HTML + Excel report<br/>NEW jobs marked]
```

---

## 🛠 Command line

```bash
python radar.py                            # all sources
python radar.py --only linkedin,serpapi    # some sources
python radar.py --out D:/jobs              # report folder (or set RADAR_OUT)
```

Source names: `remotive`, `remoteok`, `himalayas`, `jobicy`, `arbeitnow`, `weworkremotely`, `greenhouse`, `lever`, `ashby`, `hackernews`, `reddit`, `linkedin`, `serpapi`.

---

## 🤝 Responsible use

- **No logins.** The radar never signs in to any site with your account.
- **Official routes first.** Public APIs and feeds; Reddit through its official API.
- **Polite.** Requests are spaced out, and if a site says "too many requests" the radar stops using it for the day.
- **Personal use.** It's built to help one person find jobs, not to republish other sites' listings.

It does **not** auto-apply to jobs. Tailored applications win, and mass auto-applying gets flagged as spam.

---

## 🗺 Roadmap

- [ ] Smarter location check (read "worldwide", "contractor", "any time zone" in the ad text)
- [ ] Email / Telegram alert for top matches
- [ ] Track applications (applied · interview · offer) inside the report
- [ ] More company boards (Workday, SmartRecruiters)

Ideas and pull requests are welcome.

---

## 📄 License

[MIT](LICENSE) © 2026 Azeez Ogundero

<div align="center">

If this saves you time on your job hunt, please ⭐ the repo.

</div>
