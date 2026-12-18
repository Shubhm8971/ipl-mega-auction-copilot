# IPL Mega Auction AI Co-Pilot

Local split-screen Streamlit co-pilot for live IPL mega auctions (120 Cr purse, 25 squad cap, 8 OS cap) with quota-aware reserves, VORP/tier-drop tags, set-aware holdbacks, dynamic scarcity, market inflation tracking, per-rival purse/quota tracking, a squad scorecard, CSV/JSON exports, and an optional local auto-sync bridge.

## Project Structure
- app.py - Compact split-screen Streamlit co-pilot (350-420px friendly)
- bridge.py - Optional local HTTP listener (127.0.0.1:8765) for zero-reload Tampermonkey player sync
- players.csv - Player pool (Name,Set,Role,SubRole,OS,BasePrice,FairValue)
- .streamlit/config.toml - Hides deploy toolbar clutter in viewer mode

## Run Locally (Two Terminals)
Terminal 1: python bridge.py
Terminal 2: python -m streamlit run app.py

## Notes
- Local bridge (bridge.py + Tampermonkey) is for local split-screen rooms only; Streamlit Community Cloud works in manual/demo mode.
- auction_state.json and current_player.json are ignored by .gitignore.
