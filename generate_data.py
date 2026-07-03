"""
generate_data.py — Synthetic private-banking raw data.

Simulates the kind of extracts a WM data analyst receives from core banking /
CRM systems: client master, RM master, monthly position snapshots, cash flows,
mandate snapshots and revenue. All figures are synthetic (seeded RNG) and
deliberately include realistic data-quality issues (duplicates, inconsistent
country codes, missing fees, orphan records) which the ETL layer must detect
and remediate.

Output: ./data_raw/*.csv          Run: python generate_data.py
"""

import numpy as np
import pandas as pd

RNG = np.random.default_rng(42)
MONTHS = pd.period_range("2023-01", "2026-06", freq="M")  # 42 months
ASSET_CLASSES = ["Equities", "Fixed Income", "Alternatives", "Multi-Asset Funds", "Cash"]

# ---------------------------------------------------------------- desks & RMs
DESKS = [
    # desk_id, desk_name, booking_center, n_rms, domicile pool
    ("Z1", "Zurich - CH Onshore",        "Zurich", 8, ["CH"]),
    ("Z2", "Zurich - Germany & Austria", "Zurich", 7, ["DE", "AT"]),
    ("Z3", "Zurich - UK & Nordics",      "Zurich", 6, ["GB", "SE", "NO", "DK"]),
    ("G1", "Geneva - CH Romandie",       "Geneva", 7, ["CH", "FR"]),
    ("G2", "Geneva - Middle East",       "Geneva", 6, ["AE", "SA", "QA", "KW"]),
    ("G3", "Geneva - Latin America",     "Geneva", 6, ["BR", "MX", "AR", "PA"]),
]

FIRST = ["Anna", "Marc", "Sofia", "Luca", "Elena", "David", "Nadia", "Jonas", "Camille",
         "Petra", "Omar", "Ines", "Felix", "Laura", "Pablo", "Katrin", "Yves", "Mira",
         "Tobias", "Chiara", "Selim", "Greta", "Nicolas", "Alma", "Rafael", "Julie",
         "Stefan", "Livia", "Karim", "Beatrice", "Henrik", "Paola", "Adrian", "Noor",
         "Matteo", "Clara", "Dario", "Helene", "Silvan", "Rosa"]
LAST = ["Keller", "Baumann", "Ricci", "Meier", "Dupont", "Weber", "Rossi", "Frei",
        "Martin", "Huber", "Bianchi", "Steiner", "Favre", "Gerber", "Moser", "Blanc",
        "Kunz", "Vogel", "Roth", "Brunner", "Costa", "Wyss", "Perret", "Graf",
        "Zimmermann", "Lang", "Ferrari", "Bader", "Rey", "Suter", "Egli", "Marti",
        "Schmid", "Bovet", "Arnold", "Girard", "Hofer", "Currat", "Bosshard", "Nuss"]


def make_rms() -> pd.DataFrame:
    rows, i = [], 0
    for desk_id, desk, center, n, _ in DESKS:
        for _ in range(n):
            rows.append({"rm_id": f"RM{i+1:03d}",
                         "rm_name": f"{FIRST[i % 40]} {LAST[(i * 7) % 40]}",
                         "desk_id": desk_id, "desk_name": desk, "booking_center": center,
                         "seniority": RNG.choice(["Director", "ED", "Associate"], p=[.45, .3, .25])})
            i += 1
    return pd.DataFrame(rows)


# ------------------------------------------------------------------- clients
SEGMENTS = {  # segment: (share, lognormal mean of start AUM in CHF m, sigma)
    "UHNW":          (0.08, 3.9, 0.55),   # median ~50m
    "HNW":           (0.32, 2.3, 0.45),   # median ~10m
    "Core Affluent": (0.60, 0.85, 0.40),  # median ~2.3m
}
# messy domicile spellings injected into RAW client master (ETL must normalise)
MESSY = {"CH": ["CH", "Switzerland", "CHE"], "GB": ["GB", "UK", "United Kingdom"],
         "DE": ["DE", "Germany"], "BR": ["BR", "Brasil"]}


def messy_dom(code: str) -> str:
    return RNG.choice(MESSY[code]) if code in MESSY and RNG.random() < 0.35 else code


