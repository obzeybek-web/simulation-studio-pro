"""Sekiz 3B modelin tek GLB dosyasina deterministik Blender uretimi."""
import math
import os
import sys
import bmesh
import bpy

PI2 = math.pi / 2
MALZEMELER = (
    ("boya", 0.82, 0.84, 0.86, 0.15, 0.42),
    ("koyu", 0.07, 0.08, 0.10, 0.25, 0.62),
    ("celik", 0.48, 0.51, 0.55, 0.80, 0.32),
    ("cam", 0.08, 0.22, 0.34, 0.10, 0.12),
    ("sari", 0.92, 0.58, 0.04, 0.10, 0.38),
    ("beton", 0.46, 0.41, 0.35, 0.00, 0.85),
)
M = {}


def malzeme(ad, r, g, b, met, pur):
    m = bpy.data.materials.new(ad)
    m.use_nodes = True
    n = m.node_tree.nodes["Principled BSDF"]
    n.inputs["Base Color"].default_value = (r, g, b, 1.0)
    n.inputs["Metallic"].default_value = met
    n.inputs["Roughness"].default_value = pur
    return m


def yumusat(o, aci=1.0):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    kenar = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > aci]
    if kenar:
        bmesh.ops.split_edges(bm, edges=kenar)
    bm.to_mesh(o.data)
    bm.free()
    for f in o.data.polygons:
        f.use_smooth = True
    return o


def kutu(x, y, z, a, b, c, m, pah=0.0, rot=(0.0, 0.0, 0.0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, y, z), rotation=rot)
    o = bpy.context.object
    o.scale = (a, b, c)
    bpy.ops.object.transform_apply(scale=True)
    if pah:
        k = o.modifiers.new("p", "BEVEL")
        k.width, k.segments = pah, 1
        bpy.ops.object.modifier_apply(modifier="p")
    o.data.materials.append(M[m])
    return o


