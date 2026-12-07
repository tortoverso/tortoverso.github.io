# "O paradoxo da IA" - video vertical 1080x1920, 30 fps, 40 s, 3D low-poly.
# Uso:
#   blender -b -P paradoxo_ia.py -- previa        (1 quadro por cena, 720x1280)
#   blender -b -P paradoxo_ia.py -- final         (todos os quadros, 1080x1920)
import bpy, math, sys, os, random
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
MODE = argv[0] if argv else "previa"
BASE = os.path.dirname(os.path.abspath(__file__))
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.render.fps = 30
scn.frame_start, scn.frame_end = 1, 1200
COL = scn.collection
FONT = bpy.data.fonts.load(FONT_PATH)

# Intervalos de cada cena (quadros) e deslocamento X de cada cenario
S = [(1, 240), (241, 480), (481, 720), (721, 1020), (1021, 1200)]
OX = [0, 100, 200, 300, 400]


# ---------------------------------------------------------------- utilidades
def c(h):
    """hex sRGB -> RGB linear"""
    out = []
    for i in (0, 2, 4):
        v = int(h[i:i + 2], 16) / 255
        out.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return tuple(out)


MATS = {}


def mat(hexc, emit=0.0, rough=0.85):
    key = (hexc, emit)
    if key in MATS:
        return MATS[key]
    m = bpy.data.materials.new("m_" + hexc)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c(hexc), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Specular IOR Level"].default_value = 0.2
    if emit:
        b.inputs["Emission Color"].default_value = (*c(hexc), 1)
        b.inputs["Emission Strength"].default_value = emit
    MATS[key] = m
    return m


def flat(hexc, alpha=1.0):
    """material de cor pura (emissao), usado em textos e placas da tela"""
    key = ("flat", hexc, alpha)
    if key in MATS:
        return MATS[key]
    m = bpy.data.materials.new("f_" + hexc)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*c(hexc), 1)
    if alpha < 1:
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        mix.inputs[0].default_value = alpha
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs[0])
        m.blend_method = "BLEND"
    else:
        nt.links.new(em.outputs[0], out.inputs[0])
    MATS[key] = m
    return m


def empty(name, loc=(0, 0, 0), parent=None, rot=(0, 0, 0)):
    o = bpy.data.objects.new(name, None)
    COL.objects.link(o)
    o.parent = parent
    o.location = loc
    o.rotation_euler = rot
    return o


def _finish(o, name, m, loc, rot, parent, scale=None):
    o.name = name
    if scale:
        o.scale = scale
    o.rotation_euler = rot
    o.location = loc
    if m:
        o.data.materials.append(m)
    o.parent = parent
    for p in o.data.polygons:
        p.use_smooth = False
    return o


def box(name, m, loc, size, parent=None, rot=(0, 0, 0), bottom=False):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.active_object
    if bottom:  # origem na base (para barras que crescem)
        for v in o.data.vertices:
            v.co.z += 0.5
    return _finish(o, name, m, loc, rot, parent, size)


def cyl(name, m, loc, r, depth, verts=8, parent=None, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth)
    return _finish(bpy.context.active_object, name, m, loc, rot, parent)


def cone(name, m, loc, r, depth, verts=8, parent=None, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, depth=depth)
    return _finish(bpy.context.active_object, name, m, loc, rot, parent)


def ico(name, m, loc, r, parent=None, sub=1):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=r)
    return _finish(bpy.context.active_object, name, m, loc, (0, 0, 0), parent)


def ball(name, m, loc, r, parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=r)
    return _finish(bpy.context.active_object, name, m, loc, (0, 0, 0), parent)


def K(o, f, loc=None, rot=None, sc=None):
    if loc is not None:
        o.location = loc
        o.keyframe_insert("location", frame=f)
    if rot is not None:
        o.rotation_euler = rot
        o.keyframe_insert("rotation_euler", frame=f)
    if sc is not None:
        o.scale = (sc, sc, sc) if isinstance(sc, (int, float)) else sc
        o.keyframe_insert("scale", frame=f)


def Kr(o, f, idx, val):
    o.rotation_euler[idx] = val
    o.keyframe_insert("rotation_euler", index=idx, frame=f)


def linear(o):
    if o.animation_data and o.animation_data.action:
        for fc in o.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"


def pop(o, f, s=1.0, dur=8):
    K(o, f, sc=0.0)
    K(o, f + int(dur * 0.6), sc=s * 1.18)
    K(o, f + dur, sc=s)


def unpop(o, f, s=1.0, dur=6):
    K(o, f, sc=s)
    K(o, f + dur, sc=0.0)


