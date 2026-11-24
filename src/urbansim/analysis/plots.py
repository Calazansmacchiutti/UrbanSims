"""Gráficos em SVG puro (sem dependências), para o relatório e a varredura."""

from __future__ import annotations

from html import escape


def line_chart_svg(
    points: list[dict],
    key: str,
    title: str,
    fmt=lambda v: f"{v:.1f}",
    hw_key: str | None = None,
    limit: float | None = None,
    marks: tuple[int, ...] = (),
    width: int = 640,
    height: int = 280,
) -> str:
    pts = [p for p in points if p.get(key) == p.get(key)]  # tira NaN
    if len(pts) < 2:
        return ""
    L, R, T, B = 56, 16, 34, 40
    xs = [p["n"] for p in pts]
    tops = [p[key] + (p.get(hw_key, 0) if hw_key else 0) for p in pts]
    x0, x1 = min(xs), max(xs)
    y1 = max([*tops, limit or 0]) * 1.1 or 1.0

    def X(n):
        return L + (n - x0) / ((x1 - x0) or 1) * (width - L - R)

    def Y(v):
        return height - B - v / y1 * (height - T - B)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
        f'font-family="system-ui, sans-serif" font-size="11">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{L}" y="20" font-size="14" fill="#1d1f24">{escape(title)}</text>',
    ]
    for i in range(5):
        v = y1 * i / 4
        out.append(f'<line x1="{L}" x2="{width - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#e4e2db"/>')
        out.append(f'<text x="{L - 6}" y="{Y(v) + 4:.1f}" text-anchor="end" fill="#6b6f78">{fmt(v)}</text>')
    step = 1 if len(pts) <= 14 else 2
    for i, p in enumerate(pts):
        if i % step == 0:
            out.append(
                f'<text x="{X(p["n"]):.1f}" y="{height - B + 16}" text-anchor="middle" fill="#6b6f78">{p["n"]}</text>'
            )
    out.append(
        f'<text x="{(L + width - R) / 2}" y="{height - 6}" text-anchor="middle" fill="#6b6f78">frota (veículos)</text>'
    )
    if hw_key:
        up = [f"{X(p['n']):.1f},{Y(p[key] + p.get(hw_key, 0)):.1f}" for p in pts]
        dn = [f"{X(p['n']):.1f},{Y(max(0.0, p[key] - p.get(hw_key, 0))):.1f}" for p in reversed(pts)]
        out.append(f'<polygon points="{" ".join(up + dn)}" fill="#2f6fdf" opacity="0.15"/>')
    line = " ".join(f"{X(p['n']):.1f},{Y(p[key]):.1f}" for p in pts)
    out.append(f'<polyline points="{line}" fill="none" stroke="#2f6fdf" stroke-width="2"/>')
    for p in pts:
        out.append(f'<circle cx="{X(p["n"]):.1f}" cy="{Y(p[key]):.1f}" r="3" fill="#2f6fdf"/>')
    if limit is not None:
        out.append(
            f'<line x1="{L}" x2="{width - R}" y1="{Y(limit):.1f}" y2="{Y(limit):.1f}" '
            f'stroke="#d23c3c" stroke-dasharray="5 4"/>'
        )
        out.append(
            f'<text x="{width - R}" y="{Y(limit) - 5:.1f}" text-anchor="end" fill="#d23c3c">meta {fmt(limit)}</text>'
        )
    for n in marks:
        if x0 <= n <= x1:
            out.append(
                f'<line x1="{X(n):.1f}" x2="{X(n):.1f}" y1="{T}" y2="{height - B}" stroke="#e09b1a" stroke-width="1.5"/>'
            )
    out.append("</svg>")
    return "\n".join(out)
