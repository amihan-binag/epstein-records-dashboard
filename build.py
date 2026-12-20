#!/usr/bin/env python3
"""Build dashboard.html and the derived CSV files from the scraped JSON.

Usage:  python3 scrape.py && python3 build.py
"""
import collections
import csv
import datetime
import json
import pathlib

ROOT = pathlib.Path(__file__).parent
RAW = ROOT / "data" / "raw"
DERIVED = ROOT / "data" / "derived"
CENTRAL = "nm:cdc050c326dd7a32"

# Limits for the name lists that the dashboard shows. Lower ranks are
# machine-read names with more errors, and they are more likely to be
# private persons. The raw files keep the full lists.
MAX_PERSONS, MAX_ORGS, MAX_PLACES = 50, 100, 100
EGO_ROWS, RING_NODES = 15, 24

# Airports that the site lists without coordinates. Added by the analyst.
EXTRA_COORDS = {
    "LHR": [-0.45, 51.47], "LTN": [-0.37, 51.87], "STN": [0.24, 51.89],
    "BQH": [0.03, 51.33], "ACC": [-0.17, 5.61],
}


def load(rel):
    return json.loads((RAW / rel).read_text())


def release_label(n):
    if n == 98:
        return "FBI Vault"
    if n == 99:
        return "DOJ court records and House Oversight"
    return f"DOJ Data Set {n}"


def type_label(t):
    head, _, tail = t.partition(".")
    text = f"{head}: {tail}" if tail else head
    return text.replace("_", " ").capitalize()


# Personal names that the site lists as an organisation or a place.
# Found by a manual check of the first 100 names of each kind.
MISCLASSIFIED = {"Lesley", "Natasha", "Natalia Molotkova", "Amanda", "Soon-Yi's",
                 "Natalia", "Janusz", "Terje", "Tazia", "Sultan"}


def is_full_name(display):
    """Keep names with two or more full words and no redaction marks.

    A last word of one letter ("Ann R") is a cut name, so it is left out.
    """
    words = display.strip().split()
    return len(words) >= 2 and len(words[-1].strip(".")) >= 2 and "\u2022" not in display


# A bank that the site lists with the kind "person".
NOT_A_PERSON = {"J.P. Morgan"}


def is_cut_form(display, fam):
    """True if a more frequent, longer name continues the last word.

    "Lesley Gro" (3,516 families) is a cut form of "Lesley Groff" (132,787 families).
    `fam` maps each name to its number of document families.
    """
    n, mine = len(display), fam.get(display, 0)
    return any(len(o) > n and o.startswith(display) and o[n] != " " and c > mine for o, c in fam.items())


