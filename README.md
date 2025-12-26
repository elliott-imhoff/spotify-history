# Spotify History

Script to parse and display full Spotify listening history.

## Installation 

1) Install [pyenv](https://github.com/pyenv/pyenv) and [poetry](https://python-poetry.org/docs/#installation)
2) Install package

        pyenv install $(cat .python-version)
        poetry install
        
## Usage

### Request your Spotify listening history

1. Go to https://www.spotify.com/us/account/privacy/
2. Scroll down to **Request Extended History** and follow the steps to request your data.
3. Within a day (usually) Spotify will email a link to download a ZIP archive containing JSON files of your listening history.
4. Download and extract the ZIP file and copy its JSON files into the `data/` directory at the project root.

### CLI

Once you have downloaded your Spotify history, run `poetry run spotify-history` to generate the following tables:

- **Top Songs table**: shows song title, artist, total plays, and total listening time (minutes).
- **Top Artists table**: shows artist name, total plays, and total listening time (minutes).
- **Top Albums table**: shows album name, artist, total plays, and total listening time (minutes).
- **Yearly summary table**: a compact table showing total plays and total listening time per year.

You can also optionally generate cumulative or rolling plots to the `plots/` directory to view listening history
over time.

#### CLI Args

Run ``poetry run spotify-history --help`` to view all available flags, arguments, and filters. Major options:

- `--summarize`: one of `songs`, `albums`, `artists`, or `all` (default). Controls which grouping(s) to summarize.
- `--top`: number of top items to show per table/plot (default `10`).
- `--data-dir`: path to the directory containing the Spotify JSON files (default `data`).
- `--sort-by`: (`plays` or `minutes`) determines the primary metric used to select and order top items and sets the plot y-axis units (default `plays`).
- `--artist` and `--year`: filter the source plays to include only the provided artist or year (both filters can be combined). Use `--year all` to summarize every year into separate tables/plots. 
- `--plot`: choose `rolling`, `cumulative`, or `all` to generate the corresponding plots.
- `--rolling-window`: window size in days for rolling-average plots (default `30`).
- `--export`: when present, save generated plots and CSV exports into an `exports/` directory instead of showing plots interactively.
- `--csv-num-items`: how many items to include in exported CSVs (default `1000`).

#### Examples

-- Show listening history for a specific artist and year and create rolling plot:

```
poetry run spotify-history --artist "Radiohead" --year 2023 --plot rolling
```

- Show top 20 artists sorted by total listening minutes and create cumulative plots:

```
poetry run spotify-history --summarize artists --top 20 --sort-by minutes --plot cumulative
```

#### Ignore Artists

If there are any artists that you don't want included in the accumulated results, add the artist name to 
the `IGNORED_ARTISTS` list at the top of `cli.py`.