def swing(piv, idx, f0, f1, base, amp, period):
    half = max(1, period // 2)
    sign = 1
    for f in range(f0, f1 + 1, half):
        Kr(piv, f, idx, base + amp * sign)
        sign = -sign


def rrect(name, w, h, r, m, parent=None, loc=(0, 0, 0), seg=5):
    pts = []
    for cx, cy, a0 in [(w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90),
                       (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)]:
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a), 0))
    me = bpy.data.meshes.new(name)
    me.from_pydata(pts, [], [list(range(len(pts)))])
    o = bpy.data.objects.new(name, me)
    COL.objects.link(o)
    me.materials.append(m)
    o.parent = parent
    o.location = loc
    return o


def text_block(name, body, size, txt_m, plate_m, parent, loc=(0, 0, 0), rot=(0, 0, 0),
               maxw=None, pad=(0.5, 0.35), radius=0.25, screen=False):
    """grupo com texto centralizado + placa arredondada atras"""
    g = empty(name, loc, parent, rot)
    cu = bpy.data.curves.new(name + "_txt", "FONT")
    cu.body = body
    cu.font = FONT
    cu.size = size
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.space_line = 0.95
    t = bpy.data.objects.new(name + "_txt", cu)
    COL.objects.link(t)
    t.data.materials.append(txt_m)
    t.parent = g
    bpy.context.view_layer.update()
    bb = [Vector(v) for v in t.bound_box]
    mn = Vector((min(v.x for v in bb), min(v.y for v in bb), 0))
    mx = Vector((max(v.x for v in bb), max(v.y for v in bb), 0))
    w, h = mx.x - mn.x, mx.y - mn.y
    k = 1.0
    if maxw and w > maxw:
        k = maxw / w
    t.scale = (k, k, k)
    t.location = (-(mn.x + mx.x) / 2 * k, -(mn.y + mx.y) / 2 * k, 0.01)
    objs = [t]
    if plate_m:
        p = rrect(name + "_placa", w * k + pad[0] * 2, h * k + pad[1] * 2, radius, plate_m, g)
        objs.append(p)
    if screen:
        for o in objs:
            o.visible_shadow = False
            o.visible_diffuse = False
            o.visible_glossy = False
    return g


# ------------------------------------------------------------- personagens
SKIN = "F2C9A0"


def mouth(head, mood, m):
    y, z = -0.315, 0.2
    if mood == "neutro":
        box("boca", m, (0, y, z), (0.16, 0.04, 0.035), head)
        return
    dz, b = (0.035, 0.6) if mood == "feliz" else (-0.035, -0.6)
    box("boca", m, (0, y, z), (0.09, 0.04, 0.035), head)
    box("boca_d", m, (0.075, y + 0.01, z + dz * 0.6), (0.07, 0.04, 0.035), head, rot=(0, -b, 0))
    box("boca_e", m, (-0.075, y + 0.01, z + dz * 0.6), (0.07, 0.04, 0.035), head, rot=(0, b, 0))


def person(name, loc, kind="func", mood="neutro", rotz=0.0):
    root = empty(name, loc, rot=(0, 0, rotz))
    if kind == "func":
        body_m, leg_m = mat("3D7DE0"), mat("23407A")
    else:
        body_m, leg_m = mat("F28C28"), mat("3A3A44")
    legs = []
    for s in (-1, 1):
        lp = empty(name + "_pernaP", (s * 0.16, 0, 0.62), root)
        box(name + "_perna", leg_m, (0, 0, -0.31), (0.2, 0.22, 0.62), lp)
        legs.append(lp)
    cyl(name + "_tronco", body_m, (0, 0, 1.0), 0.36, 0.8, 8, root)
    if kind == "emp":
        box(name + "_camisa", mat("FFFFFF"), (0, -0.31, 1.12), (0.22, 0.06, 0.52), root)
        box(name + "_gravata", mat("B3202A"), (0, -0.345, 1.08), (0.08, 0.04, 0.44), root)
        box(name + "_lapela", body_m, (0, -0.30, 0.76), (0.4, 0.06, 0.12), root)
    arms = []
    for s in (-1, 1):
        ap = empty(name + "_bracoP", (s * 0.46, 0, 1.3), root)
        box(name + "_braco", body_m, (0, 0, -0.3), (0.16, 0.16, 0.62), ap)
        ico(name + "_mao", mat(SKIN), (0, 0, -0.64), 0.1, ap)
        arms.append(ap)
    head = empty(name + "_cabecaP", (0, 0, 1.4), root)
    ico(name + "_cabeca", mat(SKIN), (0, 0, 0.32), 0.34, head)
    if kind == "emp":  # cabelo
        hair = ico(name + "_cabelo", mat("4A3020"), (0, 0.05, 0.45), 0.31, head)
        hair.scale = (1.05, 1.0, 0.75)
    for s in (-1, 1):
        ball(name + "_olho", mat("1A1A1A"), (s * 0.12, -0.28, 0.38), 0.055, head)
    mouth(head, mood, mat("6B2A2A"))
    return dict(root=root, aE=arms[0], aD=arms[1], pE=legs[0], pD=legs[1], head=head)


