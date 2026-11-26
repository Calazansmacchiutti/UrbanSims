"""Linha de comando: ``urbansim <comando> <cenario.yaml> [opções]``."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from urbansim import tolerances as tol
from urbansim.analysis.warmup import resolve_window
from urbansim.core.kpis import compute_kpis
from urbansim.experiments.replications import adaptive_replications, scenario_runner
from urbansim.experiments.scenario import Scenario, ScenarioError, load_scenario


def _load(path: str) -> Scenario:
    try:
        return load_scenario(path)
    except (ValidationError, ScenarioError) as e:
        sys.exit(f"cenário inválido: {path}\n{e}")


def cmd_run(a: argparse.Namespace) -> None:
    sc = _load(a.scenario)
    if a.ci:
        return _run_ci(sc, a)
    cfg = sc.to_config(n_vehicles=a.vehicles, seed=a.seed)
    res = sc.simulation(n_vehicles=a.vehicles, seed=a.seed).run()
    window = resolve_window(sc, res.log)
    k = compute_kpis(res, window)
    how = "MSER-5" if sc.fixed_window() is None else "do cenário"
    print(f"cenário {sc.name} · N = {cfg.n_vehicles} · semente {cfg.seed} · política {res.policy}")
    print(f"  janela de medição {window[0]:.0f}–{window[1]:.0f} min (aquecimento {how})")
    if sc.fixed_window() is None and window[0] >= 0.45 * cfg.horizon_min:
        print("  aviso: MSER-5 cortou perto do limite; série curta, perto da saturação ou não estacionária")
    for name, value in k.as_dict().items():
        print(f"  {name:<16} {value:.3f}" if isinstance(value, float) else f"  {name:<16} {value}")
    if a.save:
        path = Path(a.out) / f"{sc.name}_N{cfg.n_vehicles}_s{cfg.seed}.log.json"
        res.log.save(path)
        print(f"  log salvo em {path}")


def _run_ci(sc: Scenario, a: argparse.Namespace) -> None:
    n = a.vehicles if a.vehicles is not None else sc.fleet.n_vehicles
    res = adaptive_replications(scenario_runner(sc, n))
    status = "convergiu" if res.converged else "NÃO convergiu (máximo de réplicas)"
    print(f"cenário {sc.name} · N = {n} · {res.n} réplicas · {status} no alvo {res.target}")
    print(f"  IC de {tol.CONFIDENCE:.0%} (média ± meia-largura)")
    for name, est in res.estimates.items():
        print(f"  {name:<16} {est}")


def cmd_verify(a: argparse.Namespace) -> None:
    from urbansim.config import SimConfig
    from urbansim.verification.checks import (
        V2_SLOPE_RANGE,
        little,
        v1_erlang_c,
        v2_pickup_scaling,
        v5_common_random_numbers,
    )

    out: dict = {
        "V1": [],
        "tolerances": {"V2_slope_range": list(V2_SLOPE_RANGE), "V3_rel_error": tol.LITTLE_REL_ERROR},
    }
    print("V1 Erlang C (fila M/M/10, serviço médio 10 min, sem desistência)")
    for rho in tol.ERLANG_RHOS:
        r = v1_erlang_c(rho)
        out["V1"].append(
            {
                "rho": rho,
                "theory": r.theory_min,
                "sim": r.simulated.mean,
                "hw": r.simulated.half_width,
                "n": r.simulated.n,
                "pass": r.passed,
            }
        )
        ok = "passa" if r.passed else "FALHA"
        print(f"  ρ = {rho:.1f}: teoria {r.theory_min:6.3f} min · simulação {r.simulated} min · {ok}")
    v2 = v2_pickup_scaling()
    out["V2"] = {
        "slope": v2.slope,
        "n_points": v2.n_points,
        "bins": [list(b) for b in v2.bins],
        "pass": v2.passed,
    }
    ok = "passa" if v2.passed else "FALHA"
    print(
        f"V2 Lei de busca (distância ∝ livres^−1/2): inclinação {v2.slope:.3f},"
        f" faixa aceita {V2_SLOPE_RANGE} · {ok}"
    )
    sc = load_scenario(a.scenario)
    log = sc.simulation().run().log
    v3 = little(log, resolve_window(sc, log))
    out["V3"] = {
        "scenario": sc.name,
        "L": v3.L,
        "lam": v3.lam,
        "W": v3.W,
        "rel_error": v3.rel_error,
        "pass": v3.passed,
    }
    ok = "passa" if v3.passed else "FALHA"
    print(
        f"V3 Lei de Little ({sc.name}): L = {v3.L:.3f} · λW = {v3.lam * v3.W:.3f}"
        f" · erro {v3.rel_error:.2%} · {ok}"
    )
    problems = v5_common_random_numbers(SimConfig(horizon_min=120))
    out["V5"] = {"problems": problems, "pass": not problems}
    print("V5 Sementes comuns: " + ("passa" if not problems else "FALHA: " + "; ".join(problems)))
    print("V4 (piso offline ≤ N*) roda dentro de cada `urbansim size`.")

    from urbansim.verification.v6 import RATIO, V6B_REL_TOL, v6a_static, v6b_simulation

    v6a = v6a_static()
    out["V6a"] = {
        "supply_aware": list(v6a.supply_aware),
        "demand_only": list(v6a.demand_only),
        "expected": list(v6a.expected),
        "pass": v6a.passed,
    }
    print(
        f"V6a Equilíbrio, mercado estático (λ 3:1, {sum(v6a.supply_aware)} motoristas): vendo a oferta"
        f" {v6a.supply_aware[0]}:{v6a.supply_aware[1]} (esperado {v6a.expected[0]:.0f}:{v6a.expected[1]:.0f});"
        f" só a demanda {v6a.demand_only[0]}:{v6a.demand_only[1]} (manada) · {'passa' if v6a.passed else 'FALHA'}"
    )
    v6b = v6b_simulation()
    for i, rates in enumerate(v6b.rates):
        r = {b: v6b.ratio(b, i) for b in v6b.free}
        print(
            f"V6b Equilíbrio na simulação, demanda {rates[0] * 60:.0f}+{rates[1] * 60:.0f}/h: livres zona quente/fria"
            f" = {r['segue_oportunidade']:.2f} vendo a oferta (meta {RATIO:.0f} ± {V6B_REL_TOL:.0%}),"
            f" {r['segue_demanda']:.2f} só a demanda, {r['parado']:.2f} parado"
        )
    print("V6b: " + ("passa" if v6b.passed else "FALHA"))
    out["V6b"] = {
        "rates_per_h": [[r * 60 for r in rates] for rates in v6b.rates],
        "ratio": {b: [v6b.ratio(b, i) for i in range(len(v6b.rates))] for b in v6b.free},
        "target": RATIO,
        "rel_tol": V6B_REL_TOL,
        "pass": v6b.passed,
    }
    if a.json:
        Path(a.json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.json).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"resultado salvo em {a.json}")


def cmd_replay(a: argparse.Namespace) -> None:
    from urbansim.analysis.replay import ReplayRun, export_replay

    sc = _load(a.scenario)
    n0 = a.vehicles if a.vehicles is not None else sc.fleet.n_vehicles
    b0 = a.behavior or sc.drivers.behavior
    sides = [(n0, b0)]
    if a.compare is not None:
        sides.append((a.compare, b0))
    if a.compare_behavior is not None:
        sides.append((n0, a.compare_behavior))
    if len(sides) > 2:
        sys.exit("use --compare (outra frota) ou --compare-behavior (outro comportamento), não os dois")
    from urbansim.sizing.profiles import PROFILES

    sla = PROFILES[a.profile].sla.as_viewer_dict() if a.profile else {}
    runs = []
    for n, b in sides:
        log = sc.simulation(n_vehicles=n, seed=a.seed, behavior=b).run().log
        window = resolve_window(sc, log)
        label = f"{b} · N = {n}" if len({s[1] for s in sides}) > 1 or b != "parado" else f"N = {n}"
        runs.append(ReplayRun(label, log, window, compute_kpis(log, window), sla))
    seed = sc.seed if a.seed is None else a.seed
    name = "_".join(f"{b}{n}" for n, b in sides)
    path = export_replay(runs, Path(a.out) / f"{sc.name}_replay_{name}_s{seed}.html", f"Replay · {sc.name}")
    print(f"replay salvo em {path} (abra no navegador)")


def _parse_range(text: str) -> list[int]:
    parts = [int(x) for x in text.split(":")]
    if len(parts) == 2:
        parts.append(1)
    lo, hi, step = parts
    return list(range(lo, hi + 1, step))


def cmd_sweep(a: argparse.Namespace) -> None:
    from urbansim.analysis.plots import line_chart_svg
    from urbansim.sizing.profiles import get_profile
    from urbansim.sizing.sweep import Evaluator, sweep

    sc = _load(a.scenario)
    profile = get_profile(a.profile) if a.profile else None
    ev = Evaluator(sc, workers=a.workers)
    try:
        points = sweep(ev, _parse_range(a.n), a.reps)
    finally:
        ev.close()
    print(f"cenário {sc.name} · {a.reps} réplicas por N (mesmas sementes) · IC de {tol.CONFIDENCE:.0%}")
    if profile:
        sla = profile.sla
        print(f"perfil {profile.name}: p90 ≤ {sla.p90_wait_max_min} min, abandono ≤ {sla.abandon_max:.0%}")
    header = f"{'N':>5} {'atendidos':>16} {'abandono':>16} {'espera p90 (min)':>18} {'utilização':>16}"
    print(header + ("   meta" if profile else ""))
    rows = []
    for p in points:
        e = p.estimates
        means = {k: v.mean for k, v in e.items()}
        flag = ""
        if profile:
            flag = "   cumpre" if profile.sla.meets(means) else "   não"
        print(
            f"{p.n:>5} {str(e['served_rate']):>16} {str(e['abandon_rate']):>16} "
            f"{str(e['p90_wait_min']):>18} {str(e['utilization']):>16}{flag}"
        )
        rows.append(p.curve_dict())
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    csv = out / f"{sc.name}_sweep.csv"
    keys = list(rows[0])
    lines = [",".join(keys)] + [",".join(f"{r[k]}" for k in keys) for r in rows]
    csv.write_text("\n".join(lines) + "\n", encoding="utf-8")
    sla = profile.sla if profile else None
    svg = line_chart_svg(
        rows,
        "p90_wait_min",
        f"Espera p90 × frota · {sc.name}",
        hw_key="p90_hw",
        limit=sla.p90_wait_max_min if sla else None,
    )
    (out / f"{sc.name}_sweep_p90.svg").write_text(svg, encoding="utf-8")
    svg = line_chart_svg(
        rows,
        "abandon_rate",
        f"Abandono × frota · {sc.name}",
        fmt=lambda v: f"{v:.0%}",
        hw_key="abandon_hw",
        limit=sla.abandon_max if sla else None,
    )
    (out / f"{sc.name}_sweep_abandono.svg").write_text(svg, encoding="utf-8")
    print(f"tabela em {csv}; gráficos em {out}/{sc.name}_sweep_*.svg · {ev.n_runs} simulações")


def cmd_size(a: argparse.Namespace) -> None:
    from urbansim.sizing.bisection import FleetSizer, ProfileNotSupported
    from urbansim.sizing.profiles import get_profile

    sc = _load(a.scenario)
    profile = get_profile(a.profile)
    try:
        sizer = FleetSizer(
            sc,
            profile,
            workers=a.workers,
            allow_incomplete=a.allow_incomplete,
            progress=lambda m: print("  " + m),
        )
    except ProfileNotSupported as e:
        sys.exit(f"{e}\nuse --allow-incomplete para um resultado provisório")
    sla = profile.sla
    print(
        f"cenário {sc.name} · perfil {profile.name} · meta: p90 ≤ {sla.p90_wait_max_min} min, abandono ≤ {sla.abandon_max:.0%}"
    )
    try:
        res = sizer.min_fleet()
    finally:
        sizer.evaluator.close()
    print(f"N* = {res.n_star} {res.unit}")
    print(f"  IC de {tol.CONFIDENCE:.0%}: [{res.ci[0]:.0f}, {res.ci[1]:.0f}] · {res.replicas} réplicas por N")
    print(f"  faixa analítica inicial {res.bracket_initial} · carga oferecida {res.load:.1f} veículos")
    for w in res.widenings:
        print(f"  alargamento: {w}")
    print(
        f"  piso com futuro conhecido (Vazifeh, atraso ≤ {sla.p90_wait_max_min} min): {res.reference_floor:.1f}"
    )
    print(f"  V4 reencadeamento das viagens realizadas: {res.realized_bound_max} ≤ N* ✓")
    k, kb = res.kpis_at_n_star, res.kpis_below
    print(
        f"  em N*:   p90 {k['p90_wait_min']:.2f} min · abandono {k['abandon_rate']:.1%} · utilização {k['utilization']:.1%}"
    )
    if kb:
        print(
            f"  em N*−1: p90 {kb['p90_wait_min']:.2f} min · abandono {kb['abandon_rate']:.1%} · utilização {kb['utilization']:.1%}"
        )
    for w in res.warnings:
        print(f"  aviso: {w}")
    print(f"  {res.n_runs} simulações")
    if not a.no_report:
        from urbansim.analysis.report import write_report

        path = write_report(res, sc, profile, Path(a.out) / f"{sc.name}_{profile.name}")
        print(f"relatório em {path} (gráficos e replays na mesma pasta)")


def cmd_compare(a: argparse.Namespace) -> None:
    import time

    from urbansim.sizing.compare import (
        compare_behaviors,
        load_variants,
        write_ab_summary,
        write_comparison_report,
    )
    from urbansim.sizing.profiles import get_profile

    scenarios = a.scenario if isinstance(a.scenario, list) else [a.scenario]
    profile = get_profile(a.profile)
    behaviors = [b.strip() for b in a.behaviors.split(",") if b.strip()]
    vs = load_variants(a.variants) if a.variants else None
    names = list(vs.variants) if vs else behaviors
    suffix = Path(a.variants).stem if vs else "agentes"
    t_all = time.time()
    done = {}
    for path in scenarios:
        sc = _load(path)
        print(
            f"cenário {sc.name} · perfil {profile.name} · {'variantes' if vs else 'comportamentos'}: {', '.join(names)}"
        )
        t0 = time.time()
        cmp = compare_behaviors(sc, profile, behaviors, workers=a.workers, progress=print, variants=vs)
        width = max(20, *(len(n) + 1 for n in names))
        print(f"\n{'variante':{width}s} {'N*':>4s}  IC        p90   util   preço da anarquia")
        for b, r in cmp.results.items():
            poa = cmp.price_of_anarchy(b)
            k = r.kpis_at_n_star
            print(
                f"{b:{width}s} {r.n_star:4d}  [{r.ci[0]:.0f}, {r.ci[1]:.0f}]  {k['p90_wait_min']:.2f}  {k['utilization']:.1%}"
                f"  {'' if poa is None or b == cmp.reference else f'{poa:.2f}'}"
            )
        for g, d, out in cmp.ab:
            print(f"  {g.id:6s} {d.rel[0]:+.1%} [{d.rel[1]:+.1%}; {d.rel[2]:+.1%}]  {out}")
        print(
            f"{sum(r.n_runs for r in cmp.results.values())} simulações em {(time.time() - t0) / 60:.1f} min\n"
        )
        done[sc.name] = cmp
        if not a.no_report:
            report = write_comparison_report(
                cmp,
                sc,
                profile,
                Path(a.out) / f"{sc.name}_{profile.name}_{suffix}",
                replays_of=vs.replays if vs else (),
                variants_path=a.variants,
            )
            print(f"relatório em {report}")
    if not a.no_report and len(done) > 1 and any(c.ab for c in done.values()):
        summary = write_ab_summary(
            done, Path(a.out) / f"{suffix}_{profile.name}_resumo", scenarios, a.variants
        )
        print(f"resumo dos desenhos em {summary} ({(time.time() - t_all) / 60:.1f} min no total)")


def cmd_network(a: argparse.Namespace) -> None:
    from urbansim.world.network import store

    if a.action == "fetch":
        if not a.query or not a.place:
            sys.exit(
                'use: urbansim network fetch --query "Cachoeirinha, Rio Grande do Sul, Brasil" --place cachoeirinha-rs'
            )
        print(f"baixando a rede de carro de {a.query} (OSM, via osmnx)...")
        v = store.fetch_place(a.query, a.place, consolidate_m=a.consolidate_m)
        m = v.manifest
        print(
            f"versão {v.id} de {v.place}: {m['n_nodes']} cruzamentos, {m['n_edges']} trechos, {m['km_total']:.0f} km"
        )
        print(f"OSM: {m.get('osm_display_name')} · área {m.get('area_km2')} km²")
        print(f"no cenário: network: {{kind: osm, place: {v.place}, version: {v.id}}}")
        print(m["attribution"])
    elif a.action == "list":
        index = store.list_versions()
        if not index:
            print(f"nenhuma versão em {store.networks_dir()}")
        for place, entries in sorted(index.items()):
            for e in entries:
                print(
                    f"{place:24s} {e['id']}  {e['n_nodes']:6d} cruzamentos  {e['km_total']:7.0f} km  {e.get('created_at') or ''}"
                )
    elif a.action == "features":
        from urbansim.world.network import features as ft

        if not a.place or not a.version:
            sys.exit("use: urbansim network features --place nyc-manhattan --version <id da rede>")
        net = store.load_version(a.place, a.version)
        print(
            f"baixando as feições da camada 1 de {net.manifest['query']} (OSM, mesmas tags em toda cidade)..."
        )
        fv = ft.fetch_features(net)
        print(f"feições {fv.id} de {fv.place}/{fv.network}: {fv.manifest['osm_rows']} objetos do OSM")
        for f, n in fv.manifest["counts_inside"].items():
            print(f"  {f:24s} {n:7d}")
    elif a.action == "coverage":
        from urbansim.world.network import features as ft

        rows = []
        for place, entries in sorted(store.list_versions().items()):
            for e in entries:
                for fid in ft.list_features(place, e["id"]):
                    net = store.load_version(place, e["id"])
                    rows.append(ft.coverage(net, ft.load_features(place, e["id"], fid)))
        if not rows:
            sys.exit(
                "nenhuma rede com feições; rode antes: urbansim network features --place ... --version ..."
            )
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "cobertura.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
        (out / "cobertura.md").write_text(ft.coverage_markdown(rows), encoding="utf-8")
        print(ft.coverage_markdown(rows))
        print(f"relatório em {out}")
    else:
        if not a.place or not a.version:
            sys.exit("use: urbansim network show --place cachoeirinha-rs --version <id>")
        v = store.load_version(a.place, a.version)
        print(json.dumps(v.manifest, indent=2, ensure_ascii=False))
        print("hash conferido: o conteúdo bate com a versão")


def cmd_ab_summary(a: argparse.Namespace) -> None:
    from urbansim.sizing.compare import load_comparison, write_ab_summary

    cmps = {}
    for d in a.reports:
        cmp = load_comparison(d)
        cmps[cmp.scenario] = cmp
    scenarios = [f"scenarios/{name}.yaml" for name in cmps]
    path = write_ab_summary(cmps, a.out, scenarios, a.variants)
    print(f"resumo dos desenhos em {path}")


def cmd_site(a: argparse.Namespace) -> None:
    from urbansim.site.build import build_site

    path = build_site(a.root, a.out, with_replays=not a.no_replays)
    print(f"dashboard written to {path} (open it in a browser)")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="urbansim", description="Dimensionamento de frotas sob demanda.")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="roda um cenário e imprime os KPIs")
    run.add_argument("scenario", help="arquivo YAML do cenário")
    run.add_argument("--vehicles", type=int, default=None, help="sobrescreve fleet.n_vehicles")
    run.add_argument("--seed", type=int, default=None, help="sobrescreve a semente")
    run.add_argument("--save", action="store_true", help="salva o EventLog em JSON")
    run.add_argument("--out", default="outputs", help="pasta de saída")
    run.add_argument("--ci", action="store_true", help="réplicas adaptativas com IC")
    run.set_defaults(func=cmd_run)

    rep = sub.add_parser("replay", help="gera o HTML de replay de uma réplica (ou de duas lado a lado)")
    rep.add_argument("scenario")
    rep.add_argument("--vehicles", type=int, default=None)
    rep.add_argument("--compare", type=int, default=None, help="segunda frota, mesma semente, lado a lado")
    rep.add_argument("--seed", type=int, default=None)
    rep.add_argument("--behavior", default=None, help="comportamento dos motoristas (sobrescreve o cenário)")
    rep.add_argument(
        "--compare-behavior", default=None, help="mesmo N e semente, outro comportamento ao lado"
    )
    rep.add_argument("--profile", default=None, help="perfil cuja meta aparece no painel (ex.: ride_hailing)")
    rep.add_argument("--out", default="outputs")
    rep.set_defaults(func=cmd_replay)

    sw = sub.add_parser("sweep", help="varre o tamanho da frota: curva serviço × N")
    sw.add_argument("scenario")
    sw.add_argument("--n", default="40:140:10", help="faixa de N, início:fim[:passo]")
    sw.add_argument("--reps", type=int, default=20, help="réplicas por N (mesmas sementes)")
    sw.add_argument("--profile", default=None, help="perfil para marcar onde a meta é cumprida")
    sw.add_argument("--workers", type=int, default=1, help="processos em paralelo")
    sw.add_argument("--out", default="outputs")
    sw.set_defaults(func=cmd_sweep)

    sz = sub.add_parser("size", help="menor frota N* que cumpre a meta do perfil, com IC")
    sz.add_argument("scenario")
    sz.add_argument("--profile", default="ride_hailing")
    sz.add_argument("--workers", type=int, default=1)
    sz.add_argument("--allow-incomplete", action="store_true", help="aceita perfil com módulo faltante")
    sz.add_argument("--out", default="outputs")
    sz.add_argument("--no-report", action="store_true", help="não escreve relatório, gráficos e replays")
    sz.set_defaults(func=cmd_size)

    cp = sub.add_parser("compare", help="N* de cada comportamento dos motoristas e o preço da anarquia")
    cp.add_argument("scenario", nargs="+", help="um ou mais cenários (desenhos, PLANO §10.4)")
    cp.add_argument("--profile", default="ride_hailing")
    cp.add_argument(
        "--behaviors",
        default="parado,segue_demanda,segue_oportunidade,plataforma",
        help="lista separada por vírgula",
    )
    cp.add_argument(
        "--variants", default=None, help="YAML de variantes (PLANO §8); se dado, substitui --behaviors"
    )
    cp.add_argument("--workers", type=int, default=1)
    cp.add_argument("--out", default="outputs")
    cp.add_argument("--no-report", action="store_true")
    cp.set_defaults(func=cmd_compare)

    nw = sub.add_parser("network", help="versões da rede viária real (OSM): fetch, list, show (PLANO §14)")
    nw.add_argument("action", choices=["fetch", "list", "show", "features", "coverage"])
    nw.add_argument(
        "--query", help='fetch: nome do município para o OSM, ex. "Cachoeirinha, Rio Grande do Sul, Brasil"'
    )
    nw.add_argument("--place", help="nome curto da pasta, ex. cachoeirinha-rs")
    nw.add_argument("--version", help="show: id da versão")
    nw.add_argument(
        "--consolidate-m", type=float, default=15.0, help="fetch: junta cruzamentos a menos de X m"
    )
    nw.add_argument("--out", default="docs/resultados/feicoes", help="coverage: pasta do relatório")
    nw.set_defaults(func=cmd_network)

    ab = sub.add_parser(
        "ab-summary", help="resumo A/B de vários desenhos a partir dos relatórios já gravados"
    )
    ab.add_argument("reports", nargs="+", help="pastas de relatório do compare, na ordem dos desenhos")
    ab.add_argument("--variants", default=None, help="YAML de variantes usado (para o comando de reprodução)")
    ab.add_argument("--out", required=True, help="pasta do resumo")
    ab.set_defaults(func=cmd_ab_summary)

    ver = sub.add_parser("verify", help="roda a suíte de verificação V1, V2, V3 e V5")
    ver.add_argument("scenario", nargs="?", default="scenarios/estacionario.yaml", help="cenário para a V3")
    ver.add_argument("--json", help="grava os resultados num JSON (lido pelo painel)")
    ver.set_defaults(func=cmd_verify)
    st = sub.add_parser(
        "site", help="builds the project dashboard (all results, in English) into a static site"
    )
    st.add_argument(
        "--root", default=".", help="repository root (reads docs/resultados, networks, scenarios)"
    )
    st.add_argument("--out", default="site", help="output folder (default: site)")
    st.add_argument("--no-replays", action="store_true", help="skip re-rendering the replays (faster)")
    st.set_defaults(func=cmd_site)
    return p


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = build_parser().parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
