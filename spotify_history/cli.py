"""Script to parse and display full Spotify listening history."""

from __future__ import annotations

import csv
import json
import shutil
from collections import defaultdict, deque
from datetime import date, datetime, timedelta
from enum import Enum
from itertools import accumulate
from pathlib import Path

import click
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from matplotlib import cm
from matplotlib.figure import Figure
from pydantic import BaseModel, Field, validator
from rich.console import Console
from rich.table import Table

# Edit this list to hard-code artist names you want excluded from all reports.
# Matching is case-insensitive and uses exact string equality after stripping.
IGNORED_ARTISTS = [
    "Cricket Sounds (Loopable)",
    "Organic Nature Sounds",
    "Zen Sounds",
    "Everywhere Brown Noise",
    "White Noise Radiance",
]


class KeyType(str, Enum):
    """Key type enum for grouping plays."""

    SONGS = "songs"
    ALBUMS = "albums"
    ARTISTS = "artists"

    def label(self) -> str:
        """Return a human-friendly label for the key type."""
        return self.value.capitalize()


class SortBy(str, Enum):
    """Sort by enum for primary sorting metric."""

    PLAYS = "plays"
    MINUTES = "minutes"

    def label(self) -> str:
        """Return a human-friendly label for the sort option."""
        return self.value.capitalize()


class Play(BaseModel):
    """Model representing a single play event."""

    minutes: float = Field(alias="ms_played")
    track: str = Field(alias="master_metadata_track_name")
    artist: str = Field(alias="master_metadata_album_artist_name")
    album: str = Field(alias="master_metadata_album_album_name")
    skipped: bool = Field(alias="skipped")
    played_at: datetime = Field(alias="ts")

    class Config:
        """Pydantic model configuration."""

        allow_population_by_field_name = True
        extra = "ignore"

    @validator("minutes", pre=True, always=True)
    def _parse_minutes(cls, v: int) -> float:  # noqa: N805
        """Convert milliseconds to minutes when parsing input data."""
        return v / 60000

    @validator("played_at", pre=True, always=True)
    def _parse_played_at(cls, v: str) -> datetime:  # noqa: N805
        """Parse the timestamp string into a `datetime` object."""
        return datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ")

    def get_key(self, key_type: KeyType) -> tuple[str, ...]:
        """
        Return the grouping key for this play according to `key_type`.

        The first item in the tuple is the primary label for the provided
        key type. We add artist as a secondary key for songs and albums for
        disambiguation.
        """
        if key_type == KeyType.SONGS:
            return (self.track, self.artist)
        elif key_type == KeyType.ALBUMS:
            return (self.album, self.artist)
        else:
            return (self.artist,)


