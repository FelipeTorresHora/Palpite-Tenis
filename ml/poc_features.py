from __future__ import annotations

from pathlib import Path
from functools import lru_cache

import numpy as np
import pandas as pd


REPO_ROOT = Path(__file__).resolve().parents[1]
FEATURES_PATH = REPO_ROOT / "data" / "bk" / "1finalDatasetWithQualifiersWith2025.csv"
MATCHES_PATH = REPO_ROOT / "data" / "bk" / "atp_matches_2025.csv"
RESULT_COL = "RESULT"


def is_lfs_pointer(path: Path) -> bool:
    try:
        with path.open("r", encoding="utf-8") as f:
            first_line = f.readline().strip()
        return first_line.startswith("version https://git-lfs.github.com/spec/v1")
    except OSError:
        return False


@lru_cache(maxsize=1)
def load_features_df() -> pd.DataFrame:
    if not FEATURES_PATH.exists() or is_lfs_pointer(FEATURES_PATH):
        raise FileNotFoundError("Dataset de features não disponível para PoC.")
    return pd.read_csv(FEATURES_PATH)


@lru_cache(maxsize=1)
def load_matches_df() -> pd.DataFrame:
    if not MATCHES_PATH.exists() or is_lfs_pointer(MATCHES_PATH):
        raise FileNotFoundError("Dataset de partidas não disponível para PoC.")
    df = pd.read_csv(MATCHES_PATH)
    df["tourney_date"] = pd.to_datetime(df["tourney_date"], format="%Y%m%d", errors="coerce")
    return df


def safe_div(numerator, denominator):
    return np.where(denominator > 0, numerator / denominator, np.nan)


def build_player_matches(matches: pd.DataFrame) -> pd.DataFrame:
    winner_cols = {
        "winner_name": "player",
        "loser_name": "opponent",
        "winner_age": "age",
        "winner_rank": "rank",
        "winner_ht": "height",
        "w_ace": "ace",
        "w_df": "df",
        "w_svpt": "svpt",
        "w_1stIn": "first_in",
        "w_1stWon": "first_won",
        "w_2ndWon": "second_won",
        "w_bpSaved": "bp_saved",
        "w_bpFaced": "bp_faced",
        "l_ace": "opp_ace",
        "l_df": "opp_df",
        "l_svpt": "opp_svpt",
        "l_1stIn": "opp_first_in",
        "l_1stWon": "opp_first_won",
        "l_2ndWon": "opp_second_won",
        "l_bpSaved": "opp_bp_saved",
        "l_bpFaced": "opp_bp_faced",
    }
    loser_cols = {
        "loser_name": "player",
        "winner_name": "opponent",
        "loser_age": "age",
        "loser_rank": "rank",
        "loser_ht": "height",
        "l_ace": "ace",
        "l_df": "df",
        "l_svpt": "svpt",
        "l_1stIn": "first_in",
        "l_1stWon": "first_won",
        "l_2ndWon": "second_won",
        "l_bpSaved": "bp_saved",
        "l_bpFaced": "bp_faced",
        "w_ace": "opp_ace",
        "w_df": "opp_df",
        "w_svpt": "opp_svpt",
        "w_1stIn": "opp_first_in",
        "w_1stWon": "opp_first_won",
        "w_2ndWon": "opp_second_won",
        "w_bpSaved": "opp_bp_saved",
        "w_bpFaced": "opp_bp_faced",
    }

    base_cols = [
        "tourney_date",
        "surface",
        "draw_size",
        "round",
        "best_of",
    ]

    winner_df = matches[base_cols + list(winner_cols.keys())].rename(columns=winner_cols)
    winner_df["is_win"] = 1

    loser_df = matches[base_cols + list(loser_cols.keys())].rename(columns=loser_cols)
    loser_df["is_win"] = 0

    df = pd.concat([winner_df, loser_df], ignore_index=True)

    numeric_cols = [
        "age",
        "rank",
        "height",
        "ace",
        "df",
        "svpt",
        "first_in",
        "first_won",
        "second_won",
        "bp_saved",
        "bp_faced",
        "opp_ace",
        "opp_df",
        "opp_svpt",
        "opp_first_in",
        "opp_first_won",
        "opp_second_won",
        "opp_bp_saved",
        "opp_bp_faced",
        "draw_size",
        "best_of",
    ]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["ace_rate"] = safe_div(df["ace"], df["svpt"])
    df["df_rate"] = safe_div(df["df"], df["svpt"])
    df["first_in_rate"] = safe_div(df["first_in"], df["svpt"])
    df["first_won_rate"] = safe_div(df["first_won"], df["first_in"])
    df["second_in"] = df["svpt"] - df["first_in"]
    df["second_won_rate"] = safe_div(df["second_won"], df["second_in"])
    df["bp_saved_rate"] = safe_div(df["bp_saved"], df["bp_faced"])

    df["opp_second_in"] = df["opp_svpt"] - df["opp_first_in"]
    df["ret_1st_won_rate"] = 1 - safe_div(df["opp_first_won"], df["opp_first_in"])
    df["ret_2nd_won_rate"] = 1 - safe_div(df["opp_second_won"], df["opp_second_in"])
    df["ret_ace_against_rate"] = safe_div(df["opp_ace"], df["opp_svpt"])
    df["rpw_rate"] = safe_div(
        df["opp_svpt"] - df["opp_first_won"] - df["opp_second_won"], df["opp_svpt"]
    )

    df["points_won"] = df["first_won"] + df["second_won"] + (
        df["opp_svpt"] - df["opp_first_won"] - df["opp_second_won"]
    )
    df["points_total"] = df["svpt"] + df["opp_svpt"]
    df["total_pts_won_rate"] = safe_div(df["points_won"], df["points_total"])

    df["points_lost"] = df["points_total"] - df["points_won"]
    df["dominance_ratio"] = safe_div(df["points_won"], df["points_lost"])

    df["bp_conv_rate"] = safe_div(
        df["opp_bp_faced"] - df["opp_bp_saved"], df["opp_bp_faced"]
    )

    return df