def make_clients(rms: pd.DataFrame, n: int = 1150) -> pd.DataFrame:
    seg = RNG.choice(list(SEGMENTS), n, p=[v[0] for v in SEGMENTS.values()])
    rows = []
    for i in range(n):
        s = seg[i]
        desk_row = rms.sample(1, random_state=int(RNG.integers(1e9))).iloc[0]
        pool = next(d[4] for d in DESKS if d[0] == desk_row.desk_id)
        mu, sig = SEGMENTS[s][1], SEGMENTS[s][2]
        rows.append({
            "client_id": f"C{i+1:04d}",
            "segment": s if RNG.random() > 0.02 else s.lower() + " ",  # DQ: case/space noise
            "domicile": messy_dom(str(RNG.choice(pool))),
            "booking_center": desk_row.booking_center,
            "rm_id": desk_row.rm_id,
            "risk_profile": RNG.choice(["Conservative", "Balanced", "Growth"], p=[.3, .45, .25]),
            "inception_date": str((MONTHS[0] - int(RNG.integers(1, 120))).to_timestamp().date()),
            "start_aum_chf": round(float(np.exp(RNG.normal(mu, sig))) * 1e6, 0),
        })
    df = pd.DataFrame(rows)
    dupes = df.sample(14, random_state=7)                # DQ: 14 duplicate rows
    return pd.concat([df, dupes], ignore_index=True).sample(frac=1, random_state=3)


# ----------------------------------------------------- market return backbone
def market_paths() -> pd.DataFrame:
    n = len(MONTHS)
    eq = RNG.normal(0.009, 0.012, n)
    shocks = {"2023-10": -0.028, "2024-08": -0.038, "2024-09": 0.021,
              "2025-04": -0.065, "2025-05": 0.032, "2025-06": 0.018, "2026-03": -0.015}
    for k, v in shocks.items():
        eq[MONTHS.get_loc(pd.Period(k, "M"))] = v
    fi   = RNG.normal(0.0022, 0.004, n)
    alt  = RNG.normal(0.0055, 0.008, n)
    maf  = 0.55 * eq + 0.35 * fi + RNG.normal(0.001, 0.003, n)
    cash = np.full(n, 0.0011)
    return pd.DataFrame({"month": MONTHS.astype(str), "Equities": eq, "Fixed Income": fi,
                         "Alternatives": alt, "Multi-Asset Funds": maf, "Cash": cash})


ALLOC = {  # risk profile -> weights over ASSET_CLASSES
    "Conservative": [0.20, 0.45, 0.05, 0.15, 0.15],
    "Balanced":     [0.42, 0.28, 0.10, 0.14, 0.06],
    "Growth":       [0.62, 0.10, 0.15, 0.09, 0.04],
}
FEE_BPS = {"Discretionary": 80, "Advisory": 56, "Execution-Only": 25}


