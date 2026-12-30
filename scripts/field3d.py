"""3D radiation pattern and field map pictures in the fixed style (VER-08, RF-07).

Used by `projectctl.py pattern` (table: theta, phi, gain in dBi over the whole sphere) and
`projectctl.py field-map` (table: x, y in mm and a value: field, surface current, temperature).
The data is also kept in the SVG so `analysis-report` can show it as a view that turns with the
mouse. Nothing is simulated here: the pictures show the given data. Standard library only.
"""

import math

try:
    from blockdiagram import Box, Drawing, INK, MARGIN, MUTED, PAGES, SUB
    from simplot import AXIS, FAIL, GRID, PAGE, SMALL, _key, _results
except ImportError:
    from scripts.blockdiagram import Box, Drawing, INK, MARGIN, MUTED, PAGES, SUB
    from scripts.simplot import AXIS, FAIL, GRID, PAGE, SMALL, _key, _results

STOPS = ((0.0, (20, 30, 120)), (0.25, (0, 150, 220)), (0.5, (40, 180, 80)), (0.75, (250, 210, 40)), (1.0, (200, 30, 30)))
MAX_CELLS = {"pattern": 49, "field": 61}
VIEW = (math.radians(35), math.radians(24))  # azimuth, elevation of the fixed picture


def colour(t):
    """Blue (low) to red (high) for t in 0..1."""
    t = min(max(t, 0.0), 1.0)
    for (a, ca), (b, cb) in zip(STOPS, STOPS[1:]):
        if t <= b:
            k = (t - a) / (b - a)
            return "#%02X%02X%02X" % tuple(round(ca[i] + k * (cb[i] - ca[i])) for i in range(3))
    return "#C81E1E"


def is_sphere(x_name, curves):
    """True for a theta / phi / gain table."""
    names = [k.lower() for k in curves]
    return x_name.lower().startswith("theta") and len(names) >= 2 and names[0].startswith("phi")