def latest_value(series: pd.Series):
    series = series.dropna()
    if series.empty:
        return None
    return series.iloc[-1]


def summarize_last_n(df: pd.DataFrame, n: int) -> dict:
    window = df.tail(n)
    if window.empty:
        return {
            "count": 0,
            "win_rate": None,
            "ace_rate": None,
            "df_rate": None,
            "first_in_rate": None,
            "first_won_rate": None,
            "second_won_rate": None,
            "bp_saved_rate": None,
            "bp_conv_rate": None,
            "ret_1st_won_rate": None,
            "ret_2nd_won_rate": None,
            "ret_ace_against_rate": None,
            "rpw_rate": None,
            "total_pts_won_rate": None,
            "dominance_ratio": None,
        }
    return {
        "count": len(window),
        "win_rate": float(window["is_win"].mean()),
        "ace_rate": float(window["ace_rate"].mean()),
        "df_rate": float(window["df_rate"].mean()),
        "first_in_rate": float(window["first_in_rate"].mean()),
        "first_won_rate": float(window["first_won_rate"].mean()),
        "second_won_rate": float(window["second_won_rate"].mean()),
        "bp_saved_rate": float(window["bp_saved_rate"].mean()),
        "bp_conv_rate": float(window["bp_conv_rate"].mean()),
        "ret_1st_won_rate": float(window["ret_1st_won_rate"].mean()),
        "ret_2nd_won_rate": float(window["ret_2nd_won_rate"].mean()),
        "ret_ace_against_rate": float(window["ret_ace_against_rate"].mean()),
        "rpw_rate": float(window["rpw_rate"].mean()),
        "total_pts_won_rate": float(window["total_pts_won_rate"].mean()),
        "dominance_ratio": float(window["dominance_ratio"].mean()),
    }


def build_player_stats(player_matches: pd.DataFrame, player: str, surface: str) -> dict | None:
    df = player_matches[player_matches["player"] == player].copy()
    if surface != "All":
        df = df[df["surface"] == surface]
    df = df.sort_values("tourney_date")
    if df.empty:
        return None

    stats = {
        "age": latest_value(df["age"]),
        "rank": latest_value(df["rank"]),
        "height": latest_value(df["height"]),
        "windows": {},
    }
    for n in [3, 10, 25, 50, 100]:
        stats["windows"][n] = summarize_last_n(df, n)
    return stats


def h2h_diff(matches: pd.DataFrame, player_1: str, player_2: str, surface: str) -> int:
    mask = (
        (matches["winner_name"] == player_1) & (matches["loser_name"] == player_2)
    ) | ((matches["winner_name"] == player_2) & (matches["loser_name"] == player_1))
    subset = matches[mask]
    if surface != "All":
        subset = subset[subset["surface"] == surface]
    if subset.empty:
        return 0
    p1_wins = (subset["winner_name"] == player_1).sum()
    p2_wins = (subset["winner_name"] == player_2).sum()
    return int(p1_wins - p2_wins)


def set_feature(features: dict, name: str, value) -> None:
    if name not in features:
        return
    if value is None:
        return
    try:
        if np.isfinite(value):
            features[name] = float(value)
    except Exception:
        return


def diff_value(a, b):
    if a is None or b is None:
        return None
    if np.isnan(a) or np.isnan(b):
        return None
    return a - b


def _name_key(name: str) -> tuple[str, str]:
    parts = name.replace(".", "").split()
    if not parts:
        return ("", "")
    if len(parts) >= 2 and len(parts[-1]) <= 2:
        last = parts[0]
        initial = parts[-1][0]
    else:
        last = parts[-1]
        initial = parts[0][0]
    return (last.lower(), initial.lower())


