"""
Fusionne les donnees OFFICIELLES (Capcom, via SF6-GIFMaker) dans le jeu de
donnees FDA (data/json/all_fighters.json).

Modele = ENRICH (non destructif) : on garde la liste de coups FDA telle quelle,
et pour chaque coup qui matche un coup officiel (jointure par "bridge" de noms),
on remplace damage / guard / cancel par les valeurs OFFICIELLES et on pointe
gif_path sur le nouveau GIF (gifs/<char>/<slug>.gif) s'il existe, sinon on garde
l'ancien. La frame data (startup/active/recovery/on_hit/on_block/total_frames)
et tout le reste sont PRESERVES. Les coups non matches restent inchanges.

Usage :
  python merge_official.py --dry     # rapport de couverture, n'ecrit rien
  python merge_official.py --write    # ecrit all_fighters.json + un log
"""
import argparse
import json
import re
from pathlib import Path

ROOT      = Path(__file__).resolve().parent.parent.parent          # .../FDA
FDA_FILE  = ROOT / "data" / "json" / "all_fighters.json"
OFF_DIR   = ROOT.parent / "SF6-GIFMaker" / "data"                  # ../SF6-GIFMaker/data
GIF_DIR   = OFF_DIR / "gifs"                                       # ../SF6-GIFMaker/data/gifs/<char>/<slug>.gif
LOG_FILE  = ROOT / "data" / "json" / "merge_official.log.txt"


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


# Une parenthese FDA est une NOTATION D'INPUT (pas un nom propre) si elle contient
# une direction, un connecteur (+ > ,) — alors le nom propre est AVANT la parenthese.
INPUT_RE       = re.compile(r"\b(forward|back|down|up|neutral|crouching|standing|jump|air)\b|[+>,]", re.I)
STRENGTH_PAREN = re.compile(r"^(light|medium|heavy)\s+(punch|kick)$", re.I)


def _strength_from_paren(pl: str):
    if "light" in pl:  return "l"
    if "medium" in pl: return "m"
    if "heavy" in pl:  return "h"
    return None


def parse_official(name: str):
    """(base, strength, denjin, level) depuis un nom officiel Capcom."""
    s = (name or "").strip()
    # prefixes conditionnels
    s = re.sub(r"^\((?:perfect timing|failed version)\)\s*", "", s, flags=re.I)
    s = re.sub(r"^\[(?:boosted|failed version)\]\s*", "", s, flags=re.I)
    denjin = False
    m = re.match(r"^\[denjin charge\]\s*", s, re.I)
    if m:
        denjin = True
        s = s[m.end():]
    level = None
    sm = re.match(r"^(SA[123]|CA)\s+", s, re.I)
    if sm:
        tag = sm.group(1).lower()
        s = s[sm.end():]
        level = {"sa1": "1", "sa2": "2", "sa3": "3", "ca": "ca"}[tag]
    lm = re.search(r"[（(]\s*lv\s*([123])\s*[)）]", s, re.I)   # （Lv2） ou (Lv2)
    if lm:
        level = lm.group(1)
        s = s[:lm.start()] + s[lm.end():]
    # numero de hit en suffixe : (2) / （3） / "Cross1"
    s = re.sub(r"\s*[（(]\s*\d+\s*[)）]\s*$", "", s).strip()
    s = re.sub(r"\s*\d+$", "", s).strip()
    stm = re.match(r"^(OD|L|M|H)\s+", s)
    strength = None
    if stm:
        strength = stm.group(1).lower()
        s = s[stm.end():]
    base = norm(s).replace("jumping", "jump")
    return base, strength, denjin, level