def write_csv(name, header, rows):
    DERIVED.mkdir(parents=True, exist_ok=True)
    with open(DERIVED / name, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def main():
    stats = load("stats.json")
    years = load("timeline/years.json")["buckets"]
    emails = load("emails/index.json")
    flights = load("flights/legs.json")
    coords = load("flights/airport_coordinates.json")
    ov1k = load("overview/1000.json")
    ov10k = load("overview/10000.json")
    edges_file = load("links/edges.json")
    offshore = load("links/offshore.json")
    ego_file = load(f"links/{CENTRAL[3:5]}/{CENTRAL[3:]}.json")

    D = {}
    D["meta"] = {
        "source": "https://epsteinnetwork.org",
        "release_id": stats["release_id"],
        "built_utc": stats["build"]["built_utc"],
        "review_state": stats["review_state"],
        "scraped": datetime.date.today().isoformat(),
        "notice": stats["notice"],
    }
    D["corpus"] = {**{"in_" + k: v for k, v in stats["corpus"].items()}, **stats["processed"],
                   "emails_distinct": emails["total"]}

    # ---- releases, categories, document types -------------------------------
    D["releases"] = [{
        "label": release_label(d["dataset"]), "docs": d["docs"], "in_docs": d["in_corpus"]["documents"],
        "pages": d["total_pages"], "in_pages": d["in_corpus"]["pages"], "emails": d["emails"],
    } for d in stats["datasets"]]
    D["cats"] = [{"label": c["cat"].capitalize(), "docs": c["docs"]} for c in ov1k["categories"]]
    non_email = [t for t in stats["doc_types"] if not t["doc_type"].startswith("email.")]
    D["types"] = [{"label": type_label(t["doc_type"]), "docs": t["docs"]} for t in non_email[:20]]
    D["types_meta"] = {"total_types": len(stats["doc_types"]),
                       "email_docs": sum(t["docs"] for t in stats["doc_types"] if t["doc_type"].startswith("email.")),
                       "non_email_docs": sum(t["docs"] for t in non_email)}

    # ---- timeline -----------------------------------------------------------
    D["years"] = [[int(b["key"]), b["docs"]] for b in years if int(b["key"]) >= 1990]
    months = [m for m in emails["months"] if m[0] != "none" and m[0] >= "1990-01"]
    D["email_months"] = [[m[0], m[1]] for m in months]
    undated_emails = next(m[1] for m in emails["months"] if m[0] == "none")

    # ---- flights ------------------------------------------------------------
    legs = flights["legs"]
    src_names = {"pilot logbook (read from the page image)": "Pilot logbook",
                 "written": "Route written in a record", "customs list": "Customs (CBP) list"}
    sources = list(src_names.values())
    aircraft = [a for a, _ in collections.Counter(l[6] for l in legs if l[6]).most_common()]
    ac_idx = {a: i for i, a in enumerate(aircraft)}
    D["flights"] = {
        "sources": sources,
        "aircraft": aircraft,
        "legs": [[l[2], l[4], l[5], ac_idx.get(l[6], -1), sources.index(src_names[l[7]])] for l in legs],
        "docs": len({l[0] for l in legs}),
        "note": flights["note"],
    }
    coords = {**coords, **EXTRA_COORDS}
    used = {l[4] for l in legs} | {l[5] for l in legs}
    D["airports"] = {c: {"name": flights["airports"].get(c, {}).get("name", c), "xy": coords.get(c)} for c in sorted(used)}
    D["flights"]["unmapped"] = sorted(c for c in used if c not in coords)
    D["flights"]["added_coords"] = sorted(EXTRA_COORDS)

    land = json.loads((ROOT / "data" / "basemap" / "land-110m.geojson").read_text())
    rings = []
    for feat in land["features"]:
        geom = feat["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        for poly in polys:
            for ring in poly:
                rings.append([[round(x, 1), round(y, 1)] for x, y in ring])
    D["land"] = rings

    # ---- names --------------------------------------------------------------
    def name_row(n):
        cats = n[5]
        main = ["email", "financial", "court", "travel"]
        mix = [cats.get(c, 0) for c in main]
        mix.append(sum(v for k, v in cats.items() if k not in main))
        return {"id": n[0][3:], "name": n[1], "kind": n[2], "fam": n[3], "peak": n[4], "mix": mix}

    person_names = {n[1]: n[3] for n in ov1k["names"] if n[2] == "person"}
    picked = {"person": [], "organization": [], "place": []}
    cap = {"person": MAX_PERSONS, "organization": MAX_ORGS, "place": MAX_PLACES}
    for n in ov1k["names"]:
        k = n[2]
        if k not in picked or len(picked[k]) >= cap[k]:
            continue
        if n[1] in MISCLASSIFIED and k != "person":
            continue
        if k == "person" and (n[1] in NOT_A_PERSON or is_cut_form(n[1], person_names)):
            continue
        if k != "person" or is_full_name(n[1]):
            picked[k].append(name_row(n))
    D["names"] = picked["person"] + picked["organization"] + picked["place"]
    D["names_meta"] = {"kinds_top1000": dict(collections.Counter(n[2] for n in ov1k["names"])),
                       "caps": cap, "note": ov1k["note"], "rank1000_families": ov1k["names"][-1][3]}

    # ---- email network ------------------------------------------------------
    label = {n[0]: n for n in ov10k["names"]}
    ids, edges = edges_file["ids"], edges_file["edges"]
    deg, weight = collections.Counter(), collections.Counter()
    for a, b, _t, c in edges:
        deg[a] += 1; deg[b] += 1; weight[a] += c; weight[b] += c
    centre = ids.index(CENTRAL)
    total_w = sum(e[3] for e in edges)
    centre_w = sum(e[3] for e in edges if centre in (e[0], e[1]))

    net_names = {v[1]: v[3] for v in label.values() if v and v[2] == "person"}
    ring = []
    for i, w in weight.most_common():
        if i == centre:
            continue
        n = label.get(ids[i])
        if (n and n[2] == "person" and is_full_name(n[1]) and n[1] not in NOT_A_PERSON
                and not is_cut_form(n[1], net_names)):
            ring.append(i)
        if len(ring) == RING_NODES:
            break
    keep = [centre] + ring
    pos = {i: k for k, i in enumerate(keep)}
    D["net"] = {
        "nodes": [{"id": ids[i][3:], "name": label[ids[i]][1], "w": weight[i], "deg": deg[i]} for i in keep],
        "edges": [[pos[a], pos[b], c] for a, b, t, c in edges if t == 0 and a in pos and b in pos],
        "stats": {"nodes": len(ids), "edges": len(edges), "weight": total_w, "centre_weight": centre_w,
                  "centre_degree": deg[centre], "labelled": sum(1 for i in ids if i in label),
                  "degree_one": sum(1 for d in deg.values() if d == 1)},
    }

    ego = {}
    for l in ego_file["links"]:
        if l["type"] not in ("emailed_by", "emailed_to") or not is_full_name(l["name"]):
            continue
        r = ego.setdefault(l["other"], {"id": l["other"][3:], "name": l["name"], "by": 0, "to": 0,
                                        "first": l["first"], "last": l["last"]})
        r["by" if l["type"] == "emailed_by" else "to"] += l["count"]
        r["first"] = min(filter(None, [r["first"], l["first"]]), default=None)
        r["last"] = max(filter(None, [r["last"], l["last"]]), default=None)
    D["ego"] = sorted(ego.values(), key=lambda r: -(r["by"] + r["to"]))[:EGO_ROWS]
    D["ego_meta"] = {"counterparts": len({l["other"] for l in ego_file["links"] if l["type"].startswith("emailed")})}

    # ---- offshore name matches (company side only, no person names) ---------
    D["offshore"] = sorted(({"company": v["company"], "where": v["where"], "leak": v["leak"], "role": v["role"],
                             "from": v["from"], "to": v["to"]} for v in offshore.values()),
                           key=lambda r: (r["where"], r["company"]))

    # ---- data quality -------------------------------------------------------
    dated = [l for l in legs if l[2]]
    distinct = {(l[2], l[4], l[5]) for l in dated}
    persons10k = [n[1] for n in ov10k["names"] if n[2] == "person"]
    variants = 0
    for a in persons10k:
        if len(a) < 6:
            continue
        if any(b != a and b.startswith(a) and len(b) - len(a) <= 4 and " " not in b[len(a):] for b in persons10k):
            variants += 1
    timeline_total = sum(b["docs"] for b in years)
    D["quality"] = {
        "undated_emails": undated_emails,
        "flight_rows": len(legs), "flight_dated": len(dated), "flight_distinct": len(distinct),
        "flight_no_aircraft": sum(1 for l in legs if not l[6]),
        "flight_gap_rows": sum(1 for l in dated if "2006" <= l[2][:4] <= "2008"),
        "name_variants": variants, "persons_10k": len(persons10k),
        "unknown_kind_10k": sum(1 for n in ov10k["names"] if n[2] == "unknown"),
        "masked_10k": sum(1 for n in ov10k["names"] if "\u2022" in n[1]),
        "docs_with_date": timeline_total,
        "docs_before_1990": sum(b["docs"] for b in years if int(b["key"]) < 1990),
        "docs_1953": next(b["docs"] for b in years if b["key"] == "1953"),
        "misclassified": len(MISCLASSIFIED), "misclassified_checked": 200,
    }

    # ---- derived CSV files --------------------------------------------------
    write_csv("releases.csv", ["release", "processed_documents", "documents_in_release", "pages", "pages_in_release", "emails"],
              [[r["label"], r["docs"], r["in_docs"], r["pages"], r["in_pages"], r["emails"]] for r in D["releases"]])
    write_csv("document_types.csv", ["doc_type", "documents"], [[t["doc_type"], t["docs"]] for t in stats["doc_types"]])
    write_csv("documents_by_year.csv", ["year", "documents"], [[b["key"], b["docs"]] for b in years])
    write_csv("emails_by_month.csv", ["month", "distinct_emails"], [[m[0], m[1]] for m in emails["months"]])
    write_csv("flight_legs.csv", ["document_id", "page", "date", "date_basis", "from", "to", "aircraft", "read_from", "doc_type", "release"],
              [l[:10] for l in legs])

    template = (ROOT / "dashboard.template.html").read_text()
    blob = json.dumps(D, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    out = template.replace("/*__DATA__*/null", blob)
    (ROOT / "dashboard.html").write_text(out)
    print(f"dashboard.html  {len(out):,} bytes")
    print("ego:", [(r["name"], r["by"], r["to"]) for r in D["ego"]])
    print("ring:", [n["name"] for n in D["net"]["nodes"]])
    print("quality:", D["quality"])
    print("net:", D["net"]["stats"], "ring edges", len(D["net"]["edges"]))
    print("persons:", [n["name"] for n in picked["person"]])
    print("orgs:", [n["name"] for n in picked["organization"]][:25])


if __name__ == "__main__":
    main()