class Aggregator:
    """Aggregate plays by a given key type, compute top items, and produce cumulative plots."""

    def __init__(
        self,
        key_type: KeyType,
        top: int,
        sort_by: SortBy,
        artist: str | None,
        year: int | None,
    ) -> None:
        """
        Initialize an Aggregator.

        - `key_type`: grouping key (songs/albums/artists)
        - `top`: number of top items to keep when reporting
        - `sort_by`: primary metric for sorting (plays/minutes)
        """
        self.key_type = key_type
        self.top = top
        self.sort_by = sort_by
        self.artist = artist
        self.year = year

        self.play_counter: dict[tuple[str, ...], int] = defaultdict(int)
        self.time_counter: dict[tuple[str, ...], float] = defaultdict(float)
        self.grouped_plays: dict[tuple[str, ...], list[Play]] = defaultdict(list)

    @staticmethod
    def parse_plays(
        data_dir: str, artist: str | None = None, year: int | None = None
    ) -> list[Play]:
        """
        Read JSON files from `data_dir` and return a list of `Play` objects.

        Optionally filter by `artist` and `year`. Skipped plays and artists
        listed in `IGNORED_ARTISTS` are excluded.
        """
        p = Path(data_dir)
        if not p.exists():
            raise ValueError(f"Directory {data_dir} does not exist")

        plays = []
        for path in sorted(p.glob("*.json")):
            with open(path, "r") as f:
                for e in json.load(f):
                    try:
                        play = Play.parse_obj(e)
                        if play.artist in IGNORED_ARTISTS or play.skipped:
                            continue
                        if artist and (not play.artist or play.artist != artist):
                            continue
                        if year and play.played_at.year != year:
                            continue
                        plays.append(play)
                    except Exception:
                        continue
        return plays

    @classmethod
    def from_plays(
        cls,
        plays: list[Play],
        key_type: KeyType,
        top: int,
        sort_by: SortBy,
        artist: str | None,
        year: int | None,
    ) -> Aggregator:
        """Create an Aggregator and add all `plays` to it."""
        aggregator = cls(key_type, top, sort_by, artist, year)
        for play in plays:
            aggregator.add_play(play)
        return aggregator

    def add_play(self, p: Play) -> None:
        """Add a single `Play` object into the aggregator counters and groups."""
        key = p.get_key(self.key_type)
        self.play_counter[key] += 1
        self.time_counter[key] += p.minutes
        self.grouped_plays[key].append(p)

    def get_top_plays(self, number: int | None = None) -> list[tuple[str, ...]]:
        """Return the top keys according to the aggregator's `sort_by` metric."""
        if self.sort_by == SortBy.PLAYS:
            items = sorted(
                self.play_counter.items(),
                key=lambda kv: (kv[1], self.time_counter[kv[0]]),
                reverse=True,
            )
        else:
            items = sorted(
                self.time_counter.items(),  # type: ignore
                key=lambda kv: (kv[1], self.play_counter[kv[0]]),
                reverse=True,
            )

        number = number or self.top
        return [key for key, _ in items[:number]]

    def print_table(self, console: Console) -> None:
        """Render a Rich table of the top items and print it to `console`."""
        year_str = f"{self.year} - " if self.year else ""
        t = Table(
            title=f"{year_str}Top {self.top} {self.key_type.label()} by {self.sort_by.label()}"
        )
        t.add_column("Rank", style="bold")
        if self.key_type == KeyType.SONGS:
            t.add_column("Song", max_width=45, no_wrap=True)
        elif self.key_type == KeyType.ALBUMS:
            t.add_column("Album", max_width=45, no_wrap=True)

        t.add_column("Artist", max_width=45, no_wrap=True)
        t.add_column("Plays", justify="right")
        t.add_column("Total Time (min)", justify="right")

        top_plays = self.get_top_plays()

        for i, key in enumerate(top_plays, start=1):
            count = self.play_counter[key]
            mins = self.time_counter[key]
            t.add_row(str(i), *key, str(count), str(int(mins)))

        console.print(t)

    def create_plot(self, plot_type: str, window_size: int = 30) -> tuple[Figure, Path]:
        """Create either type of plot, as identified by plot_type."""
        year_str = str(self.year) if self.year else "all_time"
        p = Path("plots") / plot_type / f"{year_str}_{self.key_type.value}.png"

        if plot_type == "rolling":
            return self.create_rolling_plot(window_size), p
        else:
            return self.create_cumulative_plot(), p

    def create_cumulative_plot(self) -> Figure:
        """
        Create and save cumulative plots for the top items.

        Optional `filtered_artist` and `filtered_year` are used to name
        the output file but do not affect the internal data (already filtered
        when plays were parsed).
        """
        top_plays = self.get_top_plays()
        series_dates = []
        series_vals = []
        labels = []
        for key in top_plays:
            plays = self.grouped_plays[key]
            plays.sort(key=lambda p: p.played_at)
            played_at = [p.played_at for p in plays]
            if self.sort_by == SortBy.MINUTES:
                values = [p.minutes for p in plays]
            else:
                values = [1 for _ in plays]
            cumulative_list = list(accumulate(values))
            series_dates.append(played_at)
            series_vals.append(cumulative_list)
            labels.append(key[0])

        ylabel = f"Cumulative {self.sort_by.label()}"
        title = f"Cumulative {self.sort_by.label()} - Top {len(labels)} {self.key_type.label()}"
        return self._plot_time_series(series_dates, series_vals, labels, title, ylabel)

    def create_rolling_plot(
        self,
        window_size: int = 30,
    ) -> Figure:
        """
        Create and save rolling-average plots (daily resolution) for the top items.

        Rolling average is computed over daily totals:
        - sort_by=plays   -> average plays/day over the last `window_days`
        - sort_by=minutes -> average minutes/day over the last `window_days`
        """
        top_plays = self.get_top_plays()
        series_dates: list[list[datetime]] = []
        series_vals: list[list[float]] = []
        labels: list[str] = []

        for key in top_plays:
            plays = self.grouped_plays[key]
            if not plays:
                continue

            daily_dates, daily_values = self._daily_series(plays)
            roll_dates, roll_vals = self._rolling_average(
                daily_dates, daily_values, window_size
            )

            series_dates.append(roll_dates)
            series_vals.append(roll_vals)
            labels.append(key[0])

        if self.sort_by == SortBy.MINUTES:
            ylabel = f"{window_size}-day Rolling Avg (min/day)"
        else:
            ylabel = f"{window_size}-day Rolling Avg (plays/day)"

        title = (
            f"{window_size}-day Rolling Avg {self.sort_by.label()} - "
            f"Top {len(labels)} {self.key_type.label()}"
        )

        return self._plot_time_series(series_dates, series_vals, labels, title, ylabel)

    def _daily_series(self, plays: list[Play]) -> tuple[list[datetime], list[float]]:
        """
        Convert a list of plays into a contiguous daily time series (daily totals).

        Returns:
          - dates: list[datetime] (one per day)
          - values: list[float] (daily total plays or minutes)
        """
        plays.sort(key=lambda p: p.played_at)
        by_day: dict[date, float] = defaultdict(float)

        for p in plays:
            d = p.played_at.date()
            if self.sort_by == SortBy.MINUTES:
                by_day[d] += p.minutes
            else:
                by_day[d] += 1.0

        min_day = min(by_day.keys())
        max_day = max(by_day.keys())
        n_days = (max_day - min_day).days

        dates: list[datetime] = []
        values: list[float] = []
        for i in range(n_days + 1):
            day = min_day + timedelta(days=i)
            dates.append(datetime.combine(day, datetime.min.time()))
            values.append(by_day.get(day, 0.0))

        return dates, values

    @staticmethod
    def _rolling_average(
        dates: list[datetime], values: list[float], window_days: int
    ) -> tuple[list[datetime], list[float]]:
        """
        Compute simple trailing rolling average over `window_days` on a daily series.

        For the first (window_days-1) points, uses the average over the available prefix.
        """
        if window_days <= 1:
            return dates, values

        q: deque[float] = deque()
        running_sum = 0.0
        out: list[float] = []

        for i, v in enumerate(values):
            q.append(v)
            running_sum += v

            if len(q) > window_days:
                running_sum -= q.popleft()

            out.append(running_sum / window_days)

        return dates, out

    @staticmethod
    def _plot_time_series(
        dates_list: list[list[datetime]],
        values_list: list[list[float]],
        labels: list[str],
        title: str,
        ylabel: str,
    ) -> Figure:
        """
        Plot multiple time series and save to `out_dir/fname`.

        Parameters:
        - `dates_list`: list of lists of datetime objects
        - `values_list`: list of lists of numeric time series values
        - `ylabel`: label for the y axis
        - `fname`: filename for the saved PNG
        """
        fig, ax = plt.subplots(figsize=(14, 10))

        # N distinct colors
        colors = cm.get_cmap("tab20").colors  # type: ignore
        ax.set_prop_cycle(color=colors)

        all_dates = []
        for dates, values, label in zip(dates_list, values_list, labels):
            if not dates:
                continue
            ax.plot(dates, values, label=label)  # type: ignore
            all_dates.extend(dates)

        if all_dates:
            min_date = min(all_dates)
            max_date = max(all_dates)
            span_days = (max_date - min_date).days
            pad_days = int(span_days * 0.05)
            ax.set_xlim(
                min_date - timedelta(days=pad_days), max_date + timedelta(days=pad_days)  # type: ignore
            )

        ax.set_title(title)
        ax.set_ylabel(ylabel)
        x_locator = mdates.AutoDateLocator(minticks=6, maxticks=20)  # type: ignore
        ax.xaxis.set_major_locator(x_locator)
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(x_locator))  # type: ignore
        ax.yaxis.set_major_locator(mticker.MaxNLocator(nbins=10))
        # ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1), fontsize="small")
        ax.legend(fontsize="small")
        # fig.subplots_adjust(left=0.06, right=0.94)
        return fig

    def save_csv(self, output_dir: Path, item_count: int) -> None:
        """Save csv of top N items to file."""
        top_plays = self.get_top_plays(item_count)

        field_names = ["Rank"]
        if self.key_type == KeyType.SONGS:
            field_names.append("Song")
        elif self.key_type == KeyType.ALBUMS:
            field_names.append("Album")
        field_names.extend(["Artist", "Plays", "Total Time (min)"])

        year_str = str(self.year) if self.year else "all_time"
        p = output_dir / "csvs" / f"{year_str}_{self.key_type.value}.csv"
        p.parent.mkdir(exist_ok=True, parents=True)
        with open(p, "w") as f:
            writer = csv.writer(f)
            writer.writerow(field_names)
            for i, key in enumerate(top_plays, start=1):
                count = self.play_counter[key]
                mins = self.time_counter[key]
                writer.writerow([str(i), *key, str(count), str(int(mins))])


