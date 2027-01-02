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
   - City of Toronto (its public job sitemap), Region of Peel, City of Brampton
   - City of Hamilton, City of Burlington, City of Mississauga, City of Markham, City of Richmond Hill, Halton Region
   - Royal Botanical Gardens, Toronto Zoo, University of Toronto (lab, research, field and grounds roles only), Hydro One (forestry and vegetation searches)
   - TRCA and Evergreen (Dayforce job feeds, if the employer has them switched on)
   - LEAF, Bruce Trail Conservancy, Canadian Institute of Forestry,
     Mississaugas of the Credit First Nation job board, CharityVillage
   - Consulting and tree care: Dillon Consulting, Onterris (Matrix Solutions), Davey Tree (Ontario only)
   - Optional: Adzuna's free job-search API, which pulls in roles from many other boards
3. Each role gets a 0-100 score from keywords in `config.yaml` (title words, skills, seniority, blockers like "own vehicle", and whether it's in a transit-reachable town).
4. Roles scoring 50+ that you haven't been emailed about go out in one email via **Resend**.
5. The page in `public/` is rebuilt and committed. **Render** notices the commit and republishes the site.

`data/jobs.json` remembers which roles were already seen and emailed, so you only hear about new ones.

## Picks tab

The first tab shows roles checked by hand in the daily web sweep, read from `picks.yaml`.
Each pick has a closing date; past ones disappear on the next run. The site is public, so
picks hold only facts from the posting, never personal notes.

## MSc positions tab

The site has a second tab for funded forestry MSc (and MSc/PhD) openings anywhere in Canada and
the US. Jobs keep the commuting limit; MSc positions don't. It reads U of T Forestry, Guelph
Environmental Sciences and Geography, the CSEE job board, the UConn EEB opportunities list, the
CEF (Quebec Centre for Forest Research) study offers, a community list of US graduate
assistantships, the Texas A&M natural resources board, and assistantship pages at UVM, UMaine,
Purdue and Auburn. Positions must be about forests or trees, and are ranked by topic; schools you
could commute to get a small bonus and a "Commutable" tag. Openings outside Canada and the US are hidden.
New strong ones are included in the alert email, marked "MSc POSITION".

## Qualifications

Licences and certificates you can get (G licence, chainsaw, First Aid, ISA, pesticide, ELC,
drone pilot, Butternut assessor...) never lower a score. They show as grey "Get:" tags so you
know what to line up. Only years of experience and needing your own car lower a score a little.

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
