from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


CLEAN_COLUMNS = [
    "tourney_id",
    "tourney_name",
    "surface",
    "draw_size",
    "tourney_level",
    "tourney_date",
    "match_num",
    "p1_id",
    "p1_seed",
    "p1_entry",
    "p1_name",
    "p1_hand",
    "p1_ht",
    "p1_ioc",
    "p1_age",
    "p2_id",
    "p2_seed",
    "p2_entry",
    "p2_name",
    "p2_hand",
    "p2_ht",
    "p2_ioc",
    "p2_age",
    "score",
    "best_of",
    "round",
    "minutes",
    "p1_ace",
    "p1_df",
    "p1_svpt",
    "p1_1stIn",
    "p1_1stWon",
    "p1_2ndWon",
    "p1_SvGms",
    "p1_bpSaved",
    "p1_bpFaced",
    "p2_ace",
    "p2_df",
    "p2_svpt",
    "p2_1stIn",
    "p2_1stWon",
    "p2_2ndWon",
    "p2_SvGms",
    "p2_bpSaved",
    "p2_bpFaced",
    "p1_rank",
    "p2_rank",
    "RESULT",
]

REQUIRED_ATP_COLUMNS = [
    "winner_id",
    "loser_id",
    "winner_ht",
    "loser_ht",
    "winner_age",
    "loser_age",
    "w_ace",
    "w_df",
    "w_svpt",
    "w_1stIn",
    "w_1stWon",
    "w_2ndWon",
    "w_SvGms",
    "w_bpSaved",
    "w_bpFaced",
    "l_ace",
    "l_df",
    "l_svpt",
    "l_1stIn",
    "l_1stWon",
    "l_2ndWon",
    "l_SvGms",
    "l_bpSaved",
    "l_bpFaced",
    "winner_rank",
    "loser_rank",
    "surface",
    "round",
    "best_of",
]

CHARTING_MATCHES_URL = (
    "https://raw.githubusercontent.com/JeffSackmann/tennis_MatchChartingProject/master/"
    "charting-m-matches.csv"
)
CHARTING_OVERVIEW_URL = (
    "https://raw.githubusercontent.com/JeffSackmann/tennis_MatchChartingProject/master/"
    "charting-m-stats-Overview.csv"
)


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    text = _strip_accents(str(value))
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_tourney(value: str | None) -> str:
    return normalize_text(value)


def decode_slug(value: str | None) -> str | None:
    if not value:
        return None
    return value.replace("_", " ").replace("-", " ").strip()


def parse_match_url(url: str) -> dict:
    slug = url.split("?")[0].split("/")[-1]
    if not slug.endswith(".html"):
        return {}
    slug = slug[:-5]
    parts = slug.split("-")
    if len(parts) < 5:
        return {}

    date_str = parts[0]
    gender = parts[1].upper()
    round_part = parts[-3]
    p1_slug = parts[-2]
    p2_slug = parts[-1]
    tourney_slug = "-".join(parts[2:-3])

    return {
        "tourney_date": int(date_str) if date_str.isdigit() else None,
        "gender": gender,
        "round": round_part,
        "tourney_name": decode_slug(tourney_slug),
        "p1_name": decode_slug(p1_slug),
        "p2_name": decode_slug(p2_slug),
    }


def parse_score_line(score_line: str | None) -> dict:
    if not score_line:
        return {}
    score_line = score_line.strip()
    for pattern in [
        r"^(.*?)\s+d\.\s+(.*?)\s+(\d.*)$",
        r"^(.*?)\s+def\.\s+(.*?)\s+(\d.*)$",
    ]:
        match = re.match(pattern, score_line)
        if match:
            winner, loser, score = match.groups()
            return {
                "winner_name": winner.strip(),
                "loser_name": loser.strip(),
                "score": score.strip(),
            }
    return {}


def _normalize_col_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower().strip())