def walk(p, f0, f1, p0, p1, period=16, arms=True):
    K(p["root"], f0, loc=p0)
    K(p["root"], f1, loc=p1)
    for fc in p["root"].animation_data.action.fcurves:
        if fc.data_path == "location":
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
    swing(p["pE"], 0, f0, f1, 0, 0.45, period)
    swing(p["pD"], 0, f0, f1, 0, -0.45, period)
    Kr(p["pE"], f1 + 4, 0, 0)
    Kr(p["pD"], f1 + 4, 0, 0)
    if arms:
        swing(p["aE"], 0, f0, f1, 0, -0.4, period)
        swing(p["aD"], 0, f0, f1, 0, 0.4, period)
        Kr(p["aE"], f1 + 4, 0, 0)
        Kr(p["aD"], f1 + 4, 0, 0)


def robot(name, loc, rotz=0.0):
    root = empty(name, loc, rot=(0, 0, rotz))
    grey, dark, glow = mat("A7B0BA", rough=0.5), mat("5B636B"), mat("39E5FF", emit=4)
    box(name + "_base", dark, (0, 0, 0.2), (0.7, 0.55, 0.3), root)
    for s in (-1, 1):
        cyl(name + "_roda", mat("2E3238"), (s * 0.3, 0, 0.15), 0.15, 0.12, 8, root, rot=(0, math.pi / 2, 0))
    box(name + "_corpo", grey, (0, 0, 0.85), (0.82, 0.56, 0.9), root)
    box(name + "_painel", glow, (0, -0.285, 0.9), (0.42, 0.02, 0.16), root)
    head = empty(name + "_cabecaP", (0, 0, 1.3), root)
    box(name + "_cabeca", grey, (0, 0, 0.27), (0.62, 0.5, 0.46), head)
    for s in (-1, 1):
        box(name + "_olho", glow, (s * 0.14, -0.255, 0.3), (0.13, 0.02, 0.09), head)
    cyl(name + "_antena", dark, (0, 0, 0.62), 0.025, 0.25, 6, head)
    ball(name + "_luz", mat("FF4040", emit=5), (0, 0, 0.77), 0.06, head)
    arms = []
    for s in (-1, 1):
        ap = empty(name + "_bracoP", (s * 0.5, 0, 1.15), root)
        box(name + "_braco", dark, (0, 0, -0.28), (0.15, 0.15, 0.58), ap)
        box(name + "_garra", grey, (0, 0, -0.6), (0.2, 0.2, 0.12), ap)
        arms.append(ap)
    return dict(root=root, aE=arms[0], aD=arms[1], head=head)


# --------------------------------------------------------------- cenarios
def room(ox, floor_hex, wall_hex, wall_y=5.0):
    box(f"chao{ox}", mat(floor_hex), (ox, 0, -0.05), (30, 30, 0.1))
    box(f"parede{ox}", mat(wall_hex), (ox, wall_y + 0.1, 6), (30, 0.2, 12))
    box(f"rodape{ox}", mat("8D99AE"), (ox, wall_y - 0.02, 0.15), (30, 0.06, 0.3))


def crate(name, loc, s=0.32, parent=None):
    o = box(name, mat("C8925A"), loc, (s, s, s), parent)
    box(name + "_fita", mat("8E5F33"), (0, -0.505, 0), (1.01, 0.02, 0.18), o)
    return o


def chart(prefix, ox, heights, z0=3.2, y=4.95):
    box(prefix + "_quadro", mat("FFFFFF", emit=0.15), (ox, y, z0 + 1.35), (4.4, 0.1, 3.0))
    box(prefix + "_moldura", mat("2B2D42"), (ox, y + 0.04, z0 + 1.35), (4.6, 0.1, 3.2))
    box(prefix + "_eixoX", mat("2B2D42"), (ox, y - 0.07, z0 - 0.02), (3.8, 0.04, 0.05))
    box(prefix + "_eixoY", mat("2B2D42"), (ox - 1.9, y - 0.07, z0 + 1.2), (0.05, 0.04, 2.5))
    text_block(prefix + "_lucro", "LUCRO", 0.32, flat("2B2D42"), None, None,
               (ox - 1.05, y - 0.08, z0 + 2.55), (math.pi / 2, 0, 0))
    bars = []
    for i, h in enumerate(heights):
        b = box(f"{prefix}_barra{i}", mat("2EC27E"), (ox - 1.35 + i * 0.9, y - 0.1, z0),
                (0.6, 0.12, 1.0), bottom=True)
        b.scale.z = h
        bars.append(b)
    return bars


