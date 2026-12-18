import csv
import os
import threading
from pathlib import Path
from typing import Literal
from google import genai
from pydantic import BaseModel, Field

CSV_PATH = Path(__file__).parent / "players.csv"
_csv_lock = threading.Lock()


class PlayerProfile(BaseModel):
    role: Literal["BAT", "BOWL", "AR", "WK"]
    subrole: Literal["OPENER", "MIDDLE", "FINISHER", "PACE", "SPIN", "WK"]
    os_flag: Literal[0, 1] = Field(description="1 if overseas, 0 if Indian")
    fair_value: float = Field(description="Estimated IPL mega auction fair value in Cr (0.30 to 25.0)")


def player_exists_in_csv(name: str) -> bool:
    if not CSV_PATH.exists():
        return False
    target = name.strip().lower()
    with _csv_lock:
        with CSV_PATH.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("Name", "").strip().lower() == target:
                    return True
    return False


def lookup_and_cache_player(
    name: str,
    card_role: str = "",
    card_is_os: int = 0,
    base_price: float = 0.30,
) -> tuple | None:
    if not name or player_exists_in_csv(name):
        return None

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print(f"[AI] Skipped {name}: GEMINI_API_KEY not set")
        return None

    client = genai.Client(api_key=api_key)
    prompt = (
        f"Classify this IPL auction player for a 120 Cr mega auction.\n"
        f"Name: {name}\n"
        f"On-screen role hint: {card_role or 'Unknown'}\n"
        f"On-screen OS flag (1=OS, 0=IND): {card_is_os}\n"
        f"Base price (Cr): {base_price}\n"
        f"If the player is uncapped or lesser-known, keep fair_value close to {base_price} to 1.0 Cr."
    )

    try:
        resp = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": PlayerProfile,
            },
        )
        prof = PlayerProfile.model_validate_json(resp.text)
        fair = max(base_price, round(prof.fair_value, 2))
        row = (name.strip(), "AUTO", prof.role, prof.subrole, prof.os_flag, base_price, fair)

        with _csv_lock:
            file_exists = CSV_PATH.exists()
            with CSV_PATH.open("a", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                if not file_exists:
                    writer.writerow(["Name", "Set", "Role", "SubRole", "OS", "BasePrice", "FairValue"])
                writer.writerow(row)
        print(f"[AI] Added {name} -> {prof.role}/{prof.subrole}, Fair={fair} Cr")
        return row
    except Exception as e:
        print(f"[AI] Lookup failed for {name}: {e}")
        return None
