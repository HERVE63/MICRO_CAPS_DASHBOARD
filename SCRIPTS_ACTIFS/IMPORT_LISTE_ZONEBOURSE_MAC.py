#!/usr/bin/env python3
"""Archive local du presse-papiers Mac, sans publication ni arbitrage."""
import csv
import re
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

def main():
    raw = subprocess.check_output(["pbpaste"]).decode("utf-8")
    if "Liste 1 MICRO CAPS" not in raw:
        raise SystemExit("Copier d'abord la page Liste 1 MICRO CAPS.")
    section = raw.split("Dernières actualités", 1)[0]
    pattern = re.compile(r"^Action (.+)\n([\d.,]+)\s*(CAD|USD|EUR|GBP|GBX|SEK)\s*\n([^\n]+)\n([^\n]+)\n(\d{2}:\d{2}:\d{2} \d{2}/\d{2}/\d{4})\s*\n([^\n]+)\n([^\n]+)", re.M)
    rows = pattern.findall(section)
    if len(rows) != 40 or len({r[0] for r in rows}) != 40:
        raise SystemExit(f"Capture refusee : {len(rows)} lignes reconnues, 40 distinctes requises.")
    dest = Path.home() / "MICRO_CAPS" / "captures_manuelles"
    dest.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(ZoneInfo("Europe/Paris")).strftime("%Y%m%d_%H%M%S_%f")
    (dest / (stamp + ".txt")).write_text(raw, encoding="utf-8")
    with (dest / (stamp + ".csv")).open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["societe","cours_indicatif","unite","variation_1m","variation_5j","date_cotation","variation_3m","volume_et_variation_jour_bruts","statut"])
        writer.writerows([*r, "INDICATIF_NON_VALIDE"] for r in rows)
    print(f"40 lignes archivees dans {dest}. Aucun arbitrage ni envoi GitHub.")

if __name__ == "__main__":
    main()