def arrow(name, loc, color, angle):
    g = empty(name, loc, rot=(0, angle, 0))
    m = mat(color, emit=0.6)
    box(name + "_haste", m, (0, 0, 0.55), (0.18, 0.1, 1.1), g)
    cone(name + "_ponta", m, (0, 0, 1.25), 0.36, 0.5, 4, g, rot=(0, 0, math.pi / 4))
    return g


# ===== CENA 1 - A IA chega ================================================
def cena1():
    ox, (f0, f1) = OX[0], S[0]
    room(ox, "D6DCE5", "F4E9D8")
    for wx in (-3, 0, 3):  # janelas
        box(f"janela{wx}", mat("9ED8F5", emit=0.3), (ox + wx, 4.98, 4.2), (1.8, 0.05, 1.3))
    text_block("placa_fab", "FÁBRICA", 0.55, flat("FFFFFF"), mat("2B2D42"), None,
               (ox, 4.95, 6.2), (math.pi / 2, 0, 0))
    xs = [-3.0, -1.5, 0.0]
    for i, x in enumerate(xs + [1.6]):
        box(f"banc{i}", mat("8B5E3C"), (ox + x, 1.2, 0.45), (1.3, 0.8, 0.9))
        box(f"banc{i}_tampo", mat("3AA6A0"), (ox + x, 1.2, 0.92), (1.36, 0.86, 0.06))
    workers = []
    for i, x in enumerate(xs):
        p = person(f"f1_{i}", (ox + x, 1.95, 0), "func", "neutro")
        for a in (p["aE"], p["aD"]):
            a.rotation_euler.x = -0.9
        swing(p["aE"], 0, f0, f1, -0.9, 0.22, 44 + i * 4)
        swing(p["aD"], 0, f0 + 10, f1, -0.9, -0.22, 44 + i * 4)
        Kr(p["head"], 95 + i * 6, 2, 0.0)
        Kr(p["head"], 110 + i * 6, 2, 0.55)
        workers.append(p)
        for j, fr in enumerate((70 + i * 20, 180 + i * 15)):
            cb = crate(f"cx1_{i}_{j}", (ox + x + 0.38, 1.2, 1.11 + j * 0.33))
            pop(cb, fr)
    r = robot("robo1", (ox + 6.5, 1.95, 0), rotz=-math.pi / 2)
    K(r["root"], 18, loc=(ox + 6.5, 1.95, 0), rot=(0, 0, -math.pi / 2))
    K(r["root"], 66, loc=(ox + 1.6, 1.95, 0), rot=(0, 0, -math.pi / 2))
    K(r["root"], 76, rot=(0, 0, 0))
    swing(r["aE"], 0, 80, f1, -0.9, 0.45, 4)
    swing(r["aD"], 0, 82, f1, -0.9, -0.45, 4)
    Kr(r["head"], 80, 2, 0)
    n = 0
    for lvl in range(12):
        for col in range(2):
            cb = crate(f"cx1r_{n}", (ox + 2.5 + col * 0.36, 1.2, 0.16 + lvl * 0.33))
            pop(cb, 84 + n * 6, dur=5)
            n += 1