def print_yearly_totals(plays: list[Play], console: Console) -> None:
    """
    Aggregate plays and listening time (minutes) by year and print a Rich table.

    `plays` should be an iterable of `Play` objects and `console` a Rich
    `Console` instance where the table will be printed.
    """
    minutes_by_year: dict[int, float] = defaultdict(float)
    plays_by_year: dict[int, int] = defaultdict(int)

    for p in plays:
        y = p.played_at.year
        minutes_by_year[y] += p.minutes
        plays_by_year[y] += 1

    title = "Total Listening by Year"
    t = Table(title=title)
    t.add_column("Year", style="bold")
    t.add_column("Total Plays", justify="right")
    t.add_column("Total Time (minutes)", justify="right")

    # iterate a deterministic, sorted list of all years seen in either counter
    all_years = sorted(set(minutes_by_year.keys()) | set(plays_by_year.keys()))
    for year in all_years:
        t.add_row(
            str(year),
            str(plays_by_year.get(year, 0)),
            str(int(minutes_by_year.get(year, 0))),
        )

    console.print(t)


@click.command()
@click.option(
    "--summarize",
    type=click.Choice(["songs", "albums", "artists", "all"]),
    default="all",
)
@click.option("--data-dir", default="data", help="Path to data directory")
@click.option("--top", type=int, default=10)
@click.option("--artist")
@click.option("--year")
@click.option(
    "--sort-by",
    type=click.Choice(["plays", "minutes"]),
    default="plays",
    help="Primary sort metric for tables and plots",
)
@click.option("--plot", type=click.Choice(["rolling", "cumulative", "all"]))
@click.option(
    "--rolling-window",
    default=30,
    type=int,
    help="Window size (in days) for rolling-average plots",
)
@click.option("--export", is_flag=True)
@click.option("--csv-num-items", type=int, default=1000)
def main(
    summarize: str,
    data_dir: str,
    top: int,
    artist: str | None,
    year: str | None,
    sort_by: str,
    plot: str,
    rolling_window: int,
    export: bool,
    csv_num_items: int,
) -> None:
    """
    Summarize spotify history.

    Main CLI function.
    """
    sort_by_enum = SortBy(sort_by)
    console = Console()

    # TODO: Add datetime
    export_path = Path("exports")
    if export_path.exists():
        shutil.rmtree(export_path)

    if summarize == "all":
        key_types = [KeyType.ARTISTS, KeyType.ALBUMS, KeyType.SONGS]
    else:
        key_types = [KeyType[summarize.upper()]]

    plays = Aggregator.parse_plays(data_dir, artist=artist)

    years: list[int] | list[None]
    if year == "all":
        years = sorted(list(set([p.played_at.year for p in plays])))
    elif year is not None:
        years = [int(year)]
    else:
        years = [None]

    if plot == "all" or export:
        plots = ["cumulative", "rolling"]
    elif plot:
        plots = [plot]
    else:
        plots = []

    for key_type in key_types:
        for y in years:
            if year is not None:
                filtered_plays = [p for p in plays if p.played_at.year == y]
            else:
                filtered_plays = plays

            aggregator = Aggregator.from_plays(
                filtered_plays, key_type, top, sort_by_enum, artist, y
            )
            aggregator.print_table(console)

            for plot_type in plots:
                figure, output_path = aggregator.create_plot(plot_type, rolling_window)
                if export:
                    full_path = export_path / output_path
                    full_path.parent.mkdir(exist_ok=True, parents=True)
                    figure.savefig(full_path, bbox_inches="tight")
                    plt.close(figure)

                    aggregator.save_csv(export_path, csv_num_items)

    if year == "all" or year is None:
        print_yearly_totals(plays, console)

    if plot and not export:
        plt.show()
