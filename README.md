

# Em Fantasy Football Tools

Scripts and helpers for running the **Em Fantasy Football League (EFF)**.  
Pulls fantasy data from ESPN, merges NFL stats/news from SportsDataIO, and exports CSVs/Markdown previews to help write weekly articles.

---

## 📦 Project Layout
```
Fantasy Football Stuff/
├─ .venv/               # Python virtual environment
├─ export/              # All generated CSV/Markdown outputs
├─ src/                 # Source code modules
│  ├─ clients/          # API clients (ESPN, SportsDataIO)
│  ├─ exports/          # CSV/Markdown exporters
│  ├─ integrations/     # ESPN+SDIO merge logic
│  └─ ...
├─ .env                 # Secrets (league ID, ESPN cookies, API keys)
├─ main.py              # CLI entry point
├─ README.md            # This file
└─ STYLE_GUIDE.md       # Editorial guidelines
```

---

## ⚙️ Setup
1. Clone this repo.  
2. Create a virtual environment:  
   ```bash
   python -m venv .venv
   source .venv/bin/activate   # macOS/Linux
   .venv\\Scripts\\activate    # Windows
   ```
3. Install requirements:  
   ```bash
   pip install -r requirements.txt
   ```
4. Fill out your `.env` with:
   ```
   LEAGUE_ID=xxxxxxx
   SEASON_YEAR=2025
   ESPN_S2=...
   SWID=...
   SPORTSDATAIO_API_KEY=...
   ```

---

## 🚀 Usage
Run commands from project root with venv active:

```bash
python main.py season
python main.py weekly_matchups --weeks 1-3
python main.py dump_condensed --week 3
python main.py week_preview_dump --week 3
```

Outputs will land in `export/<year>/` with filenames prefixed `eff_`.

### 🖥️ GUI Mode

Prefer buttons over flags? Fire up the Tkinter front-end:

```bash
python -m src.gui.app
```

The window lets you pick common exports (season standings, weekly matchups, preview dumps, starter news, etc.), tweak weeks or output directories, and see the generated file paths in a scrolling log.

---

## 📰 Article Support
- **Condensed previews**: Markdown with matchups, projections, full starter rosters.  
- **Merged stats**: Pulls SportsDataIO season stats for all starters.  
- **Editorial guidelines**: See [`STYLE_GUIDE.md`](./STYLE_GUIDE.md) to avoid mixing up NFL stats with fantasy points.

---

## 🛠️ Notes
- ESPN API requires valid cookies (`ESPN_S2` and `SWID`) in `.env`.  
- SportsDataIO requires a valid `SPORTSDATAIO_API_KEY`.  
- Data freshness depends on when APIs update — see SportsDataIO docs for update frequencies.