def grid(first, second, values, kind):
    """(a values, b values, matrix[a][b]) of a complete grid given as three columns; thinned when large."""
    a_all, b_all = sorted(set(first)), sorted(set(second))
    cells = {(a, b): v for a, b, v in zip(first, second, values)}
    if len(a_all) < 3 or len(b_all) < 3 or len(cells) != len(a_all) * len(b_all):
        raise ValueError(f"The table is not a complete grid: {len(a_all)} x {len(b_all)} positions, {len(cells)} values. "
                         "Every combination of the first two columns needs one row.")
    limit = MAX_CELLS[kind]
    a = a_all[::-(-len(a_all) // limit)]
    b = b_all[::-(-len(b_all) // limit)]
    if a[-1] != a_all[-1]:
        a.append(a_all[-1])
    if b[-1] != b_all[-1]:
        b.append(b_all[-1])
    return a, b, [[cells[(i, j)] for j in b] for i in a]


def _camera(az, el):
    right = (-math.sin(az), math.cos(az), 0.0)
    up = (-math.cos(az) * math.sin(el), -math.sin(az) * math.sin(el), math.cos(el))
    near = (math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el))
    return lambda p: (sum(a * b for a, b in zip(p, right)), -sum(a * b for a, b in zip(p, up)), sum(a * b for a, b in zip(p, near)))


def _bar(d, x, y, height, top, low, unit):
    steps = 40
    for i in range(steps):
        d.items.append(("poly", [(x, y + height * i / steps), (x + 5, y + height * i / steps),
                                 (x + 5, y + height * (i + 1) / steps + 0.05), (x, y + height * (i + 1) / steps + 0.05)], colour(1 - i / steps)))
    for k in range(4):
        d.text(x + 7, y + height * k / 3 + 0.6, f"{top - (top - low) * k / 3:.3g} {unit}".strip(), SMALL, MUTED, False, "start")


def layout_balloon(x_name, first, curves, title, min_peak=None):
    """Page with the 3D radiation pattern; returns (drawing, limit rows, data for the turning view)."""
    names = list(curves)
    thetas, phis, gain = grid(first, curves[names[0]], curves[names[1]], "pattern")
    if thetas[0] < -0.5 or thetas[-1] > 180.5 or phis[-1] - phis[0] > 360.5:
        raise ValueError("Expected theta from 0 to 180 and phi over at most 360 degrees.")
    peak, ti, pi = max(((gain[i][j], -i, -j) for i in range(len(thetas)) for j in range(len(phis))))
    ti, pi = -ti, -pi
    low = min(min(row) for row in gain)
    top = 5 * math.ceil(peak / 5)
    floor = top - 30
    rows = [] if min_peak is None else [(f"peak gain > {min_peak:g} dBi", f"{peak:.3g} dBi", peak > min_peak)]
    width, _ = PAGES[PAGE]
    d = Drawing()
    d.text(MARGIN, MARGIN + 4, "RADIATION PATTERN 3D", 3.6, INK, True, "start")
    d.text(MARGIN, MARGIN + 10, f"{title} · theta {thetas[0]:g}° to {thetas[-1]:g}° · phi {phis[0]:g}° to {phis[-1]:g}° · "
           f"{len(thetas)} x {len(phis)} points · {names[1]} in dBi", SUB, MUTED, False, "start")
    radius, cx, cy = 54, MARGIN + 70, MARGIN + 82
    see = _camera(*VIEW)

    def at(i, j):
        r = min(max((gain[i][j] - floor) / 30, 0.0), 1.0)
        t, p = math.radians(thetas[i]), math.radians(phis[j])
        return see((r * math.sin(t) * math.cos(p), r * math.sin(t) * math.sin(p), r * math.cos(t)))
    for name, axis in (("X (phi 0°)", (1.2, 0, 0)), ("Y (phi 90°)", (0, 1.2, 0)), ("Z (theta 0°)", (0, 0, 1.2))):
        x, y, _ = see(axis)
        d.line([(cx, cy), (cx + radius * x, cy + radius * y)], AXIS, 0.3)
        d.text(cx + radius * x * 1.07, cy + radius * y * 1.07, name, SMALL, MUTED)
    quads = []
    for i in range(len(thetas) - 1):
        for j in range(len(phis) - 1):
            corners = [at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)]
            mean = (gain[i][j] + gain[i + 1][j] + gain[i + 1][j + 1] + gain[i][j + 1]) / 4
            quads.append((sum(c[2] for c in corners), [(cx + radius * c[0], cy + radius * c[1]) for c in corners], mean))
    for _, points, mean in sorted(quads, key=lambda q: q[0]):
        d.items.append(("poly", points, colour((mean - floor) / 30)))
        d.line(points + points[:1], "#1F2937", 0.04)
    left = cx + radius + 30
    _bar(d, left, MARGIN + 24, 50, top, floor, "dBi")
    x = left + 32
    d.text(x, MARGIN + 24, "MEASURED", SMALL, MUTED, True, "start")
    d.text(x, MARGIN + 30, f"peak {peak:.3g} dBi at theta {thetas[ti]:g}°, phi {phis[pi]:g}°", SUB, INK, True, "start")
    d.text(x, MARGIN + 35, f"lowest {low:.3g} dBi · front to lowest {peak - low:.3g} dB", SUB, MUTED, False, "start")
    d.text(x, MARGIN + 46, "LIMITS", SMALL, MUTED, True, "start")
    _results(d, x, MARGIN + 51, rows, width - MARGIN - x)
    d.text(left, MARGIN + 84, f"Distance from the centre and colour: gain. Outer {top:g} dBi, centre {floor:g} dBi or less.", SMALL, MUTED, False, "start")
    d.text(left, MARGIN + 88, "Turn it with the mouse in the analysis report (analysis-report).", SMALL, MUTED, False, "start")
    view = {"kind": "pattern", "a": thetas, "b": phis, "v": [[round(v, 2) for v in row] for row in gain], "top": top, "low": floor, "unit": "dBi"}
    return d, rows, view


def layout_field(x_name, first, curves, title, unit="", limit=None):
    """Page with a field, current or temperature map seen from above; returns (drawing, limit rows, view data)."""
    names = list(curves)
    if len(names) < 2:
        raise ValueError("The table needs three columns: x, y (mm) and the value.")
    xs, ys, value = grid(first, curves[names[0]], curves[names[1]], "field")
    top, tx, ty = max((value[i][j], xs[i], ys[j]) for i in range(len(xs)) for j in range(len(ys)))
    low = min(min(row) for row in value)
    span = (top - low) or 1.0
    rows = [] if limit is None else [(f"{names[1]} < {limit:g} {unit}".strip(), f"{top:.3g} {unit}".strip(), top < limit)]
    width, _ = PAGES[PAGE]
    d = Drawing()
    d.text(MARGIN, MARGIN + 4, "FIELD MAP", 3.6, INK, True, "start")
    d.text(MARGIN, MARGIN + 10, f"{title} · {xs[-1] - xs[0]:g} x {ys[-1] - ys[0]:g} mm · {len(xs)} x {len(ys)} points · {names[1]}",
           SUB, MUTED, False, "start")
    scale = min(150 / (xs[-1] - xs[0]), 118 / (ys[-1] - ys[0]))
    box = Box(MARGIN + 10, MARGIN + 20, (xs[-1] - xs[0]) * scale, (ys[-1] - ys[0]) * scale)

    def edge(values, k):
        return values[0] if k <= 0 else values[-1] if k >= len(values) else (values[k - 1] + values[k]) / 2
    for i in range(len(xs)):
        for j in range(len(ys)):
            x0, x1 = (box.x + (edge(xs, k) - xs[0]) * scale for k in (i, i + 1))
            y0, y1 = (box.y + (edge(ys, k) - ys[0]) * scale for k in (j, j + 1))
            d.items.append(("poly", [(x0, y0), (x1 + 0.05, y0), (x1 + 0.05, y1 + 0.05), (x0, y1 + 0.05)], colour((value[i][j] - low) / span)))
    d.line([(box.x, box.y), (box.x + box.w, box.y), (box.x + box.w, box.y + box.h), (box.x, box.y + box.h), (box.x, box.y)], AXIS, 0.3)
    for k in range(5):
        d.text(box.x + box.w * k / 4, box.y + box.h + 4, f"{xs[0] + (xs[-1] - xs[0]) * k / 4:g}", SMALL, MUTED)
        d.text(box.x - 2, box.y + box.h * k / 4 + 0.6, f"{ys[0] + (ys[-1] - ys[0]) * k / 4:g}", SMALL, MUTED, False, "end")
    d.text(box.x + box.w / 2, box.y + box.h + 8.5, f"{x_name} (mm)", SMALL, MUTED)
    mx, my = box.x + (tx - xs[0]) * scale, box.y + (ty - ys[0]) * scale
    d.line([(mx - 2, my), (mx + 2, my)], INK, 0.3)
    d.line([(mx, my - 2), (mx, my + 2)], INK, 0.3)
    left = box.x + box.w + 14
    _bar(d, left, box.y, 50, top, low, unit)
    x = left + 34
    d.text(x, box.y, "MEASURED", SMALL, MUTED, True, "start")
    d.text(x, box.y + 6, f"highest {top:.3g} {unit}".strip() + f" at x {tx:g}, y {ty:g} mm (cross)", SUB, INK, True, "start")
    mean = sum(sum(row) for row in value) / (len(xs) * len(ys))
    d.text(x, box.y + 11, f"lowest {low:.3g} · mean {mean:.3g} {unit}".strip(), SUB, MUTED, False, "start")
    d.text(x, box.y + 22, "LIMITS", SMALL, MUTED, True, "start")
    _results(d, x, box.y + 27, rows, width - MARGIN - x)
    d.text(left, box.y + 60, "Turn it with the mouse in the analysis report (analysis-report).", SMALL, MUTED, False, "start")
    view = {"kind": "field", "a": xs, "b": ys, "v": [[float(f"{v:.4g}") for v in row] for row in value], "top": top, "low": low, "unit": unit}
    return d, rows, view


VIEWER = """(function(){var S=%s;function col(t){t=Math.min(Math.max(t,0),1);for(var i=1;i<S.length;i++)if(t<=S[i][0]){
var k=(t-S[i-1][0])/(S[i][0]-S[i-1][0]),a=S[i-1][1],b=S[i][1];return'rgb('+[0,1,2].map(function(n){return Math.round(a[n]+k*(b[n]-a[n]))})+')'}return'rgb(200,30,30)'}
document.querySelectorAll('canvas.v3').forEach(function(c){var D=JSON.parse(c.getAttribute('data-d')),g=c.getContext('2d'),az=.61,el=.42,zoom=1,
A=D.a,B=D.b,V=D.v,span=(D.top-D.low)||1,P=[],sx=A[A.length-1]-A[0],sy=B[B.length-1]-B[0],m=Math.max(sx,sy);
for(var i=0;i<A.length;i++){P.push([]);for(var j=0;j<B.length;j++){var t=Math.min(Math.max((V[i][j]-D.low)/span,0),1);
if(D.kind=='pattern'){var h=A[i]*Math.PI/180,p=B[j]*Math.PI/180;P[i].push([t*Math.sin(h)*Math.cos(p),t*Math.sin(h)*Math.sin(p),t*Math.cos(h),t])}
else P[i].push([((A[i]-A[0])-sx/2)/m*1.7,-((B[j]-B[0])-sy/2)/m*1.7,t*.45-.2,t])}}
function draw(){var w=c.width,hh=c.height,R=[-Math.sin(az),Math.cos(az),0],U=[-Math.cos(az)*Math.sin(el),-Math.sin(az)*Math.sin(el),Math.cos(el)],
N=[Math.cos(az)*Math.cos(el),Math.sin(az)*Math.cos(el),Math.sin(el)],k=hh*.42*zoom;
function pr(q){return[w/2+k*(q[0]*R[0]+q[1]*R[1]+q[2]*R[2]),hh/2-k*(q[0]*U[0]+q[1]*U[1]+q[2]*U[2]),q[0]*N[0]+q[1]*N[1]+q[2]*N[2]]}
g.clearRect(0,0,w,hh);g.font='14px Arial';g.fillStyle='#5B6572';g.strokeStyle='#8A93A3';g.lineWidth=1;
if(D.kind=='pattern')[['X',[1.2,0,0]],['Y',[0,1.2,0]],['Z',[0,0,1.2]]].forEach(function(a){var o=pr([0,0,0]),e=pr(a[1]);g.beginPath();g.moveTo(o[0],o[1]);g.lineTo(e[0],e[1]);g.stroke();g.fillText(a[0],e[0]+4,e[1]-4)});
var Q=[];for(var i=0;i<A.length-1;i++)for(var j=0;j<B.length-1;j++){var q=[P[i][j],P[i+1][j],P[i+1][j+1],P[i][j+1]],s=q.map(pr);
Q.push([s[0][2]+s[1][2]+s[2][2]+s[3][2],s,(q[0][3]+q[1][3]+q[2][3]+q[3][3])/4])}
Q.sort(function(a,b){return a[0]-b[0]});g.strokeStyle='rgba(31,41,55,.25)';g.lineWidth=.5;
Q.forEach(function(q){g.beginPath();g.moveTo(q[1][0][0],q[1][0][1]);for(var n=1;n<4;n++)g.lineTo(q[1][n][0],q[1][n][1]);g.closePath();g.fillStyle=col(q[2]);g.fill();g.stroke()})}
var down=null;c.addEventListener('pointerdown',function(e){down=[e.clientX,e.clientY];c.setPointerCapture(e.pointerId)});
c.addEventListener('pointerup',function(){down=null});c.addEventListener('pointermove',function(e){if(!down)return;az-=(e.clientX-down[0])*.01;
el=Math.min(Math.max(el+(e.clientY-down[1])*.01,-1.5),1.5);down=[e.clientX,e.clientY];draw()});
c.addEventListener('wheel',function(e){e.preventDefault();zoom=Math.min(Math.max(zoom*(e.deltaY<0?1.1:.9),.4),4);draw()},{passive:false});draw()})})();""" \
    % [[t, list(rgb)] for t, rgb in STOPS]