def parse_fda(name: str):
    """(base, strength, denjin, level) depuis un move_name FDA (style UFD)."""
    s = (name or "").strip()
    s = re.sub(r"\s*\[[^\]]*\]\s*$", "", s).strip()          # crochet de contexte en fin
    parens = re.findall(r"\(([^()]*)\)", s)
    pretext = re.sub(r"\s*\([^()]*\)\s*$", "", s).strip()    # texte avant la parenthese finale
    strength = level = None
    denjin = False
    name_override = None
    for p in parens:
        pl = p.strip().lower()
        if "denjin" in pl:
            denjin = True
            if "overdrive" in pl:
                strength = "od"
        elif STRENGTH_PAREN.match(pl):
            strength = _strength_from_paren(pl)
        elif pl == "overdrive":
            strength = "od"
        elif "level" in pl:
            lm = re.search(r"level\s*([123])", pl)
            level = lm.group(1) if lm else None
        elif INPUT_RE.search(p):
            pass                                            # notation d'input -> le nom est dans pretext
        else:
            name_override = p                               # nom propre entre parentheses (command normals)
    base_src = name_override if name_override else pretext
    base = norm(base_src).replace("jumping", "jump")
    return base, strength, denjin, level


def key(parsed):
    return parsed  # (base, strength, denjin, level) est deja hashable


def gif_exists(char: str, slug: str) -> bool:
    return (GIF_DIR / char / f"{slug}.gif").is_file()


def build_official_index(off_moves):
    idx = {}
    dups = []
    for m in off_moves:
        k = key(parse_official(m["name"]))
        if k in idx:
            dups.append((m["name"], idx[k]["name"]))
        else:
            idx[k] = m
    return idx, dups


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    write = args.write and not args.dry

    fda = json.load(open(FDA_FILE, encoding="utf-8"))
    log = []
    tot_fda = tot_matched = tot_gif = 0
    per_char = []

    for slug, data in fda.items():
        off_path = OFF_DIR / f"official_capturelist_{slug}.json"
        if not off_path.exists():
            log.append(f"[{slug}] PAS de fichier officiel ({off_path.name}) -> coups inchanges")
            per_char.append((slug, len(data.get("moves", [])), 0, 0))
            continue
        off = json.load(open(off_path, encoding="utf-8"))
        omoves = off.get("moves", [])
        oidx, dups = build_official_index(omoves)
        used = set()

        moves = data.get("moves", [])
        matched = gifcount = 0
        unmatched_names = []
        for mv in moves:
            k = key(parse_fda(mv.get("move_name", "")))
            om = oidx.get(k)
            if om is None:
                unmatched_names.append(mv.get("move_name"))
                continue
            matched += 1
            used.add(om["slug"])
            if write:
                dmg = om.get("damage")
                mv["damage"] = str(dmg) if dmg is not None else mv.get("damage")
                mv["guard"]  = om.get("guard") if om.get("guard") is not None else mv.get("guard")
                mv["cancel"] = om.get("cancel")
                if gif_exists(slug, om["slug"]):
                    mv["gif_path"] = f"gifs/{slug}/{om['slug']}.gif"
            if gif_exists(slug, om["slug"]):
                gifcount += 1

        unused = [m["name"] for m in omoves if m["slug"] not in used]
        tot_fda += len(moves); tot_matched += matched; tot_gif += gifcount
        per_char.append((slug, len(moves), matched, gifcount))
        log.append(f"=== {slug}: {matched}/{len(moves)} coups FDA matches | officiels {len(omoves)} | gifs {gifcount} | doublons {len(dups)}")
        if unmatched_names:
            log.append(f"    FDA non matches ({len(unmatched_names)}): " + "; ".join(unmatched_names))
        if unused:
            log.append(f"    officiels non utilises ({len(unused)}): " + "; ".join(unused))

    print(f"\n{'PERSO':<10} {'FDA':>4} {'MATCH':>6} {'GIF':>4}")
    for slug, nf, nm, ng in per_char:
        print(f"{slug:<10} {nf:>4} {nm:>6} {ng:>4}")
    print(f"{'TOTAL':<10} {tot_fda:>4} {tot_matched:>6} {tot_gif:>4}")
    print(f"\nCouverture jointure: {tot_matched}/{tot_fda} = {100*tot_matched/max(tot_fda,1):.1f}%")
    print(f"GIF presents: {tot_gif}")

    if write:
        json.dump(fda, open(FDA_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"\nEcrit: {FDA_FILE}")
    LOG_FILE.write_text("\n".join(log), encoding="utf-8")
    print(f"Log: {LOG_FILE}")


if __name__ == "__main__":
    main()
