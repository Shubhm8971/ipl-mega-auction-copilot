import csv
import difflib
import io
import json
import re
from pathlib import Path
import streamlit as st

st.set_page_config(
    page_title="Mega Auction AI (120 Cr)",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# Compact CSS tuned for 350-420px split-screen panes beside playauctiongame.com
st.markdown(
    """
    <style>
        header[data-testid="stHeader"] {
            height: 2.25rem;
            min-height: 2.25rem;
            background: transparent;
        }
        div[data-testid="stDecoration"],
        .stDeployButton {
            display: none !important;
        }
        .block-container {
            max-width: 440px;
            padding-top: 3.1rem;
            padding-bottom: 0.65rem;
            padding-left: 0.75rem;
            padding-right: 0.75rem;
        }
        div[data-testid="stMetric"] {
            padding: 0.25rem 0.45rem;
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 8px;
        }
        div[data-testid="stMetricValue"] {
            font-size: 1.05rem;
        }
        div[data-testid="stMetricLabel"] {
            font-size: 0.7rem;
        }
        hr {
            margin-top: 0.45rem;
            margin-bottom: 0.45rem;
        }
        .stButton > button {
            padding: 0.28rem 0.45rem;
            font-size: 0.82rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

BASE_DIR = Path(__file__).parent
CSV_PATH = BASE_DIR / "players.csv"
STATE_PATH = BASE_DIR / "auction_state.json"
CURRENT_PLAYER_FILE = BASE_DIR / "current_player.json"
SALES_QUEUE_FILE = BASE_DIR / "sales_queue.json"

DEFAULT_TEAMS = [
    "Mumbai",
    "Chennai",
    "Bengaluru",
    "Kolkata",
    "Delhi",
    "Punjab",
    "Rajasthan",
    "Hyderabad",
    "Gujarat",
    "Lucknow",
]
DEFAULT_MY_TEAM = "Mumbai"

TARGETS = {"BAT": 6, "WK": 3, "AR": 7, "BOWL": 9}
SUB_TARGETS = {"OPENER": 2, "MIDDLE": 3, "FINISHER": 2, "PACE": 5, "SPIN": 3, "WK": 2}
XI_BUDGET = 100.00
BENCH_CAP = 2.00
ELITE_THRESHOLD = 8.0


def norm_name(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def match_player_name(query: str, options: list[str], cutoff: float = 0.88) -> str | None:
    q = norm_name(query)
    if not q or not options:
        return None
    norm_map = {norm_name(o): o for o in options}
    if q in norm_map:
        return norm_map[q]
    close = difflib.get_close_matches(q, list(norm_map.keys()), n=1, cutoff=cutoff)
    return norm_map[close[0]] if close else None


@st.cache_data
def load_players(path: Path, mtime: float) -> list[tuple]:
    rows = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append((
                r["Name"].strip(),
                r["Set"].strip(),
                r["Role"].strip(),
                r["SubRole"].strip(),
                int(r["OS"]),
                float(r["BasePrice"]),
                float(r["FairValue"]),
            ))
    return rows


def append_player_to_csv(name, pset, role, subrole, os_flag, base_price, fair_val):
    file_exists = CSV_PATH.exists()
    with CSV_PATH.open("a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["Name", "Set", "Role", "SubRole", "OS", "BasePrice", "FairValue"])
        writer.writerow([name, pset, role, subrole, os_flag, base_price, fair_val])
    load_players.clear()


def new_rival(default_name: str) -> dict:
    return {
        "name": default_name,
        "purse": 120.00,
        "players": 0,
        "os": 0,
        "roles": {"BAT": 0, "BOWL": 0, "AR": 0, "WK": 0},
        "subroles": {"OPENER": 0, "MIDDLE": 0, "FINISHER": 0, "PACE": 0, "SPIN": 0, "WK": 0},
    }


def default_state(my_team: str = DEFAULT_MY_TEAM) -> dict:
    other_teams = [t for t in DEFAULT_TEAMS if t != my_team]
    return {
        "my_team": my_team,
        "purse": 120.00,
        "xi_spent": 0.0,
        "players": 0,
        "os": 0,
        "roles": {"BAT": 0, "BOWL": 0, "AR": 0, "WK": 0},
        "subroles": {"OPENER": 0, "MIDDLE": 0, "FINISHER": 0, "PACE": 0, "SPIN": 0, "WK": 0},
        "sold_names": [],
        "rival_ratios": [],
        "history": [],  # [kind, player_list, price, was_xi, ratio_logged, rival_name]
        "active_rival_names": list(other_teams),
        "rivals": [new_rival(t) for t in other_teams],
    }


def get_rival_by_name(name: str) -> dict | None:
    for rv in st.session_state.rivals:
        if norm_name(rv["name"]) == norm_name(name):
            return rv
    return None


def get_active_rivals() -> list[dict]:
    active_set = {norm_name(n) for n in st.session_state.active_rival_names}
    my_norm = norm_name(st.session_state.my_team)
    return [
        rv for rv in st.session_state.rivals
        if norm_name(rv["name"]) in active_set and norm_name(rv["name"]) != my_norm
    ]


def apply_state_to_session(data: dict):
    my_team = data.get("my_team", DEFAULT_MY_TEAM)
    if my_team not in DEFAULT_TEAMS:
        my_team = DEFAULT_MY_TEAM
    base = default_state(my_team)
    base.update(data)

    st.session_state.my_team = my_team
    st.session_state.purse = float(base["purse"])
    st.session_state.xi_spent = float(base["xi_spent"])
    st.session_state.players = int(base["players"])
    st.session_state.os = int(base["os"])
    st.session_state.roles = {k: int(base["roles"].get(k, 0)) for k in base["roles"]}
    st.session_state.subroles = {k: int(base["subroles"].get(k, 0)) for k in base["subroles"]}
    st.session_state.sold_names = set(base["sold_names"])
    st.session_state.rival_ratios = [float(x) for x in base["rival_ratios"]]
    st.session_state.history = [
        (item[0], tuple(item[1]), float(item[2]), bool(item[3]), bool(item[4]), str(item[5]))
        for item in base["history"]
    ]

    # Ensure all 9 non-user franchises exist in rivals list
    existing = {norm_name(rv["name"]): rv for rv in base.get("rivals", []) if isinstance(rv, dict) and "name" in rv}
    rebuilt_rivals = []
    for t in DEFAULT_TEAMS:
        if t == my_team:
            continue
        rebuilt_rivals.append(existing.get(norm_name(t), new_rival(t)))
    st.session_state.rivals = rebuilt_rivals

    valid_other = [t for t in DEFAULT_TEAMS if t != my_team]
    loaded_active = base.get("active_rival_names")
    if isinstance(loaded_active, list) and loaded_active:
        st.session_state.active_rival_names = [t for t in loaded_active if t in valid_other]
    else:
        st.session_state.active_rival_names = list(valid_other)


def save_state():
    payload = {
        "my_team": st.session_state.my_team,
        "purse": st.session_state.purse,
        "xi_spent": st.session_state.xi_spent,
        "players": st.session_state.players,
        "os": st.session_state.os,
        "roles": st.session_state.roles,
        "subroles": st.session_state.subroles,
        "sold_names": sorted(st.session_state.sold_names),
        "rival_ratios": st.session_state.rival_ratios,
        "history": [
            [k, list(p), pr, was_xi, ratio_logged, rv_name]
            for (k, p, pr, was_xi, ratio_logged, rv_name) in st.session_state.history
        ],
        "active_rival_names": st.session_state.active_rival_names,
        "rivals": st.session_state.rivals,
    }
    tmp_path = STATE_PATH.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp_path.replace(STATE_PATH)


def load_saved_state() -> dict | None:
    if not STATE_PATH.exists():
        return None
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def hard_reset_auction():
    my_team = st.session_state.get("my_team", DEFAULT_MY_TEAM)
    for path in (STATE_PATH, SALES_QUEUE_FILE, CURRENT_PLAYER_FILE):
        if path.exists():
            try:
                path.unlink()
            except OSError:
                pass
    st.session_state.pop("last_live_player", None)
    st.session_state.pop("last_qp_player", None)
    st.session_state.pop("player_pick", None)
    apply_state_to_session(default_state(my_team))
    save_state()


def compute_quota_reserve(remaining_pool: list[tuple], open_slots: int, exclude_role: str | None = None) -> float:
    """Estimate cheapest legal completion cost for the remaining (open_slots - 1) slots."""
    slots_after_current = max(0, open_slots - 1)
    if slots_after_current == 0:
        return 0.0

    role_min = {}
    for role in TARGETS:
        prices = [p[5] for p in remaining_pool if p[2] == role]
        role_min[role] = min(prices) if prices else 0.30

    needed = {
        role: max(0, TARGETS[role] - st.session_state.roles.get(role, 0))
        for role in TARGETS
    }
    if exclude_role and needed.get(exclude_role, 0) > 0:
        needed[exclude_role] -= 1

    assigned = 0
    reserve_cost = 0.0
    for role in ("WK", "BOWL", "AR", "BAT"):
        take = min(needed[role], slots_after_current - assigned)
        reserve_cost += take * role_min[role]
        assigned += take

    if assigned < slots_after_current:
        fallback_min = min((p[5] for p in remaining_pool), default=0.30)
        reserve_cost += (slots_after_current - assigned) * fallback_min

    return round(reserve_cost, 2)


def compute_vorp_tag(player: tuple, remaining_pool: list[tuple]) -> str:
    """Compare player's FairValue against the best remaining alternatives in the same SubRole."""
    name, _, _, subrole, _, _, base_fair = player
    peers = [p for p in remaining_pool if p[3] == subrole and p[0] != name]
    if not peers:
        return f"VORP: Last {subrole} left"
    peers_sorted = sorted(peers, key=lambda x: x[6], reverse=True)
    best_other = peers_sorted[0]
    diff = round(base_fair - best_other[6], 2)
    if diff >= 2.0:
        return f"VORP: Tier-1 / Best {subrole} (+₹{diff:.2f} vs {best_other[0]})"
    if diff >= 0:
        return f"VORP: Top {subrole} (+₹{diff:.2f} vs {best_other[0]})"
    return f"VORP: Marginal — wait for {best_other[0]} (₹{best_other[6]:.2f} fair)"


def compute_set_holdback(remaining_pool: list[tuple], in_xi_phase: bool) -> float:
    """Reserve a slice of XI_BUDGET while MARQUEE/M1 supply is still active."""
    if not in_xi_phase:
        return 0.0
    marquee_left = sum(
        1 for p in remaining_pool if p[1] in ("MARQUEE", "M1") and p[6] >= ELITE_THRESHOLD
    )
    if marquee_left >= 12:
        return 8.0
    if marquee_left >= 6:
        return 4.0
    if marquee_left >= 2:
        return 2.0
    return 0.0


def build_squad_csv(won_buys: list[tuple]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Name", "Set", "Role", "SubRole", "OS", "Slot", "PriceCr", "FairValueCr"])
    for _, p, pr, was_xi, _, _ in won_buys:
        writer.writerow([
            p[0], p[1], p[2], p[3], "OS" if p[4] else "IND",
            "XI" if was_xi else "BENCH", f"{pr:.2f}", f"{p[6]:.2f}"
        ])
    return buf.getvalue()


def build_summary_json(won_buys: list[tuple], score: int, grade: str, notes: list[str], role_spend: dict) -> str:
    payload = {
        "my_team": st.session_state.my_team,
        "purse_left": st.session_state.purse,
        "total_spent": round(120.00 - st.session_state.purse, 2),
        "xi_spent": st.session_state.xi_spent,
        "squad_count": st.session_state.players,
        "os_count": st.session_state.os,
        "scorecard": {"grade": grade, "score": score, "notes": notes},
        "role_spend": role_spend,
        "rivals": get_active_rivals(),
        "won_squad": [
            {"name": p[0], "role": p[2], "subrole": p[3], "os": bool(p[4]), "slot": "XI" if was_xi else "BENCH", "price": pr}
            for _, p, pr, was_xi, _, _ in won_buys
        ],
    }
    return json.dumps(payload, indent=2)


def compute_squad_scorecard(won_buys: list[tuple]) -> tuple[int, str, list[str], dict]:
    role_spend = {"BAT": 0.0, "WK": 0.0, "AR": 0.0, "BOWL": 0.0}
    for _, p, pr, _, _, _ in won_buys:
        role_spend[p[2]] = round(role_spend.get(p[2], 0.0) + pr, 2)

    sr = st.session_state.subroles
    r = st.session_state.roles
    os_cnt = st.session_state.os
    total_cnt = st.session_state.players

    score = 50
    notes = []

    if r["WK"] >= 1:
        score += 10
    else:
        notes.append("No wicketkeeper locked")

    if sr["PACE"] >= 3:
        score += 12
    elif total_cnt >= 11:
        notes.append(f"Missing {3 - sr['PACE']} pace/death bowler(s)")

    if sr["SPIN"] >= 2:
        score += 10
        notes.append("Strong spin depth")
    elif total_cnt >= 11:
        notes.append(f"Missing {2 - sr['SPIN']} spin option(s)")

    if sr["FINISHER"] >= 1 or r["AR"] >= 3:
        score += 8
    elif total_cnt >= 11:
        notes.append("Thin finishing/all-rounder core")

    if os_cnt <= 8:
        score += 10
    else:
        notes.append("Over OS quota")

    if total_cnt >= 11 and os_cnt < 4:
        notes.append("Under-using overseas slots")

    score = max(0, min(100, score))
    if score >= 88:
        grade = "A+"
    elif score >= 78:
        grade = "A"
    elif score >= 65:
        grade = "B"
    else:
        grade = "C"

    if not notes:
        notes.append("Balanced core template")

    return score, grade, notes, role_spend


csv_mtime = CSV_PATH.stat().st_mtime if CSV_PATH.exists() else 0.0
INITIAL_PLAYERS = load_players(CSV_PATH, csv_mtime)
if not INITIAL_PLAYERS:
    st.error("`players.csv` not found in this folder. Create `players.csv` next to `app.py` and refresh.")
    st.stop()

if "auction_loaded" not in st.session_state:
    saved = load_saved_state()
    apply_state_to_session(saved if saved else default_state(DEFAULT_MY_TEAM))
    st.session_state.auction_loaded = True
    if not STATE_PATH.exists():
        save_state()

# Sidebar: Save controls, My Team switcher & Active Rivals toggle
with st.sidebar:
    st.header("Save & Teams")
    save_status = "Saved" if STATE_PATH.exists() else "New"
    st.caption(f"Disk state: **{save_status}** (`auction_state.json`)")

    s_col1, s_col2 = st.columns(2)
    if s_col1.button("Resume Last", use_container_width=True):
        saved = load_saved_state()
        if saved:
            apply_state_to_session(saved)
            st.rerun()
        else:
            st.warning("No save file found.")
    if s_col2.button("Hard Reset", use_container_width=True):
        hard_reset_auction()
        st.rerun()

    st.divider()
    selected_my_team = st.selectbox(
        "My Team (default: Mumbai)",
        options=DEFAULT_TEAMS,
        index=DEFAULT_TEAMS.index(st.session_state.my_team) if st.session_state.my_team in DEFAULT_TEAMS else 0,
    )
    if selected_my_team != st.session_state.my_team:
        old_my = st.session_state.my_team
        st.session_state.my_team = selected_my_team
        # Swap franchise pools so old_my becomes a rival and selected_my_team leaves rivals
        other_teams = [t for t in DEFAULT_TEAMS if t != selected_my_team]
        existing = {norm_name(rv["name"]): rv for rv in st.session_state.rivals}
        if norm_name(old_my) not in existing:
            existing[norm_name(old_my)] = new_rival(old_my)
        st.session_state.rivals = [existing.get(norm_name(t), new_rival(t)) for t in other_teams]
        st.session_state.active_rival_names = [t for t in st.session_state.active_rival_names if t in other_teams]
        if not st.session_state.active_rival_names:
            st.session_state.active_rival_names = list(other_teams)
        save_state()
        st.rerun()

    possible_rivals = [t for t in DEFAULT_TEAMS if t != st.session_state.my_team]
    selected_active = st.multiselect(
        "Active Rivals in Room",
        options=possible_rivals,
        default=[t for t in st.session_state.active_rival_names if t in possible_rivals],
    )
    if selected_active != st.session_state.active_rival_names:
        st.session_state.active_rival_names = selected_active
        save_state()

    active_rivals = get_active_rivals()
    st.divider()
    st.subheader(f"Rival Purses ({len(active_rivals)})")
    for rv in active_rivals:
        open_r = max(0, 25 - rv["players"])
        r_hard_cap = max(0.0, round(rv["purse"] - max(0, open_r - 1) * 0.30, 2))
        st.markdown(
            f"**{rv['name']}**: ₹{rv['purse']:.2f} Cr  \n"
            f"`{rv['players']}/25` · OS `{rv['os']}/8` · Cap ₹{r_hard_cap:.1f} Cr  \n"
            f"WK:`{rv['roles']['WK']}` PACE:`{rv['subroles']['PACE']}` SPIN:`{rv['subroles']['SPIN']}`"
        )


def scarcity_multiplier(role: str, base_fair: float) -> tuple[float, int, int]:
    role_pool = [p for p in INITIAL_PLAYERS if p[2] == role and p[6] >= ELITE_THRESHOLD]
    elite_total = len(role_pool)
    if elite_total == 0 or base_fair < 4.0:
        return 1.0, 0, 0
    elite_left = sum(1 for p in role_pool if p[0] not in st.session_state.sold_names)
    depleted_ratio = 1.0 - (elite_left / elite_total)
    return round(1.0 + (0.35 * depleted_ratio), 2), elite_left, elite_total


def get_inflation_state() -> tuple[float, float, str]:
    ratios = st.session_state.rival_ratios
    if len(ratios) < 3:
        return 1.0, 1.0, f"INIT ({len(ratios)}/3)"
    avg_ratio = sum(ratios) / len(ratios)
    if avg_ratio > 1.20:
        return avg_ratio, max(0.85, round(1.0 / min(avg_ratio, 1.35), 2)), f"🔥 Hot ({avg_ratio:.2f}x)"
    elif avg_ratio < 0.95:
        return avg_ratio, min(1.12, round(1.0 + (0.95 - avg_ratio) * 0.5, 2)), f"❄️ Cheap ({avg_ratio:.2f}x)"
    return avg_ratio, 1.0, f"⚖️ Fair ({avg_ratio:.2f}x)"


st.markdown(f"### ⚡ Mega Auction AI · {st.session_state.my_team}")

remaining_pool = [p for p in INITIAL_PLAYERS if p[0] not in st.session_state.sold_names]
open_slots = max(0, 25 - st.session_state.players)
quota_reserve = compute_quota_reserve(remaining_pool, open_slots)
hard_cap = max(0.0, round(st.session_state.purse - quota_reserve, 2))

in_xi_phase = st.session_state.players < 11
xi_slots_left = max(0, 11 - st.session_state.players)
xi_reserve = max(0, xi_slots_left - 1) * 2.00
set_holdback = compute_set_holdback(remaining_pool, in_xi_phase)
xi_cap = max(0.0, round(XI_BUDGET - st.session_state.xi_spent - xi_reserve - set_holdback, 2))

avg_ratio, inflation_factor, inflation_label = get_inflation_state()

# Crisp 2x2 KPI Grid
row1_a, row1_b = st.columns(2)
row1_a.metric("Purse Left", f"₹{st.session_state.purse:.2f} Cr")
row1_b.metric("Squad / OS", f"{st.session_state.players}/25 · {st.session_state.os}/8 OS")

row2_a, row2_b = st.columns(2)
phase_cap_txt = f"{'XI' if in_xi_phase else 'BENCH'} · ₹{hard_cap:.1f}"
if set_holdback > 0:
    phase_cap_txt += f" (H:{set_holdback:.0f})"
row2_a.metric("Phase / Cap", phase_cap_txt)
row2_b.metric("Market", inflation_label)

r = st.session_state.roles
sr = st.session_state.subroles
st.caption(
    f"Reserve ₹{quota_reserve:.2f} Cr · BAT {r['BAT']}/{TARGETS['BAT']} · WK {r['WK']}/{TARGETS['WK']} · "
    f"AR {r['AR']}/{TARGETS['AR']} · BOWL {r['BOWL']}/{TARGETS['BOWL']}  |  "
    f"OPN {sr['OPENER']}/{SUB_TARGETS['OPENER']} · MID {sr['MIDDLE']}/{SUB_TARGETS['MIDDLE']} · "
    f"FIN {sr['FINISHER']}/{SUB_TARGETS['FINISHER']} · PACE {sr['PACE']}/{SUB_TARGETS['PACE']} · "
    f"SPIN {sr['SPIN']}/{SUB_TARGETS['SPIN']}"
)

names = [p[0] for p in remaining_pool]


@st.fragment(run_every="1s")
def sync_live_player():
    changed = False

    # Refresh pool if ai_lookup.py appended a new row to players.csv
    latest_mtime = CSV_PATH.stat().st_mtime if CSV_PATH.exists() else 0.0
    if latest_mtime != csv_mtime:
        st.rerun(scope="app")

    # 1. Drain auto-logged SOLD / UNSOLD events from sales_queue.json (strict matching)
    if SALES_QUEUE_FILE.exists():
        try:
            events = json.loads(SALES_QUEUE_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            events = []

        if events:
            SALES_QUEUE_FILE.write_text("[]", encoding="utf-8")
            my_team_norm = norm_name(st.session_state.my_team)
            for ev in events:
                ev_name = str(ev.get("name", "")).strip()
                current_names = [p[0] for p in INITIAL_PLAYERS if p[0] not in st.session_state.sold_names]
                matched_sale = match_player_name(ev_name, current_names, cutoff=0.95)
                if not matched_sale:
                    continue
                p = next(x for x in INITIAL_PLAYERS if x[0] == matched_sale)
                price = float(ev.get("price", 0.0))
                winner = str(ev.get("winner", "")).strip()
                winner_norm = norm_name(winner)
                status = str(ev.get("status", "SOLD")).upper()

                if status == "UNSOLD":
                    st.session_state.sold_names.add(p[0])
                    st.session_state.history.append(("UNSOLD", p, 0.0, False, False, ""))
                    changed = True
                elif winner_norm and (my_team_norm in winner_norm or winner_norm in my_team_norm):
                    was_xi = st.session_state.players < 11
                    st.session_state.purse = round(st.session_state.purse - price, 2)
                    if was_xi:
                        st.session_state.xi_spent = round(st.session_state.xi_spent + price, 2)
                    st.session_state.players += 1
                    if p[4]:
                        st.session_state.os += 1
                    st.session_state.roles[p[2]] += 1
                    st.session_state.subroles[p[3]] += 1
                    st.session_state.sold_names.add(p[0])
                    st.session_state.history.append(("WON", p, price, was_xi, False, st.session_state.my_team))
                    changed = True
                else:
                    matched_rv = None
                    for rv in st.session_state.rivals:
                        rn = norm_name(rv["name"])
                        if rn and winner_norm and (rn in winner_norm or winner_norm in rn):
                            matched_rv = rv
                            break
                    if matched_rv is None:
                        active_list = get_active_rivals()
                        matched_rv = active_list[0] if active_list else st.session_state.rivals[0]

                    matched_rv["purse"] = round(matched_rv["purse"] - price, 2)
                    matched_rv["players"] += 1
                    if p[4]:
                        matched_rv["os"] += 1
                    matched_rv["roles"][p[2]] += 1
                    matched_rv["subroles"][p[3]] += 1
                    ratio_logged = False
                    if price > 0 and p[6] > 0:
                        st.session_state.rival_ratios.append(price / p[6])
                        ratio_logged = True
                    st.session_state.sold_names.add(p[0])
                    st.session_state.history.append(("RIVAL", p, price, False, ratio_logged, matched_rv["name"]))
                    changed = True
            if changed:
                save_state()

    # 2. Sync active player card
    if CURRENT_PLAYER_FILE.exists():
        try:
            data = json.loads(CURRENT_PLAYER_FILE.read_text(encoding="utf-8"))
            live_name = str(data.get("name", "")).strip()
        except (json.JSONDecodeError, OSError):
            live_name = ""
        if live_name:
            current_names = [p[0] for p in INITIAL_PLAYERS if p[0] not in st.session_state.sold_names]
            matched = match_player_name(live_name, current_names, cutoff=0.88)
            if matched and st.session_state.get("last_live_player") != matched:
                st.session_state["player_pick"] = matched
                st.session_state["last_live_player"] = matched
                changed = True

    if changed:
        st.rerun(scope="app")


sync_live_player()

# Bridge status readout so missing CSV players are obvious
live_raw = ""
if CURRENT_PLAYER_FILE.exists():
    try:
        live_raw = str(json.loads(CURRENT_PLAYER_FILE.read_text(encoding="utf-8")).get("name", "")).strip()
    except (json.JSONDecodeError, OSError):
        live_raw = ""
if live_raw:
    in_pool = match_player_name(live_raw, names, cutoff=0.88) is not None
    st.caption(f"Bridge card: **{live_raw}**" + ("" if in_pool else " *(AI lookup pending / not in CSV)*"))

qp_player = st.query_params.get("player", "")
matched_qp = match_player_name(qp_player, names, cutoff=0.88)
if matched_qp and st.session_state.get("last_qp_player") != matched_qp:
    st.session_state["player_pick"] = matched_qp
    st.session_state["last_qp_player"] = matched_qp

pick = st.selectbox(
    "Player (type 2–3 letters):",
    options=names,
    key="player_pick",
    index=(
        names.index(st.session_state["player_pick"])
        if st.session_state.get("player_pick") in names
        else None
    ),
    placeholder="e.g. haz, bum, sha, koh...",
    label_visibility="collapsed",
)

max_bid = 0.0
player = None

if pick:
    player = next(p for p in remaining_pool if p[0] == pick)
    name, pset, role, subrole, is_os, base_price, base_fair = player
    have_role = st.session_state.roles.get(role, 0)
    need_role = TARGETS.get(role, 6) - have_role
    have_sub = st.session_state.subroles.get(subrole, 0)
    need_sub = SUB_TARGETS.get(subrole, 2) - have_sub

    player_reserve = compute_quota_reserve(remaining_pool, open_slots, exclude_role=role)
    player_hard_cap = max(0.0, round(st.session_state.purse - player_reserve, 2))
    scarcity_mult, elite_left, elite_total = scarcity_multiplier(role, base_fair)
    vorp_tag = compute_vorp_tag(player, remaining_pool)

    if open_slots == 0:
        st.error("PASS — Squad Full (25/25)")
    elif is_os and st.session_state.os >= 8:
        st.error(f"PASS — OS Full (8/8) · {name}")
    elif need_role <= 0:
        st.warning(f"PASS — {role} full ({have_role}/{TARGETS[role]}).")
    elif in_xi_phase and need_sub <= 0:
        st.warning(f"PASS — {subrole} full ({have_sub}/{SUB_TARGETS[subrole]}).")
    else:
        role_fit = 1.05 if need_role >= 3 else 0.95
        adj_fair = round(max(base_price, base_fair * role_fit * scarcity_mult * inflation_factor), 2)

        if in_xi_phase:
            max_bid = round(min(player_hard_cap, xi_cap, adj_fair), 2)
            cap_label = f"XI ₹{xi_cap:.1f}"
        else:
            max_bid = round(min(player_hard_cap, BENCH_CAP, adj_fair), 2)
            cap_label = f"Bench ₹{BENCH_CAP:.1f}"

        if max_bid < base_price:
            st.error(f"PASS — Base ₹{base_price:.2f} > {cap_label}")
            max_bid = 0.0
        else:
            st.success(f"**MAX BID: ₹{max_bid:.2f} Cr**")
            margin = round(adj_fair - max_bid, 2)
            if margin > 0.25:
                margin_txt = f"Steal zone (+₹{margin:.2f} vs fair)"
            elif margin < -0.25:
                margin_txt = f"Cap-trimmed (₹{margin:.2f} vs fair — stop early)"
            else:
                margin_txt = "At fair ceiling"

            scarcity_txt = (
                f" · {scarcity_mult:.2f}x ({elite_left}/{elite_total} elite)"
                if elite_total > 0 and base_fair >= 4.0
                else ""
            )
            st.caption(
                f"{pset} · {role}/{subrole} · {'OS' if is_os else 'IND'} · "
                f"Base ₹{base_price:.2f} · Fair ₹{adj_fair:.2f} · {cap_label}{scarcity_txt}"
            )
            st.caption(f"🎯 {vorp_tag} · **{margin_txt}**")

    active_rivals = get_active_rivals()
    trap_signals = []
    outgunned = []
    for rv in active_rivals:
        rv_open = max(0, 25 - rv["players"])
        rv_cap = max(0.0, rv["purse"] - max(0, rv_open - 1) * 0.30)
        can_buy_os = (not is_os) or (rv["os"] < 8)
        if rv_open > 0 and can_buy_os:
            if max_bid > 0 and rv_cap < max_bid:
                outgunned.append(f"{rv['name']} (₹{rv_cap:.1f})")
            reasons = []
            if role == "WK" and rv["roles"]["WK"] == 0 and rv["players"] < 11:
                reasons.append("needs WK")
            if subrole in ("PACE", "SPIN") and rv["subroles"][subrole] < 2 and rv["players"] < 11:
                reasons.append(f"low {subrole}")
            if is_os and rv["os"] < 8 and rv["purse"] >= 20.0:
                reasons.append(f"open OS ({rv['os']}/8)")
            if reasons and rv["purse"] >= 15.0:
                trap_signals.append(f"{rv['name']}: {', '.join(reasons)} (₹{rv['purse']:.0f} Cr)")

    if trap_signals:
        st.warning(f"⚠️ Trap/Rival Signal: {' | '.join(trap_signals)}")
    if outgunned:
        st.info(f"🛡️ Outgunned: {', '.join(outgunned)}")

    rival_names = [rv["name"] for rv in active_rivals] or [rv["name"] for rv in st.session_state.rivals]
    p_col, rv_col = st.columns([1.15, 1.0])
    price = p_col.number_input("Price (Cr)", min_value=0.0, value=float(max_bid), step=0.25)
    selected_rv_name = rv_col.selectbox("Rival", options=rival_names)

    b1, b2, b3 = st.columns(3)
    if b1.button("I WON", use_container_width=True, type="primary"):
        if price <= st.session_state.purse and open_slots > 0 and (not is_os or st.session_state.os < 8):
            was_xi = st.session_state.players < 11
            st.session_state.purse = round(st.session_state.purse - price, 2)
            if was_xi:
                st.session_state.xi_spent = round(st.session_state.xi_spent + price, 2)
            st.session_state.players += 1
            if is_os:
                st.session_state.os += 1
            st.session_state.roles[role] += 1
            st.session_state.subroles[subrole] += 1
            st.session_state.sold_names.add(name)
            st.session_state.history.append(("WON", player, price, was_xi, False, st.session_state.my_team))
            save_state()
            st.rerun()

    if b2.button("RIVAL", use_container_width=True):
        rv = get_rival_by_name(selected_rv_name)
        if rv and price <= rv["purse"] and rv["players"] < 25 and (not is_os or rv["os"] < 8):
            rv["purse"] = round(rv["purse"] - price, 2)
            rv["players"] += 1
            if is_os:
                rv["os"] += 1
            rv["roles"][role] += 1
            rv["subroles"][subrole] += 1
            ratio_logged = False
            if price > 0 and base_fair > 0:
                st.session_state.rival_ratios.append(price / base_fair)
                ratio_logged = True
            st.session_state.sold_names.add(name)
            st.session_state.history.append(("RIVAL", player, price, False, ratio_logged, rv["name"]))
            save_state()
            st.rerun()
        else:
            st.error(f"{selected_rv_name} cannot afford / quota full.")

    if b3.button("UNSOLD", use_container_width=True):
        st.session_state.sold_names.add(name)
        st.session_state.history.append(("UNSOLD", player, 0.0, False, False, ""))
        save_state()
        st.rerun()

st.divider()

# Live Squad Scorecard + Post-Auction Export + Quick Reset (compact expander)
won_buys = [h for h in st.session_state.history if h[0] == "WON"]
score, grade, notes, role_spend = compute_squad_scorecard(won_buys)
score_label = f"📋 Squad Scorecard · Grade {grade} ({score}/100)" if st.session_state.players > 0 else "📋 Squad Scorecard · Drafting"
with st.expander(score_label, expanded=False):
    total_spent = round(120.00 - st.session_state.purse, 2)
    st.caption(
        f"Spent **₹{total_spent:.2f} Cr** (XI ₹{st.session_state.xi_spent:.2f} · "
        f"Bench ₹{max(0.0, round(total_spent - st.session_state.xi_spent, 2)):.2f}) · OS **{st.session_state.os}/8**"
    )
    st.caption(
        f"Role Spend — BAT ₹{role_spend['BAT']:.1f} · WK ₹{role_spend['WK']:.1f} · "
        f"AR ₹{role_spend['AR']:.1f} · BOWL ₹{role_spend['BOWL']:.1f}"
    )
    st.write("Gaps: " + " · ".join(notes))

    xi_list = [h for h in won_buys if h[3]]
    bench_list = [h for h in won_buys if not h[3]]
    if xi_list:
        st.markdown("**Projected XI**")
        for _, p, pr, _, _, _ in xi_list:
            st.caption(f"• {p[0]} ({p[2]}/{p[3]}{'/OS' if p[4] else ''}) — ₹{pr:.2f} Cr")
    if bench_list:
        st.markdown("**Bench**")
        for _, p, pr, _, _, _ in bench_list:
            st.caption(f"• {p[0]} ({p[2]}/{p[3]}{'/OS' if p[4] else ''}) — ₹{pr:.2f} Cr")

    if won_buys:
        exp_c1, exp_c2 = st.columns(2)
        team_slug = st.session_state.my_team.lower()
        exp_c1.download_button(
            "Export CSV",
            data=build_squad_csv(won_buys),
            file_name=f"{team_slug}_auction_squad.csv",
            mime="text/csv",
            use_container_width=True,
        )
        exp_c2.download_button(
            "Export JSON",
            data=build_summary_json(won_buys, score, grade, notes, role_spend),
            file_name=f"{team_slug}_auction_summary.json",
            mime="application/json",
            use_container_width=True,
        )

    ctl1, ctl2 = st.columns(2)
    if ctl1.button("Resume Last", use_container_width=True, key="exp_resume"):
        saved = load_saved_state()
        if saved:
            apply_state_to_session(saved)
            st.rerun()
    if ctl2.button("Hard Reset", use_container_width=True, key="exp_reset"):
        hard_reset_auction()
        st.rerun()

with st.expander("➕ Quick-Add Player to CSV"):
    qa1, qa2, qa3 = st.columns([2, 1, 1])
    new_name = qa1.text_input("Name")
    new_set = qa2.text_input("Set", value="S4")
    new_os = qa3.selectbox("Type", options=[("IND", 0), ("OS", 1)], format_func=lambda x: x[0])[1]
    qb1, qb2 = st.columns(2)
    new_role = qb1.selectbox("Role", options=["BAT", "BOWL", "AR", "WK"])
    new_sub = qb2.selectbox("SubRole", options=["OPENER", "MIDDLE", "FINISHER", "PACE", "SPIN", "WK"])
    qc1, qc2 = st.columns(2)
    new_base = qc1.number_input("Base", min_value=0.2, value=0.30, step=0.10)
    new_fair = qc2.number_input("Fair", min_value=0.2, value=0.50, step=0.25)
    if st.button("Save to CSV", use_container_width=True):
        if new_name.strip():
            append_player_to_csv(new_name.strip(), new_set.strip(), new_role, new_sub, new_os, new_base, new_fair)
            st.success(f"Added {new_name}")
            st.rerun()

if st.session_state.history:
    st.divider()
    for kind, p, pr, was_xi, _, rv_name in reversed(st.session_state.history[-6:]):
        if kind == "WON":
            slot_tag = "XI" if was_xi else "BENCH"
            tag, price_txt = f"🟢 {st.session_state.my_team}", f" [{slot_tag}] ₹{pr:.2f}"
        elif kind == "RIVAL":
            tag, price_txt = f"🔴 {rv_name}", f" ₹{pr:.2f}"
        else:
            tag, price_txt = "⚪ UNSOLD", ""
        st.caption(f"{tag} **{p[0]}** ({p[2]}){price_txt}")

    if st.button("Undo Last", use_container_width=True):
        kind, p, pr, was_xi, ratio_logged, rv_name = st.session_state.history.pop()
        st.session_state.sold_names.discard(p[0])
        if kind == "WON":
            st.session_state.purse = round(st.session_state.purse + pr, 2)
            if was_xi:
                st.session_state.xi_spent = round(st.session_state.xi_spent - pr, 2)
            st.session_state.players -= 1
            if p[4]:
                st.session_state.os -= 1
            st.session_state.roles[p[2]] -= 1
            st.session_state.subroles[p[3]] -= 1
        elif kind == "RIVAL":
            rv = get_rival_by_name(rv_name)
            if rv:
                rv["purse"] = round(rv["purse"] + pr, 2)
                rv["players"] -= 1
                if p[4]:
                    rv["os"] -= 1
                rv["roles"][p[2]] -= 1
                rv["subroles"][p[3]] -= 1
            if ratio_logged and st.session_state.rival_ratios:
                st.session_state.rival_ratios.pop()
        save_state()
        st.rerun()