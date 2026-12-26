import math
import os
import FreeCAD as App
import Part

# =========================================================
# Aquarium-Pet-Bottle-Filter-BasePlate
# DIY PET Bottle Moving Bed Filter: Base Plate Only (13-Jet Plenum)
# =========================================================

PROJECT_NAME = "Aquarium-Pet-Bottle-Filter-BasePlate"
PART_NAME = "Base_Plate_100mm"
STL_FILENAME = "Aquarium-Pet-Bottle-Filter-BasePlate_100mm_13Jet.stl"

EXPORT_STL = False
STL_DIR = ""

# --- Common Thread Settings (PCO1881) ---
THREAD_ENABLE = True
THREAD_STARTS = 1
THREAD_PITCH = 2.70
CLOCKWISE_FROM_TOP = False
LOFT_STEPS_PER_TURN = 24

# --- Plate & Socket Settings ---
PLATE_D = 100.0
PLATE_T = 1.5

SOCKET_ID = 28.2
SOCKET_WALL = 3.4
SOCKET_OD = SOCKET_ID + SOCKET_WALL * 2.0
SOCKET_H = 10.0
BASE_FLOOR_T = 4.0
CHAMFER_TOP = 0.8

SOCK_THREAD_TIP_ID = 25.6
SOCK_THREAD_THICK = 1.25
SOCK_THREAD_START_Z_OFFSET = 0.8
SOCK_THREAD_CLEAR_BOTTOM = 0.6

# --- Air Port & L-Channel Settings ---
BLK_W = 14.0
BLK_Y = 9.0
BLK_H = 8.0
NIP_Z = 4.6
BLK_CHAMFER = 1.6
COLLAR_OD = 6.6
COLLAR_H = 2.5
NOZ_OD = 4.9
NOZ_H = 10.0
AIR_ID = 2.5

# --- 13-Jet Plenum Settings ---
JET_OFFSET_X = 0.0
JET_OFFSET_Y = 0.0
NOZ_INNER_H = 2.4
NOZ_INNER_OD = 15.0
JET_D = 2.3
JET_HOLE_LEN = 7.0
PLENUM_R = 6.2
PLENUM_CYL_H = 1.3
PLENUM_CONE_H = 2.4


def make_jet_offsets():
    offsets = [(0.0, 0.0)]
    for ring_r, count in [(2.8, 6), (5.2, 6)]:
        phase_deg = 0.0 if ring_r < 4.0 else 30.0
        for i in range(count):
            ang = math.radians(phase_deg + i * (360.0 / count))
            offsets.append((ring_r * math.cos(ang), ring_r * math.sin(ang)))
    return offsets


JET_OFFSETS = make_jet_offsets()


def safe_fuse(a, b, label="", strict=False):
    try:
        res = a.fuse(b)
        if res.isNull():
            msg = f"[WARN] fuse null at {label}"
            print(msg)
            if strict:
                raise RuntimeError(msg)
            return a
        return res
    except Exception as e:
        msg = f"[WARN] fuse failed at {label}: {e}"
        print(msg)
        if strict:
            raise RuntimeError(msg) from e
        return a


def safe_cut(a, b, label="", strict=False):
    try:
        res = a.cut(b)
        if res.isNull():
            msg = f"[WARN] cut null at {label}"
            print(msg)
            if strict:
                raise RuntimeError(msg)
            return a
        return res
    except Exception as e:
        msg = f"[WARN] cut failed at {label}: {e}"
        print(msg)
        if strict:
            raise RuntimeError(msg) from e
        return a


def trim_below_z(shape, z_cut=0.0, label=""):
    if shape is None or shape.isNull():
        return shape
    bb = shape.BoundBox
    if bb.ZMin >= z_cut - 1e-6:
        return shape
    margin = 50.0
    x0 = bb.XMin - margin
    y0 = bb.YMin - margin
    dx = (bb.XMax - bb.XMin) + margin * 2.0
    dy = (bb.YMax - bb.YMin) + margin * 2.0
    dz = max(1.0, (bb.ZMax - z_cut) + margin)
    clip_box = Part.makeBox(dx, dy, dz, App.Vector(x0, y0, z_cut))
    try:
        clipped = shape.common(clip_box)
        if clipped is not None and not clipped.isNull() and clipped.isValid():
            print(f"[INFO] trimmed {label} below Z={z_cut} (was ZMin={bb.ZMin:.4f})")
            return clipped
    except Exception as e:
        print(f"[WARN] trim_below_z failed at {label}: {e}")
    return shape