def simulate(clients: pd.DataFrame, paths: pd.DataFrame, rms: pd.DataFrame):
    """Month-by-month simulation of AUM, flows, mandates and revenue."""
    cl = clients.drop_duplicates("client_id").set_index("client_id")
    mkt = paths.set_index("month")
    rms_by_desk = rms.groupby("desk_id")["rm_id"].apply(list).to_dict()

    mandate = {c: RNG.choice(["Discretionary", "Advisory", "Execution-Only"], p=[.30, .45, .25])
               for c in cl.index}
    aum = {c: np.array(ALLOC[cl.at[c, "risk_profile"]]) * cl.at[c, "start_aum_chf"]
           for c in cl.index}
    active = {c: True for c in cl.index}

    pos, flows, mand_rows, rev, new_clients = [], [], [], [], []
    next_id = len(cl) + 1

    for t, m in enumerate(MONTHS):
        ms = str(m)
        year_frac = t / len(MONTHS)
        r = mkt.loc[ms, ASSET_CLASSES].to_numpy(dtype=float)

        # ---- onboard new clients (Zurich-tilted growth story)
        for _ in range(int(RNG.poisson(5))):
            center = RNG.choice(["Zurich", "Geneva"], p=[0.66, 0.34])
            desks_here = [d for d in DESKS if d[2] == center]
            desk = desks_here[int(RNG.integers(len(desks_here)))]
            seg = RNG.choice(list(SEGMENTS), p=[.10, .38, .52])
            cid = f"C{next_id:04d}"; next_id += 1
            start = float(np.exp(RNG.normal(SEGMENTS[seg][1], SEGMENTS[seg][2]))) * 1e6
            rp = RNG.choice(["Conservative", "Balanced", "Growth"], p=[.25, .45, .30])
            row = {"client_id": cid, "segment": seg, "domicile": messy_dom(str(RNG.choice(desk[4]))),
                   "booking_center": center, "rm_id": str(RNG.choice(rms_by_desk[desk[0]])),
                   "risk_profile": rp, "inception_date": str(m.to_timestamp().date()),
                   "start_aum_chf": round(start, 0)}
            new_clients.append(row)
            cl.loc[cid] = {k: v for k, v in row.items() if k != "client_id"}
            mandate[cid] = RNG.choice(["Discretionary", "Advisory"], p=[.45, .55])
            active[cid] = True
            flows.append({"flow_date": str((m.to_timestamp("M")).date()), "client_id": cid,
                          "flow_type": "Contribution", "amount_chf": round(start, 0)})
            aum[cid] = np.array(ALLOC[rp]) * start

        # ---- existing book: returns, flows, mandate migration, attrition
        for c in list(cl.index):
            if not active[c] or aum[c].sum() <= 0:
                continue
            noise = RNG.normal(0, 0.004, 5)
            aum[c] = aum[c] * (1 + r + noise)

            center = cl.at[c, "booking_center"]; seg = str(cl.at[c, "segment"]).strip().upper()
            desk_lat = cl.at[c, "domicile"] in ("BR", "MX", "AR", "PA", "Brasil")

            # attrition: LatAm desk pressured from 2025-Q3
            p_attr = 0.0035 + (0.004 if desk_lat and ms >= "2025-07" else 0)
            if RNG.random() < p_attr:
                amt = aum[c].sum()
                flows.append({"flow_date": str(m.to_timestamp("M").date()), "client_id": c,
                              "flow_type": "Withdrawal", "amount_chf": round(-amt, 0)})
                aum[c][:] = 0; active[c] = False
            else:
                # net-new-money drift: Zurich (esp. UHNW) accelerating; LatAm bleeding
                base = 0.003 if center == "Zurich" else 0.002
                if seg == "UHNW" and center == "Zurich":
                    base += 0.002 + 0.003 * year_frac
                if desk_lat and ms >= "2025-07":
                    base -= 0.006
                if RNG.random() < 0.16:  # a flow event this month
                    amt = aum[c].sum() * RNG.normal(base * 6, 0.05)
                    if abs(amt) > 1000:
                        flows.append({"flow_date": str(m.to_timestamp("M").date()), "client_id": c,
                                      "flow_type": "Contribution" if amt > 0 else "Withdrawal",
                                      "amount_chf": round(amt, 0)})
                        aum[c] = aum[c] * (1 + amt / aum[c].sum())

                # advisory -> DPM migration, stronger in Zurich and over time
                if mandate[c] == "Advisory" and RNG.random() < (0.0015 + 0.003 * year_frac) * (1.4 if center == "Zurich" else 1.0):
                    mandate[c] = "Discretionary"

            total = aum[c].sum()
            if total > 0:
                for k, ac in enumerate(ASSET_CLASSES):
                    pos.append({"month_end": str(m.to_timestamp("M").date()), "client_id": c,
                                "asset_class": ac, "market_value_chf": round(float(aum[c][k]), 0)})
                mand_rows.append({"month_end": str(m.to_timestamp("M").date()),
                                  "client_id": c, "mandate_type": mandate[c]})
                bps = FEE_BPS[mandate[c]] * RNG.normal(1, 0.05)
                txn = total * max(0, RNG.normal(0.00016 if mandate[c] != "Discretionary" else 0.00006, 0.0001))
                rev.append({"month_end": str(m.to_timestamp("M").date()), "client_id": c,
                            "recurring_fee_chf": round(total * bps / 1e4 / 12, 2),
                            "transaction_fee_chf": round(txn, 2)})

    return (pd.DataFrame(pos), pd.DataFrame(flows), pd.DataFrame(mand_rows),
            pd.DataFrame(rev), pd.DataFrame(new_clients))


def inject_dq(pos, flows, rev):
    """Deliberate raw-data defects for the ETL layer to catch."""
    pos = pos.copy(); rev = rev.copy(); flows = flows.copy()
    idx = RNG.choice(pos.index, 3, replace=False)
    pos.loc[idx, "market_value_chf"] *= -1                       # 3 impossible negatives
    rev.loc[RNG.choice(rev.index, int(0.023 * len(rev)), replace=False),
            "recurring_fee_chf"] = np.nan                        # ~2.3% missing fees
    orphans = pd.DataFrame({"flow_date": ["2025-11-30"] * 5,
                            "client_id": [f"C9{i:03d}" for i in range(5)],
                            "flow_type": ["Contribution"] * 5,
                            "amount_chf": [250000, 410000, 130000, 90000, 615000]})
    flows = pd.concat([flows, orphans], ignore_index=True)       # 5 orphan flows
    return pos, flows, rev


if __name__ == "__main__":
    rms = make_rms()
    clients = make_clients(rms)
    pos, flows, mand, rev, newc = simulate(clients, market_paths(), rms)
    all_clients = pd.concat([clients, newc], ignore_index=True)
    pos, flows, rev = inject_dq(pos, flows, rev)

    out = {"raw_rms.csv": rms, "raw_clients.csv": all_clients, "raw_positions_monthly.csv": pos,
           "raw_flows.csv": flows, "raw_mandates_monthly.csv": mand, "raw_revenue_monthly.csv": rev}
    for name, df in out.items():
        df.to_csv(f"data_raw/{name}", index=False)
        print(f"{name:32s} {len(df):>9,} rows")