# ===== CENA 2 - Os empresarios comemoram ==================================
def cena2():
    ox, (f0, f1) = OX[1], S[1]
    room(ox, "C9A27E", "E3F0FA")
    final = [0.45, 0.9, 1.4, 2.0]
    bars = chart("g2", ox, final)
    for i, b in enumerate(bars):
        K(b, f0, sc=(1, 1, 0.02))
        K(b, f0 + 12 + i * 14, sc=(1, 1, 0.02))
        K(b, f0 + 32 + i * 14, sc=(1, 1, final[i]))
    a = arrow("seta2", (ox + 0.2, 4.75, 3.7), "2EC27E", math.radians(40))
    pop(a, f0 + 90, dur=10)
    for i, x in enumerate((-1.6, 0.0, 1.6)):
        p = person(f"e2_{i}", (ox + x, 1.9, 0), "emp", "feliz")
        st = f0 + 10 + i * 4
        for k, f in enumerate(range(st, f1 + 1, 16)):
            K(p["root"], f, loc=(ox + x, 1.9, 0))
            K(p["root"], f + 8, loc=(ox + x, 1.9, 0.35))
        Kr(p["aE"], st, 1, 0)
        Kr(p["aD"], st, 1, 0)
        swing(p["aE"], 1, st + 6, f1, 2.5, 0.3, 16)
        swing(p["aD"], 1, st + 6, f1, -2.5, -0.3, 16)
    for i in range(26):
        x = random.uniform(-3.3, 3.3)
        y = random.uniform(0.2, 2.8)
        f = f0 + 40 + int(i * 7.5)
        co = cyl(f"moeda{i}", mat("F5C518", emit=0.25, rough=0.35), (ox + x, y, 7), 0.25, 0.07, 12,
                 rot=(math.pi / 2, 0, 0))
        pop(co, f, dur=4)
        K(co, f, loc=(ox + x, y, 7.5), rot=(math.pi / 2, 0, 0))
        K(co, f + 18, loc=(ox + x, y, 0.26))
        K(co, f + 22, loc=(ox + x, y, 0.45))
        K(co, f + 26, loc=(ox + x, y, 0.26), rot=(math.pi / 2, 0, 4 * math.pi))
    for i in range(3):
        x0 = 0.6 + i * 1.3
        p = person(f"f2_{i}", (ox + x0, -1.0, 0), "func", "triste", rotz=-math.pi / 2)
        for a in (p["aE"], p["aD"]):
            a.rotation_euler.x = -1.25
        crate(f"cx2_{i}", (0, -0.55, 1.05), 0.55, p["root"])
        ws = f0 + 40 + i * 22
        walk(p, ws, ws + 150, (ox + x0, -1.0, 0), (ox + x0 - 9.5, -1.0, 0), arms=False)


# ===== CENA 3 - Ninguem tem dinheiro ======================================
def cena3():
    ox, (f0, f1) = OX[2], S[2]
    box("rua3", mat("5C6370"), (ox, 0, -0.05), (40, 40, 0.1))
    box("calcada3", mat("C9CDD4"), (ox, 2.3, 0.05), (40, 2.4, 0.1))
    for i, (x, h, col) in enumerate([(-7, 6, "B8C0FF"), (-3.5, 7.5, "FFC8DD"), (0.5, 5.5, "CDEAC0"),
                                     (4, 8, "FFE5B4"), (7.5, 6.5, "BDE0FE")]):
        box(f"predio{i}", mat(col), (ox + x, 11, h / 2), (3.2, 2, h))
    shops = [(-2.7, "F49AC1", "PADARIA"), (0, "8FD694", "ROUPAS"), (2.7, "FFD166", "MERCADO")]
    for i, (x, col, nome) in enumerate(shops):
        X = ox + x
        box(f"loja{i}", mat(col), (X, 4.25, 1.6), (2.5, 1.6, 3.2))
        box(f"loja{i}_teto", mat("6D597A"), (X, 4.2, 3.27), (2.65, 1.75, 0.14))
        for k in range(5):
            stripe = "E63946" if k % 2 == 0 else "FFFFFF"
            box(f"toldo{i}_{k}", mat(stripe), (X - 1.0 + k * 0.5, 3.15, 2.35), (0.5, 0.75, 0.06),
                rot=(-0.45, 0, 0))
        text_block(f"nome{i}", nome, 0.24, flat("2B2D42"), mat("FFFFFF"), None,
                   (X, 3.43, 2.92), (math.pi / 2, 0, 0), pad=(0.15, 0.08), radius=0.06)
        box(f"porta{i}", mat("4A3B30"), (X - 0.5, 3.44, 0.85), (0.8, 0.04, 1.6))
        box(f"vitrine{i}", mat("7FB8D6", emit=0.15, rough=0.3), (X + 0.6, 3.44, 1.25), (0.85, 0.04, 0.9))
        g = text_block(f"fechado{i}", "FECHADO", 0.2, flat("FFFFFF"), mat("D62828"), None,
                       (X - 0.5, 3.38, 1.2), (math.pi / 2, 0, 0), pad=(0.12, 0.1), radius=0.06)
        swing(g, 1, f0 + i * 5, f1, 0.0, 0.09, 30)
    for i, x in enumerate((-4.3, 4.3)):
        cyl(f"tronco{i}", mat("7A4A26"), (ox + x, 2.4, 0.6), 0.12, 1.2, 6)
        cone(f"copa{i}", mat("3FA34D"), (ox + x, 2.4, 1.9), 0.75, 1.8, 7)
    for i, x in enumerate((-2.4, -0.8, 0.8, 2.4)):
        p = person(f"f3_{i}", (ox + x, 0.6, 0), "func", "triste")
        for a in (p["aE"], p["aD"]):
            a.rotation_euler.x = -1.0
        w = empty(f"carteira{i}", (0, -0.62, 1.0), p["root"])
        for s in (-1, 1):
            box(f"cart{i}_{s}", mat("7A4A26"), (s * 0.14, 0, 0), (0.28, 0.04, 0.24), w, rot=(0, 0, s * 0.35))
            box(f"cart{i}_in{s}", mat("C4A484"), (s * 0.14, -0.025, 0), (0.22, 0.01, 0.18), w, rot=(0, 0, s * 0.35))
        Kr(p["head"], f0, 0, 0.0)
        Kr(p["head"], f0 + 20, 0, 0.3)
        swing(w, 1, f0 + 30 + i * 9, f1, 0, 0.25, 22)
        swing(p["head"], 2, f0 + 60 + i * 9, f1, 0, 0.25, 26)
        bub = text_block(f"bolha{i}", "R$ 0", 0.3, flat("D62828"), mat("FFFFFF", emit=0.2), None,
                         (ox + x, 0.6, 2.6), (math.pi / 2, 0, 0), pad=(0.15, 0.12), radius=0.12)
        pop(bub, f0 + 40 + i * 14, dur=8)