def snap_to_z0(shape, label=""):
    if shape is None or shape.isNull():
        return shape
    z_min = shape.BoundBox.ZMin
    if abs(z_min) > 1e-6:
        print(f"[INFO] snap {label} to Z=0 (was ZMin={z_min:.4f})")
        return shape.translated(App.Vector(0.0, 0.0, -z_min))
    return shape


def make_section_wire(angle_rad, z, r_base, r_tip, half_t, tip_half_t, radial_dir):
    ca = math.cos(angle_rad)
    sa = math.sin(angle_rad)
    rad = App.Vector(ca, sa, 0.0)
    z_axis = App.Vector(0.0, 0.0, 1.0)

    p_base = rad * (r_base - radial_dir * 0.35) + App.Vector(0.0, 0.0, z)
    p_tip = rad * (r_tip + radial_dir * 0.15) + App.Vector(0.0, 0.0, z)

    pts = [
        p_base - z_axis * half_t,
        p_tip - z_axis * tip_half_t,
        p_tip + z_axis * tip_half_t,
        p_base + z_axis * half_t,
    ]
    pts.append(pts[0])
    return Part.makePolygon(pts)


def make_loft_threads(
    z_bottom, z_top, r_base, r_tip, thick, start_offset, clear_end, radial_dir, label="threads"
):
    usable_h = (z_top - clear_end) - (z_bottom + start_offset)
    if usable_h < THREAD_PITCH:
        print(f"[WARN] {label}: usable_h={usable_h:.2f} < pitch={THREAD_PITCH:.2f}")
        return None

    half_t = thick * 0.5
    tip_half_t = max(0.28, half_t * 0.45)
    rot_sign = -1.0 if CLOCKWISE_FROM_TOP else 1.0

    ribs = []
    for k in range(THREAD_STARTS):
        phase_rad = (2.0 * math.pi * k) / float(THREAD_STARTS)
        z0 = z_bottom + start_offset + (k * THREAD_PITCH / float(THREAD_STARTS))
        z_span = max(THREAD_PITCH, usable_h - (k * THREAD_PITCH / float(THREAD_STARTS)))
        turns = z_span / THREAD_PITCH
        total_steps = max(LOFT_STEPS_PER_TURN, int(math.ceil(turns * LOFT_STEPS_PER_TURN)))

        chunk_steps = max(6, LOFT_STEPS_PER_TURN // 2)
        for start_idx in range(0, total_steps, chunk_steps):
            end_idx = min(total_steps, start_idx + chunk_steps)
            if end_idx <= start_idx:
                continue

            wires = []
            for idx in range(start_idx, end_idx + 1):
                t = idx / float(total_steps)
                ang = phase_rad + rot_sign * (2.0 * math.pi * turns * t)
                z = z0 + z_span * t
                w = make_section_wire(ang, z, r_base, r_tip, half_t, tip_half_t, radial_dir)
                wires.append(w)

            try:
                loft = Part.makeLoft(wires, True, False)
                if loft is not None and not loft.isNull() and loft.isValid():
                    ribs.append(loft)
            except Exception as e:
                print(f"[WARN] loft failed ({label}) k={k} step={start_idx}: {e}")

    if not ribs:
        return None

    fused = ribs[0]
    for r in ribs[1:]:
        fused = safe_fuse(fused, r, label)
    return fused


def build_base_shape():
    plate = Part.makeCylinder(PLATE_D / 2.0, PLATE_T, App.Vector(0, 0, 0), App.Vector(0, 0, 1))

    sock_z0 = PLATE_T - 0.1
    sock_out = Part.makeCylinder(SOCKET_OD / 2.0, BASE_FLOOR_T + SOCKET_H, App.Vector(0, 0, sock_z0), App.Vector(0, 0, 1))
    cavity_z0 = PLATE_T + BASE_FLOOR_T
    sock_top_z = cavity_z0 + SOCKET_H - 0.1
    sock_in = Part.makeCylinder(SOCKET_ID / 2.0, SOCKET_H + 2.0, App.Vector(0, 0, cavity_z0 - 0.1), App.Vector(0, 0, 1))

    socket = safe_cut(sock_out, sock_in, "sock_in", strict=True)

    if CHAMFER_TOP > 0:
        chamfer_cone = Part.makeCone(
            SOCKET_ID / 2.0, SOCKET_ID / 2.0 + CHAMFER_TOP, CHAMFER_TOP + 0.2,
            App.Vector(0, 0, sock_top_z - CHAMFER_TOP), App.Vector(0, 0, 1),
        )
        socket = safe_cut(socket, chamfer_cone, "chamfer_cone")

    if THREAD_ENABLE:
        ribs = make_loft_threads(
            z_bottom=cavity_z0,
            z_top=sock_top_z,
            r_base=SOCKET_ID * 0.5,
            r_tip=SOCK_THREAD_TIP_ID * 0.5,
            thick=SOCK_THREAD_THICK,
            start_offset=SOCK_THREAD_START_Z_OFFSET,
            clear_end=SOCK_THREAD_CLEAR_BOTTOM,
            radial_dir=-1.0,
            label="socket_threads",
        )
        if ribs is not None:
            socket = safe_fuse(socket, ribs, "socket_threads")

    jet_head_h = NOZ_INNER_H + PLENUM_CYL_H + PLENUM_CONE_H
    inner_noz = Part.makeCylinder(
        NOZ_INNER_OD / 2.0, jet_head_h + 0.5,
        App.Vector(JET_OFFSET_X, JET_OFFSET_Y, cavity_z0 - 0.5),
        App.Vector(0, 0, 1),
    )
    socket = safe_fuse(socket, inner_noz, "inner_noz", strict=True)

    blk_x0 = -(SOCKET_OD / 2.0) - BLK_W
    blk = Part.makeBox(BLK_W + 2.0, BLK_Y, BLK_H, App.Vector(blk_x0, -BLK_Y / 2.0, 0.0))
    tip_x = blk_x0
    blk_edges = [
        e for e in blk.Edges
        if (abs(e.CenterOfMass.x - tip_x) < 1e-3 and e.CenterOfMass.z > 0.5)
        or (abs(e.CenterOfMass.z - BLK_H) < 1e-3 and abs(e.CenterOfMass.x - tip_x) < BLK_W * 0.6)
    ]
    if blk_edges:
        try:
            blk = blk.makeChamfer(BLK_CHAMFER, blk_edges)
        except Exception as e:
            print(f"[INFO] blk chamfer skipped: {e}")

    noz_x = blk_x0 + BLK_W / 2.0
    noz_base_z = BLK_H - 0.2
    collar = Part.makeCylinder(COLLAR_OD / 2.0, COLLAR_H + 0.2, App.Vector(noz_x, 0, noz_base_z), App.Vector(0, 0, 1))
    nozzle = Part.makeCylinder(NOZ_OD / 2.0, NOZ_H + 0.2, App.Vector(noz_x, 0, noz_base_z + COLLAR_H), App.Vector(0, 0, 1))

    arm_len = abs(JET_OFFSET_X - noz_x)
    arm_r = NOZ_OD / 2.0 + 1.2
    arm = Part.makeCylinder(arm_r, arm_len, App.Vector(noz_x, 0, NIP_Z), App.Vector(1, 0, 0))
    arm = trim_below_z(arm, z_cut=0.0, label="arm")

    body = plate
    for part, name in [
        (socket, "socket"), (blk, "blk"), (collar, "collar"), (nozzle, "nozzle"), (arm, "arm")
    ]:
        body = safe_fuse(body, part, name, strict=(name == "socket"))

    z_air_floor = max(PLATE_T, NIP_Z - AIR_ID * 0.5)
    elbow_z = max(NIP_Z, PLATE_T + AIR_ID * 0.5)
    v_in = Part.makeCylinder(
        AIR_ID / 2.0, (noz_base_z + COLLAR_H + NOZ_H) - z_air_floor + 1.0,
        App.Vector(noz_x, 0, z_air_floor), App.Vector(0, 0, 1),
    )
    h_air = Part.makeCylinder(AIR_ID / 2.0, arm_len + 0.5, App.Vector(noz_x, 0, elbow_z), App.Vector(1, 0, 0))
    elbow_1 = Part.makeSphere(AIR_ID / 2.0, App.Vector(noz_x, 0, elbow_z))
    elbow_2 = Part.makeSphere(AIR_ID / 2.0, App.Vector(JET_OFFSET_X, JET_OFFSET_Y, elbow_z))

    plenum_top_z = cavity_z0 + jet_head_h - 1.0
    plenum_z0 = max(elbow_z + 1.0, plenum_top_z - (PLENUM_CYL_H + PLENUM_CONE_H))
    v_up = Part.makeCylinder(
        AIR_ID / 2.0, (plenum_z0 + 0.6) - z_air_floor,
        App.Vector(JET_OFFSET_X, JET_OFFSET_Y, z_air_floor), App.Vector(0, 0, 1),
    )
    plenum_cyl = Part.makeCylinder(
        PLENUM_R, PLENUM_CYL_H,
        App.Vector(JET_OFFSET_X, JET_OFFSET_Y, plenum_z0), App.Vector(0, 0, 1),
    )
    plenum_cone = Part.makeCone(
        PLENUM_R, 0.5, PLENUM_CONE_H,
        App.Vector(JET_OFFSET_X, JET_OFFSET_Y, plenum_z0 + PLENUM_CYL_H - 0.05), App.Vector(0, 0, 1),
    )

    cutters = [
        (v_in, "v_in"), (h_air, "h_air"), (elbow_1, "elbow_1"), (elbow_2, "elbow_2"),
        (v_up, "v_up"), (plenum_cyl, "plenum_cyl"), (plenum_cone, "plenum_cone"),
    ]
    jet_r = JET_D * 0.5
    jet_z0 = plenum_z0 + PLENUM_CYL_H - 0.2
    jet_top_z = cavity_z0 + jet_head_h + 1.0
    jet_len = max(JET_HOLE_LEN, jet_top_z - jet_z0)
    for idx, (ox, oy) in enumerate(JET_OFFSETS):
        jcyl = Part.makeCylinder(
            jet_r, jet_len,
            App.Vector(JET_OFFSET_X + ox, JET_OFFSET_Y + oy, jet_z0), App.Vector(0, 0, 1),
        )
        cutters.append((jcyl, f"jet_{idx}"))

    for cutter, name in cutters:
        body = safe_cut(body, cutter, name, strict=name.startswith("jet_"))

    try:
        body = body.removeSplitter()
    except Exception:
        pass

    body = trim_below_z(body, z_cut=0.0, label=PART_NAME)
    return snap_to_z0(body, PART_NAME)


def resolve_stl_dir(doc):
    if STL_DIR:
        return STL_DIR
    if doc.FileName:
        return os.path.dirname(doc.FileName)
    return os.getcwd()


def run():
    doc = App.newDocument(PROJECT_NAME)

    base_shape = build_base_shape()
    base_obj = doc.addObject("Part::Feature", PART_NAME)
    base_obj.Shape = base_shape

    doc.recompute()

    bb = base_shape.BoundBox
    print(
        f"{PART_NAME}: valid={base_shape.isValid()} zmin={bb.ZMin:.3f} "
        f"vol={base_shape.Volume:.1f}mm^3 box=({bb.XLength:.1f}x{bb.YLength:.1f}x{bb.ZLength:.1f})"
    )

    if EXPORT_STL:
        out_dir = resolve_stl_dir(doc)
        os.makedirs(out_dir, exist_ok=True)
        base_stl = os.path.join(out_dir, STL_FILENAME)
        base_shape.exportStl(base_stl)
        print(f"Exported: {base_stl}")

    if App.GuiUp:
        import FreeCADGui as Gui
        base_obj.ViewObject.ShapeColor = (0.72, 0.84, 0.92)
        Gui.SendMsgToActiveView("ViewFit")


run()