def _find_column(columns: Iterable[str], patterns: list[str]) -> str | None:
    normalized = {_normalize_col_name(col): col for col in columns}
    for pattern in patterns:
        key = _normalize_col_name(pattern)
        if key in normalized:
            return normalized[key]
    for col in columns:
        col_norm = _normalize_col_name(col)
        for pattern in patterns:
            if _normalize_col_name(pattern) in col_norm:
                return col
    return None


def _coerce_number(value) -> float | None:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("%", "").replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def _parse_bp_pair(value) -> tuple[float | None, float | None]:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None, None
    text = str(value).strip()
    if "/" not in text:
        return None, None
    parts = text.split("/")
    if len(parts) != 2:
        return None, None
    saved = _coerce_number(parts[0])
    faced = _coerce_number(parts[1])
    return saved, faced


def load_charting_matches(source: str | Path = CHARTING_MATCHES_URL) -> pd.DataFrame:
    df = pd.read_csv(source, low_memory=False)
    df.columns = [str(col).strip() for col in df.columns]
    rename_map = {
        "Player 1": "player_1",
        "Player 2": "player_2",
        "Pl 1 hand": "p1_hand",
        "Pl 2 hand": "p2_hand",
        "Date": "date",
        "Tournament": "tournament",
        "Round": "round",
        "Surface": "surface",
        "Best of": "best_of",
    }
    df = df.rename(columns=rename_map)
    player1_col = _find_column(df.columns, ["player_1", "player1", "player 1", "pl1"])
    player2_col = _find_column(df.columns, ["player_2", "player2", "player 2", "pl2"])
    if player1_col and player1_col != "player_1":
        df = df.rename(columns={player1_col: "player_1"})
    if player2_col and player2_col != "player_2":
        df = df.rename(columns={player2_col: "player_2"})

    if "match_id" not in df.columns:
        match_col = _find_column(df.columns, ["match_id", "matchid"])
        if match_col:
            df = df.rename(columns={match_col: "match_id"})
    score_col = _find_column(df.columns, ["score", "match score"])
    if score_col and score_col != "score":
        df = df.rename(columns={score_col: "score"})
    winner_col = _find_column(df.columns, ["winner_name", "winner", "winning player", "winner player"])
    if winner_col and winner_col != "winner_name":
        df = df.rename(columns={winner_col: "winner_name"})
    loser_col = _find_column(df.columns, ["loser_name", "loser", "losing player", "loser player"])
    if loser_col and loser_col != "loser_name":
        df = df.rename(columns={loser_col: "loser_name"})

    df["match_id"] = df["match_id"].astype(str)
    if "date" in df.columns:
        df["date"] = pd.to_numeric(df["date"], errors="coerce")
    return df


def load_charting_overview_stats(source: str | Path = CHARTING_OVERVIEW_URL) -> pd.DataFrame:
    df = pd.read_csv(source, low_memory=False)
    df.columns = [str(col).strip() for col in df.columns]
    return df


def build_player_lookup(existing: pd.DataFrame) -> dict[str, dict]:
    if existing.empty:
        return {}

    def _player_frame(prefix: str) -> pd.DataFrame:
        cols = {
            f"{prefix}_name": "name",
            f"{prefix}_id": "id",
            f"{prefix}_hand": "hand",
            f"{prefix}_ht": "ht",
            f"{prefix}_ioc": "ioc",
            f"{prefix}_age": "age",
            f"{prefix}_rank": "rank",
        }
        frame = existing[list(cols.keys()) + ["tourney_date"]].rename(columns=cols)
        return frame

    frames = [_player_frame("p1"), _player_frame("p2")]
    df = pd.concat(frames, ignore_index=True)
    df = df.dropna(subset=["name"])
    df["tourney_date"] = pd.to_numeric(df["tourney_date"], errors="coerce")
    df["norm_name"] = df["name"].map(normalize_text)
    df = df.sort_values("tourney_date")

    lookup: dict[str, dict] = {}
    for norm_name, group in df.groupby("norm_name", sort=False):
        record: dict[str, float | str | None] = {}
        for field in ["id", "hand", "ht", "ioc", "age", "rank"]:
            series = group[field].dropna()
            record[field] = series.iloc[-1] if not series.empty else None
        lookup[norm_name] = record
    return lookup


