# Forestry job alerts

A small app that checks forestry and ecology job boards twice a day, scores each role against
Silas's skills, emails new strong matches, and publishes everything as a web page on Render.

## How it works

1. **GitHub Actions** (free) runs `run.py` at 7 AM and 5 PM Toronto time.
2. `run.py` reads these public boards:
   - Conservation Ontario careers (covers TRCA, Credit Valley, Conservation Halton, Hamilton Conservation and the other authorities)
   - Job Bank (Government of Canada), searched around Toronto, Hamilton and Mississauga
   - GoodWork.ca
   - ECOWorks (eleven GTA/Hamilton towns plus Indigenous-opportunity listings)
   - City of Toronto (its public job sitemap), Region of Peel, City of Brampton, City of Richmond Hill
   - TRCA and Evergreen (Dayforce job feeds, if the employer has them switched on)
   - Conservation Halton, LEAF, Green Venture, Bruce Trail Conservancy, Canadian Institute of Forestry,
     Mississaugas of the Credit First Nation job board, CharityVillage
   - Consulting and tree care: Dillon Consulting, Onterris (Matrix Solutions), Davey Tree (Ontario only)
   - Optional: Adzuna's free job-search API, which pulls in roles from many other boards
3. Each role gets a 0-100 score from keywords in `config.yaml` (title words, skills, seniority, blockers like "own vehicle", and whether it's in a transit-reachable town).
4. Roles scoring 50+ that you haven't been emailed about go out in one email via **Resend**.
5. The page in `public/` is rebuilt and committed. **Render** notices the commit and republishes the site.

`data/jobs.json` remembers which roles were already seen and emailed, so you only hear about new ones.

## Changing what counts as a match

Edit `config.yaml` on GitHub (pencil icon). For example raise `alert_threshold` if you get too many
emails, add a town to `near_places`, or add a keyword with a weight. Seasonal reminders live in `watchlist.yaml`.

## Running it yourself (optional)

    pip install -r requirements.txt
    python run.py --no-email
    python -m pytest tests

The footer of the site lists every source and whether it worked on the last run. A source that
fails never stops the others.

Sites the app can't read: TRCA's own Dayforce board and City of Toronto's board load their
listings with JavaScript or block automated readers, Indeed/Glassdoor forbid it. TRCA roles still
arrive via Conservation Ontario; the city's seasonal rounds are on the watch list.