def silindir(x, y, z, r, w, m, n=12, rot=(PI2, 0.0, 0.0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=w, location=(x, y, z), rotation=rot)
    o = bpy.context.object
    o.data.materials.append(M[m])
    return yumusat(o)


def kure(x, y, z, r, m, s=12, rg=6, olcek=(1.0, 1.0, 1.0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=s, ring_count=rg, radius=r, location=(x, y, z))
    o = bpy.context.object
    if olcek != (1.0, 1.0, 1.0):
        o.scale = olcek
        bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(M[m])
    return yumusat(o)


def prizma(pts, u0, u1, m, eksen="Y"):
    bm = bmesh.new()
    if eksen == "Y":
        a = [bm.verts.new((x, u0, z)) for x, z in pts]
        b = [bm.verts.new((x, u1, z)) for x, z in pts]
    else:
        a = [bm.verts.new((u0, y, z)) for y, z in pts]
        b = [bm.verts.new((u1, y, z)) for y, z in pts]
    bm.faces.new(list(reversed(a)))
    bm.faces.new(b)
    k = len(pts)
    for i in range(k):
        j = (i + 1) % k
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("p")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("p", me)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(M[m])
    return o


def birlestir(ad, parcalar):
    bpy.ops.object.select_all(action="DESELECT")
    for o in parcalar:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parcalar[0]
    bpy.ops.object.join()
    o = parcalar[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    vs = o.data.vertices
    xs, ys, zs = [v.co.x for v in vs], [v.co.y for v in vs], [v.co.z for v in vs]
    dx, dy, dz = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)
    for v in vs:
        v.co.x -= dx
        v.co.y -= dy
        v.co.z -= dz
    bm = bmesh.new()  # Üçgenleme burada sabitlenir: dışa aktarıcının seçimi koşudan koşuya değişebiliyor.
    bm.from_mesh(o.data)
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="FIXED", ngon_method="EAR_CLIP")
    bm.verts.index_update()
    bm.faces.sort(key=lambda f: sum((v.index + 1) * k for v, k in zip(sorted(f.verts, key=lambda v: v.index), (1e8, 1e4, 1))))  # Kürenin yüz sırası da sabitlenir.
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    o.name = o.data.name = ad
    return o


def boji(bx, akslar, r):
    uz = (max(akslar) - min(akslar)) + 2 * r + 0.35
    p = [kutu(bx, y, r + 0.12, uz, 0.16, 0.34, "koyu", 0.02) for y in (-1.02, 1.02)]
    p.append(kutu(bx, 0, r + 0.24, 0.70, 2.02, 0.24, "koyu"))
    for ax in akslar:
        x = bx + ax
        p.append(silindir(x, 0, r, 0.08, 1.85, "celik", 8))
        for y in (-0.75, 0.75):
            p.append(silindir(x, y, r, r, 0.14, "koyu", 12))
            p.append(silindir(x, y * 1.38, r, 0.14, 0.18, "celik", 8))
    return p


def tamponlar(uc, z=1.06):
    p = []
    for s in (-1, 1):
        p.append(kutu(s * uc, 0, z, 0.16, 2.86, 0.36, "sari", 0.02))
        p.append(kutu(s * (uc + 0.24), 0, z - 0.06, 0.34, 0.22, 0.20, "koyu"))
        for y in (-0.88, 0.88):
            p.append(silindir(s * (uc + 0.22), y, z, 0.11, 0.34, "koyu", 10, (0, PI2, 0)))
            p.append(silindir(s * (uc + 0.42), y, z, 0.20, 0.08, "celik", 10, (0, PI2, 0)))
    return p


def kanca(x, y, z_ust, boy, cift=False):
    z = z_ust - boy
    xs = (x - 0.14, x + 0.14) if cift else (x,)
    p = [silindir(hx, y, z_ust - boy / 2, 0.025, boy, "celik", 8, (0, 0, 0)) for hx in xs]
    p += [
        kutu(x, y, z - 0.25, 0.44, 0.30, 0.50, "sari", 0.03),
        kutu(x, y, z - 0.14, 0.46, 0.31, 0.09, "koyu"),
        kutu(x, y, z - 0.36, 0.46, 0.31, 0.09, "koyu"),
        kutu(x, y, z - 0.58, 0.07, 0.07, 0.18, "celik"),
        kutu(x + 0.09, y, z - 0.72, 0.07, 0.07, 0.20, "celik", 0.0, (0, -0.7, 0)),
        kutu(x + 0.04, y, z - 0.85, 0.22, 0.07, 0.07, "celik"),
        kutu(x - 0.08, y, z - 0.76, 0.07, 0.07, 0.18, "celik", 0.0, (0, 0.35, 0)),
    ]
    return p


def lokomotif():
    p = boji(-4.5, (-1.65, 0.0, 1.65), 0.50) + boji(4.5, (-1.65, 0.0, 1.65), 0.50) + tamponlar(7.52, 1.06)
    p += [
        kutu(0, 0, 1.24, 14.9, 2.90, 0.34, "koyu", 0.04),
        kutu(-4.5, 0, 0.96, 0.90, 1.20, 0.24, "koyu"),
        kutu(4.5, 0, 0.96, 0.90, 1.20, 0.24, "koyu"),
        kutu(0, 0, 0.72, 3.60, 2.25, 0.74, "koyu", 0.06),
        prizma([(7.0, 0.28), (7.52, 0.28), (7.38, 0.88), (6.95, 0.88)], -1.20, 1.20, "koyu"),
        prizma([(-7.52, 0.28), (-7.0, 0.28), (-6.95, 0.88), (-7.38, 0.88)], -1.20, 1.20, "koyu"),
        prizma([(4.2, 1.41), (6.95, 1.41), (6.95, 2.25), (6.50, 2.68), (4.2, 2.68)], -1.12, 1.12, "boya"),
        kutu(6.97, 0, 1.84, 0.06, 2.05, 0.36, "sari"),
        silindir(4.20, 0, 3.62, 0.11, 0.10, "sari", 8, (0, PI2, 0)),
        prizma([(1.60, 1.41), (4.42, 1.41), (4.42, 2.68), (4.16, 3.62), (3.86, 3.84), (1.88, 3.84), (1.60, 3.62)], -1.42, 1.42, "boya"),
        prizma([(-6.75, 1.41), (1.65, 1.41), (1.65, 3.42), (-6.45, 3.42), (-6.75, 3.18)], -1.08, 1.08, "boya"),
        kutu(-2.4, 0, 3.48, 7.60, 1.85, 0.14, "koyu"),
        kutu(2.85, 0, 3.96, 1.25, 1.45, 0.24, "celik", 0.03),
        silindir(3.65, 0, 3.92, 0.09, 0.16, "sari", 8, (0, 0, 0)),
        silindir(0.45, 0, 3.74, 0.24, 0.52, "koyu", 10, (0, 0, 0)),
        kutu(-1.5, 0, 3.68, 2.00, 1.65, 0.34, "koyu", 0.04),
    ]
    for fx in (-3.7, -5.2):
        p += [silindir(fx, 0, 3.62, 0.62, 0.24, "celik", 12, (0, 0, 0)), silindir(fx, 0, 3.64, 0.44, 0.26, "koyu", 8, (0, 0, 0))]
    for s in (-1, 1):
        p += [
            silindir(6.98, s * 0.62, 2.15, 0.13, 0.08, "sari", 8, (0, PI2, 0)),
            kutu(4.31, s * 0.58, 3.19, 0.06, 1.00, 0.66, "cam", 0.0, (0, -0.27, 0)),
            kutu(3.00, s * 1.43, 3.18, 1.70, 0.05, 0.72, "cam"),
            kutu(1.59, s * 1.18, 3.18, 0.05, 0.38, 0.62, "cam"),
            kutu(-1.2, s * 1.10, 1.62, 11.2, 0.04, 0.16, "sari"),
            kutu(-2.82, s * 1.40, 2.38, 8.75, 0.05, 0.05, "celik"),
            kutu(5.84, s * 1.40, 2.38, 2.72, 0.05, 0.05, "celik"),
            kutu(s * 7.20, 0, 2.38, 0.05, 2.80, 0.05, "celik"),
        ]
        p += [kutu(lx, s * 1.10, 2.65, 1.15, 0.05, 0.85, "koyu") for lx in (-5.4, -3.7, -2.0, -0.3)]
        p += [kutu(px, s * 1.40, 1.90, 0.05, 0.05, 0.96, "celik") for px in (-7.2, -4.4, -1.6, 1.5, 7.2)]
    return p


def vagon():
    p = boji(-4.1, (-0.95, 0.95), 0.46) + boji(4.1, (-0.95, 0.95), 0.46) + tamponlar(6.55, 1.05)
    p += [
        kutu(0, 0, 1.12, 12.9, 2.82, 0.28, "koyu", 0.03),
        kutu(-4.1, 0, 0.86, 0.80, 1.10, 0.28, "koyu"),
        kutu(4.1, 0, 0.86, 0.80, 1.10, 0.28, "koyu"),
        silindir(0, 0.40, 0.78, 0.22, 1.80, "koyu", 10, (0, PI2, 0)),
        kutu(0, 0, 2.46, 12.4, 2.86, 2.40, "boya", 0.05),
        prizma([(-1.50, 3.62), (1.50, 3.62), (1.45, 3.74), (0.65, 3.96), (-0.65, 3.96), (-1.45, 3.74)], -6.32, 6.32, "celik", "X"),
        silindir(6.28, 0.75, 1.65, 0.22, 0.06, "sari", 8, (0, PI2, 0)),
    ]
    for s in (-1, 1):
        p += [
            kutu(0, s * 1.47, 2.42, 2.50, 0.09, 2.16, "boya", 0.015),
            kutu(0, s * 1.51, 3.55, 5.80, 0.08, 0.08, "koyu"),
            kutu(0, s * 1.51, 1.30, 5.80, 0.08, 0.08, "koyu"),
            kutu(0, s * 1.52, 2.42, 0.06, 0.04, 2.16, "celik"),
            kutu(0.95, s * 1.53, 2.20, 0.08, 0.06, 0.42, "celik"),
            kutu(-6.24, s * 0.28 - 0.55, 2.42, 0.05, 0.05, 2.30, "celik"),
        ]
        p += [kutu(rx, s * 1.45, 2.46, 0.09, 0.05, 2.34, "boya") for rx in (-5.4, -3.6, -2.0, 2.0, 3.6, 5.4)]
        p += [kutu(vx, s * 1.45, 3.12, 0.95, 0.05, 0.45, "koyu") for vx in (-4.5, 4.5)]
    p += [kutu(-6.25, -0.55, 1.52 + 0.45 * i, 0.05, 0.54, 0.05, "celik") for i in range(5)]
    return p


def bina():
    p = [
        kutu(0, 0, 0.14, 18.2, 11.2, 0.28, "beton", 0.03),
        kutu(0, 5.30, 1.59, 18.0, 0.38, 2.62, "boya"),
        kutu(0, 5.30, 5.60, 18.0, 0.38, 1.20, "boya"),
        kutu(0, -5.30, 5.95, 17.9, 0.38, 0.50, "koyu"),
        kutu(0, -5.42, 5.66, 17.9, 0.16, 0.16, "sari"),
        prizma([(0.0, 8.35), (5.95, 6.02), (5.95, 6.24), (0.0, 8.57)], -9.4, 9.4, "celik", "X"),
        prizma([(-5.95, 6.02), (0.0, 8.35), (0.0, 8.57), (-5.95, 6.24)], -9.4, 9.4, "celik", "X"),
        kutu(0, 0, 8.52, 12.4, 1.85, 0.65, "cam"),
        kutu(0, 0, 8.90, 12.8, 2.25, 0.14, "celik", 0.02),
    ]
    p += [kutu(0, s * 0.92, 0.30, 17.4, 0.14, 0.06, "sari") for s in (-1, 1)]
    p += [kutu(px, 5.30, 3.95, 2.20, 0.38, 2.10, "boya") for px in (-7.9, -2.65, 2.65, 7.9)]
    for wx in (-5.28, 0.0, 5.28):
        p += [kutu(wx, 5.30, 3.95, 3.06, 0.08, 2.10, "cam"), kutu(wx, 5.30, 3.95, 3.06, 0.14, 0.08, "koyu")]
        p += [kutu(wx + dx, 5.30, 3.95, 0.08, 0.14, 2.10, "koyu") for dx in (-0.52, 0.52)]
    for sx in (-1, 1):
        x = sx * 8.82
        p += [
            kutu(x, -4.0, 3.24, 0.36, 3.0, 5.92, "boya"),
            kutu(x, 4.0, 3.24, 0.36, 3.0, 5.92, "boya"),
            kutu(x, 0.0, 5.75, 0.36, 5.0, 0.90, "boya"),
            kutu(x, 0.0, 5.24, 0.42, 5.1, 0.22, "sari"),
            prizma([(-5.5, 6.20), (5.5, 6.20), (0.0, 8.35)], x - 0.18, x + 0.18, "boya", "X"),
            kutu(sx * 8.78, -5.30, 3.24, 0.38, 0.38, 5.92, "koyu"),
        ]
    p += [silindir(bx, -5.30, 0.68, 0.12, 0.80, "sari", 10, (0, 0, 0)) for bx in (-8.4, -3.5, 3.5, 8.4)]
    for rx in (-8.4, -5.6, -2.8, 0.0, 2.8, 5.6, 8.4):
        p += [kutu(rx, s * 2.99, 7.44, 0.10, 6.35, 0.08, "koyu", 0.0, (-s * 0.373, 0, 0)) for s in (-1, 1)]
    for tx in (-4.4, 0.0, 4.4):
        p += [kutu(tx, 0, 5.95, 0.22, 10.6, 0.22, "koyu"), kutu(tx, 0, 7.12, 0.18, 0.18, 2.20, "koyu")]
        p += [kutu(tx, s * 1.325, 6.635, 0.14, 2.90, 0.14, "koyu", 0.0, (s * 0.435, 0, 0)) for s in (-1, 1)]
    return p


def hat():
    p = [prizma([(-1.60, 0.0), (1.60, 0.0), (1.35, 0.12), (-1.35, 0.12)], -3.0, 3.0, "beton", "X")]
    for i in range(10):
        x = -2.7 + 0.6 * i
        p.append(kutu(x, 0, 0.135, 0.26, 2.54, 0.15, "koyu", 0.02))
        p += [kutu(x, y, 0.225, 0.28, 0.26, 0.03, "celik") for y in (-0.75, 0.75)]
    for y in (-0.75, 0.75):
        p += [kutu(0, y, 0.23, 6.0, 0.15, 0.03, "celik"), kutu(0, y, 0.285, 6.0, 0.04, 0.08, "celik"), kutu(0, y, 0.35, 6.0, 0.08, 0.06, "celik", 0.012)]
        p += [kutu(sx * 2.80, y + (0.04 if y > 0 else -0.04), 0.285, 0.36, 0.03, 0.07, "koyu") for sx in (-1, 1)]
    return p


def kopru():
    p = [
        kutu(0, 1.30, 5.38, 9.0, 0.65, 0.06, "celik"),
        kutu(0, 1.60, 6.32, 9.0, 0.05, 0.05, "sari"),
        kutu(0, 1.60, 5.88, 9.0, 0.05, 0.05, "sari"),
        kutu(0, 0, 6.24, 1.70, 1.85, 0.24, "koyu", 0.03),
        kutu(-0.32, 0, 6.56, 0.90, 1.15, 0.44, "sari", 0.04),
        silindir(0.35, 0, 6.54, 0.24, 0.95, "celik", 12),
    ] + kanca(0.0, 0.0, 6.35, 3.25, cift=True)
    p += [kutu(px, 1.60, 5.88, 0.05, 0.05, 0.96, "sari") for px in (-4.0, -2.4, -0.8, 0.8, 2.4, 4.0)]
    for sx in (-1, 1):
        x = sx * 4.70
        p += [kutu(x, 0, 4.98, 0.36, 4.20, 0.34, "koyu"), kutu(x, 0, 5.20, 0.10, 4.20, 0.10, "celik"), kutu(x, 0, 5.50, 0.42, 2.80, 0.38, "koyu", 0.03)]
        for sy in (-1, 1):
            p += [
                kutu(x, sy * 1.75, 2.45, 0.32, 0.32, 4.90, "koyu"),
                kutu(x, sy * 1.75, 0.05, 0.62, 0.62, 0.10, "beton"),
                kutu(x, sy * 1.40, 4.46, 0.16, 1.00, 0.16, "koyu", 0.0, (-sy * 0.79, 0, 0)),
                silindir(x, sy * 1.10, 5.32, 0.16, 0.12, "celik", 10, (0, PI2, 0)),
                silindir(sx * 0.65, sy * 0.75, 6.14, 0.11, 0.09, "celik", 8),
            ]
    for y in (-0.75, 0.75):
        p += [
            prizma([(-4.75, 5.45), (-3.7, 5.20), (3.7, 5.20), (4.75, 5.45), (4.75, 5.95), (-4.75, 5.95)], y - 0.14, y + 0.14, "boya"),
            kutu(0, y, 5.99, 9.55, 0.36, 0.08, "sari"),
            kutu(0, y, 5.17, 7.45, 0.36, 0.08, "sari"),
            kutu(0, y, 6.06, 9.30, 0.08, 0.07, "celik"),
        ]
    return p


def usta():
    p = [
        kutu(0, 0, 0.87, 0.36, 0.21, 0.18, "koyu", 0.03),
        kutu(0, 0, 0.95, 0.38, 0.23, 0.05, "koyu"),
        kutu(0, -0.12, 0.95, 0.08, 0.03, 0.06, "celik"),
        kutu(0, 0, 1.19, 0.40, 0.23, 0.46, "boya", 0.04),
        kutu(0, 0.105, 1.19, 0.41, 0.06, 0.43, "sari", 0.01),
        kutu(0, 0, 1.06, 0.43, 0.28, 0.04, "celik"),
        kutu(0, 0, 1.19, 0.43, 0.28, 0.04, "celik"),
        silindir(-0.27, 0.0, 1.16, 0.062, 0.48, "boya", 10, (0, -0.10, 0)),
        kure(-0.30, 0.0, 0.89, 0.058, "beton", 8, 5),
        silindir(0.26, -0.03, 1.24, 0.062, 0.28, "boya", 10, (0.25, 0.12, 0)),
        silindir(0.285, -0.16, 1.07, 0.056, 0.25, "boya", 10, (1.95, 0, 0)),
        kure(0.29, -0.27, 1.03, 0.058, "beton", 8, 5),
        kutu(0.29, -0.33, 1.03, 0.03, 0.22, 0.04, "celik"),
        kutu(0.29, -0.44, 1.03, 0.03, 0.07, 0.09, "celik"),
        silindir(0, 0, 1.45, 0.058, 0.12, "beton", 8, (0, 0, 0)),
        kure(0, 0, 1.58, 0.12, "beton", 12, 6, (0.94, 1.0, 1.12)),
        kure(0, 0, 1.65, 0.15, "sari", 12, 6, (1.02, 1.08, 0.78)),
        silindir(0, 0, 1.63, 0.165, 0.028, "sari", 12, (0, 0, 0)),
        kutu(0, -0.15, 1.625, 0.22, 0.13, 0.025, "sari", 0.005),
        kutu(0, 0.0, 1.75, 0.055, 0.24, 0.045, "sari", 0.008),
    ]
    for s in (-1, 1):
        p += [
            kutu(s * 0.11, -0.04, 0.06, 0.13, 0.25, 0.12, "koyu", 0.02),
            silindir(s * 0.11, 0.0, 0.48, 0.075, 0.78, "koyu", 10, (0, 0, 0)),
            kutu(s * 0.115, -0.105, 1.17, 0.18, 0.06, 0.39, "sari", 0.01),
            kutu(s * 0.20, 0.0, 1.15, 0.04, 0.24, 0.34, "sari"),
            kutu(s * 0.13, 0.0, 1.41, 0.11, 0.25, 0.05, "sari"),
        ]
    return p


def vinc():
    p = [
        kutu(0, 0, 0.88, 5.4, 2.35, 0.54, "koyu", 0.05),
        silindir(-0.2, 0, 1.28, 0.92, 0.26, "celik", 14, (0, 0, 0)),
        kutu(-0.65, 0.15, 2.02, 3.10, 1.85, 1.24, "boya", 0.06),
        kutu(-2.35, 0.0, 1.98, 0.72, 2.20, 1.10, "koyu", 0.05),
        kutu(-2.72, 0.0, 1.92, 0.06, 2.10, 0.28, "sari"),
        kutu(0.85, -0.65, 2.15, 1.65, 1.05, 1.48, "boya", 0.05),
        kutu(1.68, -0.65, 2.28, 0.05, 0.85, 0.92, "cam"),
        kutu(0.95, -1.18, 2.28, 1.20, 0.05, 0.92, "cam"),
        kutu(1.05, -0.65, 2.90, 0.95, 0.80, 0.05, "cam"),
        kutu(0.90, 0.30, 3.71, 4.40, 0.58, 0.68, "boya", 0.04, (0, -0.61, 0)),
        kutu(3.32, 0.30, 5.40, 2.50, 0.42, 0.48, "celik", 0.03, (0, -0.61, 0)),
        kutu(4.25, 0.30, 6.05, 0.45, 0.50, 0.56, "sari", 0.0, (0, -0.61, 0)),
        silindir(4.42, 0.30, 6.10, 0.24, 0.24, "koyu", 10),
        silindir(0.85, 0.30, 2.50, 0.11, 1.50, "koyu", 10, (0, 0.557, 0)),
        silindir(1.45, 0.30, 3.46, 0.07, 1.50, "celik", 8, (0, 0.557, 0)),
    ] + kanca(4.45, 0.30, 6.05, 2.60)
    for sx in (-1, 1):
        p += [kutu(sx * 2.75, 0, 0.80, 0.18, 2.40, 0.34, "sari"), silindir(sx * 1.75, 0, 0.54, 0.10, 2.20, "koyu", 8)]
        for sy in (-1, 1):
            p += [
                silindir(sx * 1.75, sy * 1.08, 0.54, 0.54, 0.38, "koyu", 14),
                silindir(sx * 1.75, sy * 1.21, 0.54, 0.24, 0.16, "celik", 10),
                kutu(sx * 2.25, sy * 1.35, 0.78, 0.26, 0.65, 0.24, "koyu"),
                kutu(sx * 2.25, sy * 1.55, 0.42, 0.18, 0.18, 0.62, "celik"),
                kutu(sx * 2.25, sy * 1.55, 0.05, 0.38, 0.38, 0.10, "sari"),
            ]
    return p


def raf():
    p = [
        kutu(-1.08, 0, 0.44, 1.40, 0.90, 0.64, "boya", 0.03),
        kutu(1.08, 0, 1.46, 1.45, 0.90, 0.64, "boya", 0.03),
        kutu(-1.45, 0, 2.42, 0.78, 0.88, 0.56, "boya", 0.03),
        kutu(-0.62, 0, 2.42, 0.72, 0.88, 0.56, "boya", 0.03),
        kutu(-1.08, 0, 3.24, 1.35, 0.86, 0.50, "boya", 0.03),
        kutu(1.08, 0, 3.24, 1.35, 0.86, 0.50, "boya", 0.03),
        silindir(0.72, 0, 0.44, 0.28, 0.64, "celik", 10, (0, 0, 0)),
        silindir(1.42, 0, 0.44, 0.28, 0.64, "celik", 10, (0, 0, 0)),
        silindir(-1.08, 0, 1.44, 0.28, 1.15, "celik", 10, (0, PI2, 0)),
        kutu(0.70, 0, 2.38, 0.64, 0.82, 0.48, "koyu", 0.02),
        kutu(1.46, 0, 2.38, 0.64, 0.82, 0.48, "koyu", 0.02),
    ]
    for ux in (-2.15, 0.0, 2.15):
        p += [kutu(ux, y, 1.70, 0.09, 0.09, 3.40, "koyu") for y in (-0.55, 0.55)]
        p += [kutu(ux, y, 0.02, 0.18, 0.18, 0.04, "sari") for y in (-0.55, 0.55)]
        p += [kutu(ux, 0, tz, 0.05, 1.05, 0.05, "celik") for tz in (0.55, 1.70, 2.85)]
        p += [kutu(ux, 0, 1.125, 0.04, 1.56, 0.04, "celik", 0.0, (0.808, 0, 0)), kutu(ux, 0, 2.275, 0.04, 1.56, 0.04, "celik", 0.0, (-0.808, 0, 0))]
    for rz in (0.95, 1.95, 2.95):
        p += [kutu(0, y, rz, 4.34, 0.07, 0.11, "sari") for y in (-0.55, 0.55)]
        p.append(kutu(0, 0, rz + 0.03, 4.22, 1.06, 0.04, "celik"))
    for pz in (0.06, 1.08, 2.08):
        p += [kutu(px, 0, pz, 1.75, 1.04, 0.12, "beton") for px in (-1.08, 1.08)]
    return p


MODELLER = (
    ("lokomotif", lokomotif),
    ("vagon", vagon),
    ("bina", bina),
    ("hat", hat),
    ("kopru", kopru),
    ("usta", usta),
    ("vinc", vinc),
    ("raf", raf),
)


def uretim():
    cikti = sys.argv[sys.argv.index("--") + 1]
    klasor = os.path.dirname(os.path.abspath(cikti))
    if klasor:
        os.makedirs(klasor, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    M.clear()
    for ad, r, g, b, met, pur in MALZEMELER:
        M[ad] = malzeme(ad, r, g, b, met, pur)
    ucgenler = {}
    for ad, kur in MODELLER:
        o = birlestir(ad, kur())
        n = sum(len(q.vertices) - 2 for q in o.data.polygons)
        assert 200 <= n <= 3000, f"{ad}: {n} ucgen"
        ucgenler[ad] = n
    bpy.ops.export_scene.gltf(filepath=cikti, export_format="GLB", export_yup=True, export_apply=True, export_texcoords=False, export_animations=False)
    print("UCGEN", ucgenler)


if __name__ == "__main__":
    uretim()