def load_atp_matches(paths: Iterable[str | Path]) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for path in paths:
        path = Path(path)
        if not path.exists():
            continue
        frames.append(pd.read_csv(path))

    if not frames:
        raise FileNotFoundError(
            "Nenhum arquivo atp_matches encontrado. Informe um caminho valido."
        )

    df = pd.concat(frames, ignore_index=True)
    df["tourney_date"] = pd.to_numeric(df["tourney_date"], errors="coerce")
    df["norm_winner"] = df["winner_name"].map(normalize_text)
    df["norm_loser"] = df["loser_name"].map(normalize_text)
    df["norm_tourney"] = df["tourney_name"].map(normalize_tourney)
    return df


def _date_window(match_date: int) -> tuple[int, int]:
    """Return a permissive window for tourney_date matching."""
    match_dt = datetime.strptime(str(match_date), "%Y%m%d")
    start = match_dt - timedelta(days=7)
    end = match_dt + timedelta(days=14)
    return int(start.strftime("%Y%m%d")), int(end.strftime("%Y%m%d"))


def _match_candidates(atp_df: pd.DataFrame, meta: dict) -> pd.DataFrame:
    date = meta.get("tourney_date")
    round_name = meta.get("round")
    if date is None or round_name is None:
        return pd.DataFrame()

    date_min, date_max = _date_window(int(date))
    candidates = atp_df[
        (atp_df["tourney_date"] >= date_min)
        & (atp_df["tourney_date"] <= date_max)
        & (atp_df["round"] == round_name)
    ]
    if candidates.empty:
        return candidates

    winner = meta.get("winner_name")
    loser = meta.get("loser_name")
    norm_p1 = normalize_text(meta.get("p1_name"))
    norm_p2 = normalize_text(meta.get("p2_name"))

    if winner and loser:
        norm_w = normalize_text(winner)
        norm_l = normalize_text(loser)
        candidates = candidates[
            (candidates["norm_winner"] == norm_w)
            & (candidates["norm_loser"] == norm_l)
        ]
    else:
        candidates = candidates[
            ((candidates["norm_winner"] == norm_p1) & (candidates["norm_loser"] == norm_p2))
            | ((candidates["norm_winner"] == norm_p2) & (candidates["norm_loser"] == norm_p1))
        ]

    return candidates


def match_to_atp_row(atp_df: pd.DataFrame, meta: dict) -> pd.Series | None:
    candidates = _match_candidates(atp_df, meta)
    if candidates.empty:
        return None

    tourney_norm = normalize_tourney(meta.get("tourney_name"))
    if tourney_norm:
        exact = candidates[candidates["norm_tourney"] == tourney_norm]
        if not exact.empty:
            candidates = exact
        else:
            mask = candidates["norm_tourney"].apply(
                lambda value: isinstance(value, str)
                and (tourney_norm in value or value in tourney_norm)
            )
            partial = candidates[mask]
            if not partial.empty:
                candidates = partial

    return candidates.iloc[0]