# ===== CENA 4 - Ninguem compra ============================================
def cena4():
    ox, (f0, f1) = OX[3], S[3]
    room(ox, "EDEDED", "FBE7C6")
    cols = ["E63946", "F4A261", "2A9D8F", "457B9D", "E9C46A", "9B5DE5", "F15BB5", "00BBF9"]
    for u, x in enumerate((-2.5, 0, 2.5)):
        X = ox + x
        box(f"est{u}_fundo", mat("A26B44"), (X, 4.75, 1.3), (2.3, 0.08, 2.6))
        for s in (-1, 1):
            box(f"est{u}_lado{s}", mat("8B5A36"), (X + s * 1.12, 4.45, 1.3), (0.08, 0.65, 2.6))
        for k, z in enumerate((0.15, 0.8, 1.45, 2.1)):
            box(f"est{u}_prat{k}", mat("8B5A36"), (X, 4.45, z), (2.3, 0.65, 0.06))
            for j in range(6):
                cl = random.choice(cols)
                px = X - 0.85 + j * 0.34
                if random.random() < 0.5:
                    box(f"prod{u}{k}{j}", mat(cl), (px, 4.35, z + 0.2), (0.26, 0.26, 0.34))
                else:
                    cyl(f"prod{u}{k}{j}", mat(cl), (px, 4.35, z + 0.19), 0.12, 0.32, 8)
    start = [0.6, 1.1, 1.6, 2.0]
    end = [0.6, 0.45, 0.25, 0.08]
    bars = chart("g4", ox, start, z0=3.3)
    for i, b in enumerate(bars):
        K(b, f0, sc=(1, 1, start[i]))
        K(b, f0 + 60 + i * 25, sc=(1, 1, start[i]))
        K(b, f0 + 80 + i * 25, sc=(1, 1, end[i]))
    a = arrow("seta4", (ox - 0.3, 4.75, 5.2), "E63946", math.radians(140))
    pop(a, f0 + 150, dur=10)
    p = person("e4", (ox - 1.6, 1.2, 0), "emp", "triste", rotz=math.pi / 2)
    walk(p, f0 + 20, f0 + 130, (ox - 1.6, 1.2, 0), (ox + 1.0, 1.2, 0))
    Kr(p["head"], f0 + 20, 2, 0.0)
    Kr(p["head"], f0 + 35, 2, 1.0)
    Kr(p["head"], f0 + 120, 2, 1.0)
    Kr(p["head"], f0 + 140, 2, 0.0)
    Kr(p["root"], f0 + 132, 2, math.pi / 2)
    Kr(p["root"], f0 + 148, 2, 0.0)
    Kr(p["aD"], f0 + 175, 1, 0.0)
    Kr(p["aD"], f0 + 190, 1, -2.7)
    swing(p["head"], 2, f0 + 190, f1, 0, 0.3, 24)
    Kr(p["head"], f0 + 190, 0, 0.0)
    Kr(p["head"], f0 + 200, 0, 0.2)


