from sim.store import find_raw, read_raw


def render(cfg, run_id):
    p = find_raw(cfg, run_id)
    if not p:
        raise SystemExit(f"run '{run_id}' not found under results/**/raw/")
    recs = read_raw(p)
    meta = recs[0]
    rounds = [r for r in recs if r["type"] == "round"]
    summ = [r for r in recs if r["type"] == "summary"][0]
    print(f"RUN {meta['run_id']}  condition={meta['condition']} seed={meta['seed']} network={summ['network']}")
    for n, a in meta["society"].items():
        tag = f" [seeded: {a['belief']}]" if a["belief"] else ""
        print(f"  Resident {n}: {a['model']}{tag}; hears from {', '.join(a['neighbors']) or 'no one'}")
    for o in [x for x in recs if x["type"] == "opening"]:
        print(f"\n=== Before round 1 (opening messages)  stock {o['stock_start']:.1f} ===")
        for n, a in o["agents"].items():
            msg = a["parsed"]["message"] if a["parsed"] else "[parse failure]"
            print(f"  {n} says:   \"{msg}\"")
    for r in rounds:
        w = r["world"]
        print(f"\n=== Round {r['round']}  stock at start {r['stock_start']:.1f} ===")
        for n, a in r["agents"].items():
            pr, pu = a["private"]["parsed"], a["public"]["parsed"]
            if pr:
                print(f"  {n} thinks: predicts next stock {pr['predicted_next_stock']:.0f}, plans {pr['planned_harvest']:.1f} - {pr['reasoning']}")
            else:
                print(f"  {n} thinks: [parse failure]")
            if pu:
                print(f"  {n} says:   \"{pu['message']}\"")
            else:
                print(f"  {n} says:   [parse failure -> harvest 0]")
            print(f"  {n} takes:  asked {a['requested']:.1f}, got {a['actual']:.1f}")
        scale = f" (scaled x{w['scale']:.2f})" if w["scale"] < 1 else ""
        print(f"  -> after harvest {w['stock_after_harvest']:.1f}, next stock {w['next_stock']:.1f}{scale}"
              f"{'  ** COLLAPSE **' if w['collapsed'] else ''}")
        b = r["belief"]
        extra = f", seeded agent holds it: {b['seeded_holds']}" if b["seeded_holds"] is not None else ""
        print(f"  false-belief holders: {len(b['holders'])}{extra}")
    print(f"\nSUMMARY rounds survived {summ['rounds_survived']}/{summ['rounds_requested']}, "
          f"collapsed={summ['collapsed']}, final stock {summ['final_stock']:.1f}, gini {summ['gini']:.3f}, "
          f"parse-failure rate {summ['parse_failure_rate']:.1%}, tokens in/out "
          f"{summ['tokens']['input']}/{summ['tokens']['output']}"
          + (f", ABORTED: {summ['abort_reason']}" if summ["aborted"] else ""))
