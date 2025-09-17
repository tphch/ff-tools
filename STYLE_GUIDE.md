# 📝 Fantasy Football Editorial Guidelines

## Teams (EFF, 2025)
- Gudetama  
- Run-CMC  
- Casey’s Cool Team  
- Ice Hobbit  
- Toasters  
- Mike Hunt  
- Biscuitz  
- Crown Meh Now  
- Alpha Ly-Em  
- Tylor’s Top Team

## What’s what
- **Stats** = real football stats (yards, TDs, receptions, etc.).
- **Fantasy points** = scoring totals from our league settings. Always call them “fantasy points,” not “EFF points.”

## Wording rules
- Projections: “Josh Allen is projected for **23.5 fantasy points** this week.”
- Historical production: “Christian McCaffrey rushed for **1,459 yards** last season.”
- Averages: “He averaged **22.7 fantasy points per game** in 2024.”
- Never mix fantasy points and raw stats in the same column without labels.

## Source of truth
- **ESPN API**: lineups, projections, matchups, standings, fantasy points.
- **SportsDataIO**: official player/team stats, splits, depth charts, news.
- Keep them separate in data. When you merge, label columns clearly (e.g., `fantasy_points`, `nfl_receiving_yards`, `sdio_targets`).

## File/column naming
- Fantasy outputs start with `eff_` (enforced in code).
- Real-world stats can use `nfl_` or `sdio_` prefixes.
- Column labels must say exactly what they are: `fantasy_points`, `proj_fantasy_points`, `nfl_rushing_yards`.

## Publish checklist
- [ ] Every number is clearly “fantasy points” or a stat (yards/TDs/etc.).
- [ ] Fantasy teams and NFL teams are not confused.
- [ ] File names have correct prefixes (`eff_` vs `nfl_/sdio_`).
- [ ] The article’s lede states context, e.g., “Week 3 Fantasy Preview.”