def build_atp_rows_from_scrape(
    scraped_results: Iterable[dict],
    atp_df: pd.DataFrame,
    gender: str = "M",
) -> tuple[pd.DataFrame, list[dict], list[str]]:
    rows: list[pd.Series] = []
    skipped: list[dict] = []
    matched_urls: list[str] = []
    gender = gender.upper()

    for item in scraped_results:
        if not isinstance(item, dict):
            continue
        if item.get("error"):
            skipped.append({"url": item.get("url"), "reason": item.get("error")})
            continue

        meta = parse_match_url(item.get("url", ""))
        if not meta:
            skipped.append({"url": item.get("url"), "reason": "invalid_url"})
            continue
        if meta.get("gender") != gender:
            continue

        score_meta = parse_score_line(item.get("score_line"))
        meta.update(score_meta)

        row = match_to_atp_row(atp_df, meta)
        if row is None:
            skipped.append({"url": item.get("url"), "reason": "match_not_found"})
            continue
        rows.append(row)
        if item.get("url"):
            matched_urls.append(item["url"])

    if not rows:
        return pd.DataFrame(), skipped, matched_urls

    df = pd.DataFrame(rows).drop_duplicates(
        subset=["tourney_id", "match_num"], keep="first"
    )
    return df, skipped, matched_urls


