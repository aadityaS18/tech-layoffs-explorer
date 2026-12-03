# Tech Layoffs Explorer (CS7DS4 Assignment 3)

An interactive visualisation of 4,648 tech layoff events (March 2020 – October 2026), linked to the Technology theme.

**Open the visualisation:** open `docs/index.html` in any web browser (no install or internet needed), or visit the GitHub Pages link.

## How to use it
- **A · Layoffs per quarter:** drag across the bars to choose a period. Click outside the selection to reset.
- **B · Heatmap:** click a cell to focus on that industry. Double-click to clear.
- **C and D** update to show only the chosen period and industry. Hover over any mark for details.

## Rebuild from source
```
pip install altair vl-convert-python pandas
python build.py
```
This reads `data/layoffs.csv` and writes `docs/index.html`.

## Data
Tech Layoffs dataset, Kaggle (swaptr/layoffs-2022), compiled from Layoffs.fyi: https://www.kaggle.com/datasets/swaptr/layoffs-2022