def build_player_index(matches: pd.DataFrame) -> dict:
    names = pd.concat([matches["winner_name"], matches["loser_name"]], ignore_index=True)
    counts = names.value_counts(dropna=True)

    index = {}
    for name, count in counts.items():
        if not isinstance(name, str) or not name.strip():
            continue
        key = _name_key(name)
        if key == ("", ""):
            continue
        if key not in index:
            index[key] = name
    return index


def map_surface(surface_code: str | None) -> str:
    if surface_code == "H":
        return "Hard"
    if surface_code == "C":
        return "Clay"
    if surface_code == "G":
        return "Grass"
    return "All"


class PocFeatureBuilder:
    def __init__(self):
        features_df = load_features_df()
        if RESULT_COL not in features_df.columns:
            raise ValueError("Coluna RESULT não encontrada no dataset de features.")

        X_df = features_df.drop(columns=[RESULT_COL])
        self.feature_names = X_df.columns.tolist()
        self.base_features = X_df.median(numeric_only=True).fillna(0.0).to_dict()

        self.matches = load_matches_df()
        self.player_matches = build_player_matches(self.matches)
        self.player_index = build_player_index(self.matches)

    def resolve_player_name(self, api_name: str) -> str | None:
        key = _name_key(api_name)
        return self.player_index.get(key)

    def build_features(self, player_1_api: str, player_2_api: str, best_of: int, surface_code: str | None):
        surface = map_surface(surface_code)
        player_1 = self.resolve_player_name(player_1_api)
        player_2 = self.resolve_player_name(player_2_api)
        
        # Iniciar com os valores base parecidos com a POC
        features = dict(self.base_features)
        
        # Recuperar estatísticas ou instanciar dicionários dummy para não quebrar fluxos subsequentes
        stats_1 = build_player_stats(self.player_matches, player_1, surface) if player_1 else None
        stats_2 = build_player_stats(self.player_matches, player_2, surface) if player_2 else None

        # Se houver os dois na base da API, tentamos sobrescrever as features com a diff calculada na POC
        if stats_1 and stats_2:

            set_feature(features, "AGE_DIFF", diff_value(stats_1.get("age"), stats_2.get("age")))
            set_feature(features, "ATP_RANK_DIFF", diff_value(stats_1.get("rank"), stats_2.get("rank")))
            set_feature(features, "HEIGHT_DIFF", diff_value(stats_1.get("height"), stats_2.get("height")))

            counts_1 = stats_1["windows"][100]["count"]
            counts_2 = stats_2["windows"][100]["count"]
            set_feature(features, "N_GAMES_DIFF", diff_value(counts_1, counts_2))

            h2h = h2h_diff(self.matches, player_1, player_2, surface)
            set_feature(features, "H2H_DIFF", h2h)
            set_feature(features, "H2H_SURFACE_DIFF", h2h)

            metrics_map = {
                "win_rate": "WIN_LAST_{n}_DIFF",
                "ace_rate": "P_ACE_LAST_{n}_DIFF",
                "df_rate": "P_DF_LAST_{n}_DIFF",
                "first_in_rate": "P_1ST_IN_LAST_{n}_DIFF",
                "first_won_rate": "P_1ST_WON_LAST_{n}_DIFF",
                "second_won_rate": "P_2ND_WON_LAST_{n}_DIFF",
                "bp_saved_rate": "P_BP_SAVED_LAST_{n}_DIFF",
                "bp_conv_rate": "P_BP_CONV_LAST_{n}_DIFF",
                "ret_1st_won_rate": "P_RET_1ST_WON_LAST_{n}_DIFF",
                "ret_2nd_won_rate": "P_RET_2ND_WON_LAST_{n}_DIFF",
                "ret_ace_against_rate": "P_RET_ACE_AGAINST_LAST_{n}_DIFF",
                "rpw_rate": "P_RPW_LAST_{n}_DIFF",
                "total_pts_won_rate": "P_TOTAL_PTS_WON_LAST_{n}_DIFF",
                "dominance_ratio": "DOMINANCE_RATIO_LAST_{n}_DIFF",
            }

            for n in [3, 10, 25, 50, 100]:
                w1 = stats_1["windows"][n]
                w2 = stats_2["windows"][n]
                for metric, col_tpl in metrics_map.items():
                    value = diff_value(w1[metric], w2[metric])
                    set_feature(features, col_tpl.format(n=n), value)

        # Isso ocorrerá em todos os casos (seja com stats ou não)
        set_feature(features, "BEST_OF", best_of)
        return features, self.feature_names


@lru_cache(maxsize=1)
def get_poc_feature_builder() -> PocFeatureBuilder:
    return PocFeatureBuilder()