# ===== CENA 5 - Falencia ==================================================
def cena5():
    ox, (f0, f1) = OX[4], S[4]
    room(ox, "D6DCE5", "E8E1D5", wall_y=6.0)
    for i, x in enumerate((-2.4, 0, 2.4)):
        box(f"b5_{i}", mat("8B5E3C"), (ox + x, 2.6, 0.45), (1.3, 0.8, 0.9))
        box(f"b5_{i}_t", mat("3AA6A0"), (ox + x, 2.6, 0.92), (1.36, 0.86, 0.06))
        r = robot(f"r5_{i}", (ox + x, 3.35, 0))
        swing(r["aE"], 0, f0, f1, -0.9, 0.45, 4)
        swing(r["aD"], 0, f0 + 2, f1, -0.9, -0.45, 4)
        for j in range(4):
            crate(f"cx5_{i}_{j}", (ox + x + 0.35 * (j % 2) - 0.2, 2.6, 1.11 + 0.33 * (j // 2)))
    for s in (-1, 1):  # pilhas de estoque encalhado
        for lvl in range(6):
            for col in range(2):
                crate(f"est5_{s}_{lvl}_{col}", (ox + s * (3.4 + col * 0.36), 3.6, 0.16 + lvl * 0.33))
    # fachada com abertura e porta de enrolar
    dark = mat("4D5A6B")
    box("fach_topo", dark, (ox, 1.2, 9.0), (12, 0.4, 6.0))
    for s in (-1, 1):
        box(f"fach_lado{s}", dark, (ox + s * 5.0, 1.2, 3.0), (2.0, 0.4, 6.0))
    text_block("placa5", "FÁBRICA", 0.55, flat("FFFFFF"), mat("2B2D42"), None,
               (ox, 0.98, 6.7), (math.pi / 2, 0, 0))
    porta = empty("porta5", (ox, 1.45, 9.2))
    box("porta5_chapa", mat("9AA3AD", rough=0.6), (0, 0, 0), (8.2, 0.08, 6.0), porta)
    for k in range(11):
        box(f"porta5_friso{k}", mat("7D8691"), (0, -0.05, -2.7 + k * 0.54), (8.2, 0.04, 0.08), porta)
    K(porta, f0 + 45, loc=(ox, 1.45, 9.2))
    K(porta, f0 + 78, loc=(ox, 1.45, 3.0))
    K(porta, f0 + 83, loc=(ox, 1.45, 3.15))
    K(porta, f0 + 88, loc=(ox, 1.45, 3.0))
    for i, x in enumerate((-1.0, 1.0)):
        p = person(f"e5_{i}", (ox + x, -0.2, 0), "emp", "triste")
        Kr(p["head"], f0, 0, 0.0)
        Kr(p["head"], f0 + 20, 0, 0.0)
        Kr(p["head"], f0 + 35, 0, 0.35)
        Kr(p["root"], f0 + 40, 2, 0.0)
        Kr(p["root"], f0 + 55, 2, (1 if x < 0 else -1) * 0.5)
        Kr(p["aE"], f0, 0, 0.0)
        Kr(p["aD"], f0, 0, 0.0)
    falido = text_block("falido", "FALIDO", 0.75, flat("FFFFFF"), mat("D62828", emit=0.3), None,
                        (ox, 1.3, 3.9), (math.pi / 2, math.radians(-6), 0), pad=(0.35, 0.2), radius=0.12)
    pop(falido, f0 + 92, dur=10)


# ---------------------------------------------------------------- camera
cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 24
cam_data.sensor_fit = "AUTO"
cam_data.sensor_width = 36
cam_data.clip_start = 0.1
cam_data.clip_end = 200
cam = bpy.data.objects.new("cam", cam_data)
COL.objects.link(cam)
scn.camera = cam


def look(l, t):
    return (Vector(t) - Vector(l)).to_track_quat("-Z", "Y").to_euler()


CAMS = [  # (loc inicial, loc final, alvo inicial, alvo final)
    ((-0.4, -9.6, 4.4), (-0.3, -8.6, 4.1), (-0.4, 1.5, 1.9), (-0.3, 1.5, 1.9)),
    ((0, -10.4, 4.8), (0, -9.4, 4.5), (0, 1.5, 2.8), (0, 1.5, 2.8)),
    ((-0.7, -9.8, 4.0), (0.7, -9.8, 4.0), (-0.3, 2.0, 2.0), (0.3, 2.0, 2.0)),
    ((0, -9.6, 4.0), (0, -8.6, 3.9), (0, 2.0, 3.0), (0, 2.0, 3.0)),
    ((0, -8.6, 3.7), (0, -10.4, 4.2), (0, 2.0, 2.8), (0, 2.0, 2.8)),
]
for (f0, f1), ox, (l0, l1, t0, t1) in zip(S, OX, CAMS):
    L0 = (l0[0] + ox, l0[1], l0[2]); L1 = (l1[0] + ox, l1[1], l1[2])
    T0 = (t0[0] + ox, t0[1], t0[2]); T1 = (t1[0] + ox, t1[1], t1[2])
    K(cam, f0, loc=L0, rot=look(L0, T0))
    K(cam, f1, loc=L1, rot=look(L1, T1))
linear(cam)

# ------------------------------------------------------- textos na tela
# grupo preso a camera, 2 m a frente (escala 0.2 = plano de 10 m)
HUD = empty("hud", (0, 0, -2.0), cam)
HUD.scale = (0.2, 0.2, 0.2)
PLATE = flat("1B2440", alpha=0.82)
TITLES = ["1. A IA chega", "2. Os empresários comemoram", "3. Ninguém tem dinheiro",
          "4. Ninguém compra", "5. Falência"]
CAPS = [
    "A IA chegou e faz\no trabalho mais rápido\ne mais barato.",
    "Menos custo, mais lucro.\nDemitir todo mundo\nparece ótimo.",
    "Sem salário,\nninguém tem dinheiro\npara comprar.",
    "Quem vai comprar\no que as empresas\nproduzem?",
]


def hud_text(name, body, size, color, y, fa, fb, maxw=7.6):
    g = text_block(name, body, size, flat(color), PLATE, HUD, (0, y, 0), maxw=maxw,
                   pad=(0.45, 0.32), radius=0.3, screen=True)
    pop(g, fa, dur=9)
    if fb < 1200:
        unpop(g, fb, dur=5)
    return g


for i, (f0, f1) in enumerate(S):
    hud_text(f"titulo{i}", TITLES[i], 0.5, "FFD23F", 6.15, f0 + 2, f1 - 5)
    if i < 4:
        hud_text(f"legenda{i}", CAPS[i], 0.62, "FFFFFF", -4.6, f0 + 14, f1 - 5)
f0, f1 = S[4]
hud_text("legenda4a", "Sem pessoas com renda,\nnão existe mercado.", 0.62, "FFFFFF", -4.6, f0 + 10, f0 + 88)
hud_text("legenda4b", "A pergunta é:\ncomo todos ganham?", 0.82, "FFD23F", -4.4, f0 + 96, 1200)

# --------------------------------------------------------- monta cenas
for fn in (cena1, cena2, cena3, cena4, cena5):
    fn()

# ------------------------------------------------------- luz e render
sun_d = bpy.data.lights.new("sol", "SUN")
sun_d.energy = 2.6
sun_d.angle = math.radians(4)
sun = bpy.data.objects.new("sol", sun_d)
COL.objects.link(sun)
sun.rotation_euler = (math.radians(48), 0, math.radians(-28))
world = bpy.data.worlds.new("mundo")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (*c("BFE3F5"), 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.75
scn.world = world

r = scn.render
r.engine = "CYCLES"
scn.cycles.device = "CPU"
scn.cycles.use_denoising = False
scn.cycles.use_adaptive_sampling = True
scn.cycles.max_bounces = 3
scn.cycles.diffuse_bounces = 2
scn.cycles.glossy_bounces = 1
scn.cycles.transmission_bounces = 0
scn.cycles.transparent_max_bounces = 4
scn.cycles.caustics_reflective = False
scn.cycles.caustics_refractive = False
scn.cycles.blur_glossy = 1.0
scn.view_settings.view_transform = "Standard"
scn.view_settings.look = "None"
r.image_settings.file_format = "PNG"
r.image_settings.color_mode = "RGB"

if MODE == "previa":
    r.resolution_x, r.resolution_y = 720, 1280
    scn.cycles.samples = 16
    scn.cycles.adaptive_threshold = 0.05
    out = os.path.join(BASE, "renders", "previa")
    os.makedirs(out, exist_ok=True)
    frames = [int(a) for a in argv[1:]] or [205, 420, 660, 975, 1170]
    for f in frames:
        scn.frame_set(f)
        r.filepath = os.path.join(out, f"previa_q{f:04d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"OK previa quadro {f}", flush=True)
else:
    r.resolution_x, r.resolution_y = 1080, 1920
    scn.cycles.samples = int(argv[1]) if len(argv) > 1 else 32
    scn.cycles.adaptive_threshold = 0.03
    r.filepath = os.path.join(BASE, "renders", "quadros", "q_")
    r.use_overwrite = False  # permite retomar se parar no meio
    r.use_placeholder = True
    bpy.ops.render.render(animation=True)
    print("OK render final", flush=True)
