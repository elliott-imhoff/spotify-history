# spotify_history

``spotify_history``: Script to parse and display full Spotify listening history.

## Installation 

1) Install [pyenv](https://github.com/SenteraLLC/install-instructions/blob/master/pyenv.md) and [poetry](https://python-poetry.org/docs/#installation)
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

You can also optionally generate cumulative plots to the `plots/` directory. Plots are cumulative series over time for the top K items.

#### CLI Args

Run ``spotify-history --help`` to view all available flags, arguments, and filters. Major options:

- `--top-songs`, `--top-artists`, `--top-albums`: control how many items are shown in the corresponding table (and plots). All four tables are still produced; these flags only change the number of rows shown for each type. All tables and plots will default to top 10 items.
- `--plot`: when present, saves PNG cumulative plots into the `plots/` subdirectory. These plots show the cumulative listening history over time for each top K item in each category (songs, artists, albums). 
- `--sort-by`: (`plays` or `minutes`): determines the primary metric used to select and order top items and controls whether plots show cumulative plays or cumulative minutes. Default is number of plays.
- `--artist` and `--year`: filter the source plays to include only the provided artist or year (both filters can be combined).

### Examples

- Show listening history for a specific artist and for a specific year:

```
spotify-history --artist "Radiohead" --year 2023
```

- Show top 20 artists sorted by total listening minutes and create cumulative plots

```
spotify-history --top-artists 20 --sort-by minutes --plot
```

### Ignore Artists

If there are any artists that you don't want included in the accumulated results, add the artist name to the IGNORE_ARTISTS
list at the top of `cli.py`.