def convert_atp_to_clean(
    atp_df: pd.DataFrame,
    seed: int | None = 42,
    randomize: bool = True,
    drop_na: bool = True,
) -> pd.DataFrame:
    if atp_df.empty:
        return pd.DataFrame(columns=CLEAN_COLUMNS)

    df = atp_df.copy()
    if drop_na:
        df = df.dropna(subset=REQUIRED_ATP_COLUMNS).reset_index(drop=True)
    else:
        df = df.reset_index(drop=True)

    columns_winner = [
        "winner_id",
        "winner_seed",
        "winner_entry",
        "winner_name",
        "winner_hand",
        "winner_ht",
        "winner_ioc",
        "winner_age",
        "w_ace",
        "w_df",
        "w_svpt",
        "w_1stIn",
        "w_1stWon",
        "w_2ndWon",
        "w_SvGms",
        "w_bpSaved",
        "w_bpFaced",
        "winner_rank",
        "winner_rank_points",
    ]
    columns_loser = [
        "loser_id",
        "loser_seed",
        "loser_entry",
        "loser_name",
        "loser_hand",
        "loser_ht",
        "loser_ioc",
        "loser_age",
        "l_ace",
        "l_df",
        "l_svpt",
        "l_1stIn",
        "l_1stWon",
        "l_2ndWon",
        "l_SvGms",
        "l_bpSaved",
        "l_bpFaced",
        "loser_rank",
        "loser_rank_points",
    ]

    rename_dict = {col: col.replace("winner", "p1").replace("w_", "p1_") for col in columns_winner}
    rename_dict.update({col: col.replace("loser", "p2").replace("l_", "p2_") for col in columns_loser})
    df = df.rename(columns=rename_dict)

    for col in ["p1_rank_points", "p2_rank_points"]:
        if col in df.columns:
            df = df.drop(columns=[col])

    df["tourney_date"] = pd.to_numeric(df["tourney_date"], errors="coerce")

    df["RESULT"] = 1
    if randomize and len(df) > 0:
        rng = np.random.default_rng(seed)
        mask = rng.random(len(df)) < 0.5
        df.loc[mask, "RESULT"] = 0

        pairs = []
        for col in df.columns:
            if col.startswith("p1_"):
                counterpart = col.replace("p1_", "p2_")
                if counterpart in df.columns:
                    pairs.append((col, counterpart))

        if mask.any():
            for p1_col, p2_col in pairs:
                tmp = df.loc[mask, p1_col].copy()
                df.loc[mask, p1_col] = df.loc[mask, p2_col].values
                df.loc[mask, p2_col] = tmp.values

    for col in ["RESULT"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

    missing_cols = [col for col in CLEAN_COLUMNS if col not in df.columns]
    if missing_cols:
        for col in missing_cols:
            df[col] = np.nan

    df = df[CLEAN_COLUMNS]
    return df


def _extract_stats_from_overview_df(overview_df: pd.DataFrame) -> dict[str, dict]:
    if overview_df is None or overview_df.empty:
        return {}

    df = overview_df.copy()
    df.columns = [str(col).strip() for col in df.columns]

    player_col = _find_column(df.columns, ["player", "name"])
    if not player_col:
        player_col = df.columns[0]

    col_map = {
        "svpt": _find_column(df.columns, ["svpt", "sv pts", "serve points", "svpoints"]),
        "ace": _find_column(df.columns, ["ace", "aces"]),
        "ace_pct": _find_column(df.columns, ["a%", "ace%"]),
        "df": _find_column(df.columns, ["df", "double fault", "doublefault"]),
        "df_pct": _find_column(df.columns, ["df%", "double fault%"]),
        "first_in": _find_column(df.columns, ["1stin", "1st in", "first in", "1st in%"]),
        "first_won": _find_column(df.columns, ["1stwon", "1st won", "first won", "1st won%"]),
        "second_won": _find_column(df.columns, ["2ndwon", "2nd won", "second won", "2nd won%"]),
        "sv_gms": _find_column(df.columns, ["svgms", "sv gms", "service games"]),
        "bp": _find_column(df.columns, ["bp", "bp%", "bp saved/faced", "bp saved"]),
        "bp_saved": _find_column(df.columns, ["bpsaved", "bp saved"]),
        "bp_faced": _find_column(df.columns, ["bpfaced", "bp faced"]),
    }

    stats: dict[str, dict] = {}
    for _, row in df.iterrows():
        player_name = str(row.get(player_col, "")).strip()
        if not player_name:
            continue
        norm_name = normalize_text(player_name)

        svpt = _coerce_number(row[col_map["svpt"]]) if col_map["svpt"] else None

        ace = _coerce_number(row[col_map["ace"]]) if col_map["ace"] else None
        if ace is None and col_map["ace_pct"] and svpt is not None:
            ace_pct = _coerce_number(row[col_map["ace_pct"]])
            if ace_pct is not None:
                ace = round((ace_pct / 100.0) * svpt, 3)

        df_val = _coerce_number(row[col_map["df"]]) if col_map["df"] else None
        if df_val is None and col_map["df_pct"] and svpt is not None:
            df_pct = _coerce_number(row[col_map["df_pct"]])
            if df_pct is not None:
                df_val = round((df_pct / 100.0) * svpt, 3)

        first_in = _coerce_number(row[col_map["first_in"]]) if col_map["first_in"] else None
        first_in_pct = None
        if col_map["first_in"] and "%" in str(col_map["first_in"]):
            first_in_pct = first_in
            first_in = None
        if first_in is None and first_in_pct is not None and svpt is not None:
            first_in = round((first_in_pct / 100.0) * svpt, 3)

        first_won = _coerce_number(row[col_map["first_won"]]) if col_map["first_won"] else None
        first_won_pct = None
        if col_map["first_won"] and "%" in str(col_map["first_won"]):
            first_won_pct = first_won
            first_won = None
        if first_won is None and first_won_pct is not None and first_in is not None:
            first_won = round((first_won_pct / 100.0) * first_in, 3)

        second_won = _coerce_number(row[col_map["second_won"]]) if col_map["second_won"] else None
        second_won_pct = None
        if col_map["second_won"] and "%" in str(col_map["second_won"]):
            second_won_pct = second_won
            second_won = None
        if second_won is None and second_won_pct is not None and svpt is not None and first_in is not None:
            second_in = svpt - first_in
            if second_in is not None:
                second_won = round((second_won_pct / 100.0) * second_in, 3)

        sv_gms = _coerce_number(row[col_map["sv_gms"]]) if col_map["sv_gms"] else None

        bp_saved = _coerce_number(row[col_map["bp_saved"]]) if col_map["bp_saved"] else None
        bp_faced = _coerce_number(row[col_map["bp_faced"]]) if col_map["bp_faced"] else None
        if bp_saved is None or bp_faced is None:
            if col_map["bp"]:
                saved_val, faced_val = _parse_bp_pair(row[col_map["bp"]])
                bp_saved = bp_saved if bp_saved is not None else saved_val
                bp_faced = bp_faced if bp_faced is not None else faced_val

        stats[norm_name] = {
            "ace": ace,
            "df": df_val,
            "svpt": svpt,
            "first_in": first_in,
            "first_won": first_won,
            "second_won": second_won,
            "sv_gms": sv_gms,
            "bp_saved": bp_saved,
            "bp_faced": bp_faced,
        }

    return stats


def _build_stats_lookup(stats_df: pd.DataFrame) -> dict[tuple[str, str], dict]:
    if stats_df is None or stats_df.empty:
        return {}

    df = stats_df.copy()
    df.columns = [str(col).strip() for col in df.columns]
    match_col = _find_column(df.columns, ["match_id", "matchid"])
    if not match_col:
        return {}

    player_col = _find_column(df.columns, ["player", "player name", "playername"])
    if player_col:
        col_map = {
            "ace": _find_column(df.columns, ["ace", "aces"]),
            "df": _find_column(df.columns, ["df", "double fault"]),
            "svpt": _find_column(df.columns, ["svpt", "sv pts", "serve points"]),
            "first_in": _find_column(df.columns, ["1stin", "1st in", "first in"]),
            "first_won": _find_column(df.columns, ["1stwon", "1st won", "first won"]),
            "second_won": _find_column(df.columns, ["2ndwon", "2nd won", "second won"]),
            "sv_gms": _find_column(df.columns, ["svgms", "sv gms", "service games"]),
            "bp_saved": _find_column(df.columns, ["bpsaved", "bp saved"]),
            "bp_faced": _find_column(df.columns, ["bpfaced", "bp faced"]),
        }
        lookup: dict[tuple[str, str], dict] = {}
        for _, row in df.iterrows():
            match_id = str(row.get(match_col, "")).strip()
            player_name = str(row.get(player_col, "")).strip()
            if not match_id or not player_name:
                continue
            key = (match_id, normalize_text(player_name))
            lookup[key] = {
                "ace": _coerce_number(row[col_map["ace"]]) if col_map["ace"] else None,
                "df": _coerce_number(row[col_map["df"]]) if col_map["df"] else None,
                "svpt": _coerce_number(row[col_map["svpt"]]) if col_map["svpt"] else None,
                "first_in": _coerce_number(row[col_map["first_in"]]) if col_map["first_in"] else None,
                "first_won": _coerce_number(row[col_map["first_won"]]) if col_map["first_won"] else None,
                "second_won": _coerce_number(row[col_map["second_won"]]) if col_map["second_won"] else None,
                "sv_gms": _coerce_number(row[col_map["sv_gms"]]) if col_map["sv_gms"] else None,
                "bp_saved": _coerce_number(row[col_map["bp_saved"]]) if col_map["bp_saved"] else None,
                "bp_faced": _coerce_number(row[col_map["bp_faced"]]) if col_map["bp_faced"] else None,
            }
        return lookup

    return {}


def build_charting_rows_from_scrape(
    scraped_results: Iterable[dict],
    charting_matches: pd.DataFrame,
    player_lookup: dict[str, dict],
    charting_stats: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, list[dict], list[str]]:
    rows: list[dict] = []
    skipped: list[dict] = []
    matched_urls: list[str] = []

    charting_index = None
    if not charting_matches.empty and "match_id" in charting_matches.columns:
        charting_index = charting_matches.set_index("match_id", drop=False)

    stats_lookup = _build_stats_lookup(charting_stats) if charting_stats is not None else {}

    def _get_meta_value(meta: pd.Series | None, keys: list[str]) -> str | None:
        if meta is None:
            return None
        for key in keys:
            value = meta.get(key)
            if value is None:
                continue
            if isinstance(value, float) and np.isnan(value):
                continue
            text = str(value).strip()
            if text:
                return text
        return None

    def _resolve_player(value: str | None, p1: str | None, p2: str | None) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        if not text:
            return None
        lower = text.lower()
        if lower in {"1", "p1", "player1", "player 1", "pl1", "pl 1"}:
            return p1
        if lower in {"2", "p2", "player2", "player 2", "pl2", "pl 2"}:
            return p2
        return text

    def _infer_opponent(name: str | None, p1: str | None, p2: str | None) -> str | None:
        if not name or not p1 or not p2:
            return None
        norm = normalize_text(name)
        if normalize_text(p1) == norm:
            return p2
        if normalize_text(p2) == norm:
            return p1
        return None

    for item in scraped_results:
        if not isinstance(item, dict):
            continue
        error = item.get("error")
        if error and error != "overview_table_not_found":
            skipped.append({"url": item.get("url"), "reason": error})
            continue

        url = item.get("url", "")
        match_id = url.split("?")[0].split("/")[-1].replace(".html", "")
        if not match_id:
            skipped.append({"url": url, "reason": "invalid_match_id"})
            continue

        score_meta = parse_score_line(item.get("score_line"))
        winner_name = score_meta.get("winner_name") if score_meta else None
        loser_name = score_meta.get("loser_name") if score_meta else None
        score = score_meta.get("score") if score_meta else None

        chart_meta = (
            charting_index.loc[match_id]
            if charting_index is not None and match_id in charting_index.index
            else None
        )
        if isinstance(chart_meta, pd.DataFrame):
            chart_meta = chart_meta.iloc[0]
        player_1 = None
        player_2 = None
        p1_hand = None
        p2_hand = None
        tourney_name = None
        surface = None
        best_of = None
        round_name = None
        tourney_date = None

        if chart_meta is not None:
            player_1 = chart_meta.get("player_1")
            player_2 = chart_meta.get("player_2")
            p1_hand = chart_meta.get("p1_hand")
            p2_hand = chart_meta.get("p2_hand")
            tourney_name = chart_meta.get("tournament")
            surface = chart_meta.get("surface")
            best_of = chart_meta.get("best_of")
            round_name = chart_meta.get("round")
            tourney_date = chart_meta.get("date")

            if score is None:
                score = _get_meta_value(chart_meta, ["score"])

            if winner_name is None:
                winner_name = _resolve_player(
                    _get_meta_value(chart_meta, ["winner_name", "winner"]),
                    player_1,
                    player_2,
                )
            if loser_name is None:
                loser_name = _resolve_player(
                    _get_meta_value(chart_meta, ["loser_name", "loser"]),
                    player_1,
                    player_2,
                )

        meta = parse_match_url(url)
        if tourney_name is None:
            tourney_name = meta.get("tourney_name")
        if round_name is None:
            round_name = meta.get("round")
        if tourney_date is None:
            tourney_date = meta.get("tourney_date")

        url_p1 = meta.get("p1_name")
        url_p2 = meta.get("p2_name")

        if winner_name and not loser_name:
            loser_name = _infer_opponent(winner_name, player_1, player_2) or _infer_opponent(
                winner_name, url_p1, url_p2
            )
        if loser_name and not winner_name:
            winner_name = _infer_opponent(loser_name, player_1, player_2) or _infer_opponent(
                loser_name, url_p1, url_p2
            )
        if not winner_name and not loser_name:
            winner_name = player_1 or url_p1
            loser_name = player_2 or url_p2

        if not winner_name or not loser_name:
            skipped.append({"url": url, "reason": "players_not_found"})
            continue

        overview_stats = _extract_stats_from_overview_df(item.get("overview_df")) if item.get("overview_df") is not None else {}

        def _stats_for(name: str | None) -> dict:
            if not name:
                return {}
            norm = normalize_text(name)
            if stats_lookup:
                key = (match_id, norm)
                if key in stats_lookup:
                    return stats_lookup[key]
            return overview_stats.get(norm, {})

        winner_stats = _stats_for(winner_name)
        loser_stats = _stats_for(loser_name)

        def _player_meta(name: str | None) -> dict:
            if not name:
                return {}
            return player_lookup.get(normalize_text(name), {})

        winner_meta = _player_meta(winner_name)
        loser_meta = _player_meta(loser_name)

        if player_1 and normalize_text(player_1) == normalize_text(winner_name):
            winner_hand = p1_hand
            loser_hand = p2_hand
        elif player_2 and normalize_text(player_2) == normalize_text(winner_name):
            winner_hand = p2_hand
            loser_hand = p1_hand
        else:
            winner_hand = None
            loser_hand = None

        row = {
            "tourney_id": match_id,
            "tourney_name": tourney_name,
            "surface": surface,
            "draw_size": np.nan,
            "tourney_level": np.nan,
            "tourney_date": tourney_date,
            "match_num": match_id,
            "winner_id": winner_meta.get("id"),
            "winner_seed": np.nan,
            "winner_entry": np.nan,
            "winner_name": winner_name,
            "winner_hand": winner_hand or winner_meta.get("hand"),
            "winner_ht": winner_meta.get("ht"),
            "winner_ioc": winner_meta.get("ioc"),
            "winner_age": winner_meta.get("age"),
            "loser_id": loser_meta.get("id"),
            "loser_seed": np.nan,
            "loser_entry": np.nan,
            "loser_name": loser_name,
            "loser_hand": loser_hand or loser_meta.get("hand"),
            "loser_ht": loser_meta.get("ht"),
            "loser_ioc": loser_meta.get("ioc"),
            "loser_age": loser_meta.get("age"),
            "score": score,
            "best_of": best_of,
            "round": round_name,
            "minutes": np.nan,
            "w_ace": winner_stats.get("ace"),
            "w_df": winner_stats.get("df"),
            "w_svpt": winner_stats.get("svpt"),
            "w_1stIn": winner_stats.get("first_in"),
            "w_1stWon": winner_stats.get("first_won"),
            "w_2ndWon": winner_stats.get("second_won"),
            "w_SvGms": winner_stats.get("sv_gms"),
            "w_bpSaved": winner_stats.get("bp_saved"),
            "w_bpFaced": winner_stats.get("bp_faced"),
            "l_ace": loser_stats.get("ace"),
            "l_df": loser_stats.get("df"),
            "l_svpt": loser_stats.get("svpt"),
            "l_1stIn": loser_stats.get("first_in"),
            "l_1stWon": loser_stats.get("first_won"),
            "l_2ndWon": loser_stats.get("second_won"),
            "l_SvGms": loser_stats.get("sv_gms"),
            "l_bpSaved": loser_stats.get("bp_saved"),
            "l_bpFaced": loser_stats.get("bp_faced"),
            "winner_rank": winner_meta.get("rank"),
            "loser_rank": loser_meta.get("rank"),
        }

        rows.append(row)
        if url:
            matched_urls.append(url)

    if not rows:
        return pd.DataFrame(), skipped, matched_urls
    return pd.DataFrame(rows), skipped, matched_urls


def merge_clean_datasets(existing: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    if existing.empty:
        return new
    if new.empty:
        return existing

    existing = existing.copy()
    new = new.copy()

    existing["__key"] = existing["tourney_id"].astype(str) + "|" + existing["match_num"].astype(str)
    new["__key"] = new["tourney_id"].astype(str) + "|" + new["match_num"].astype(str)

    new = new[~new["__key"].isin(existing["__key"])]
    merged = pd.concat([existing, new], ignore_index=True)

    merged = merged.drop(columns=["__key"], errors="ignore")
    merged = merged[CLEAN_COLUMNS]
    merged = merged.sort_values(["tourney_date", "tourney_name"]).reset_index(drop=True)
    return merged
