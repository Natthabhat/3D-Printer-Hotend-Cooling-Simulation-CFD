import adsk.core, adsk.fusion, os

# Design 3 CFD domain: pin-fin heatsink. Stock-style 5 plates x 1.0 mm and 5 bottom fingers per side (as Design 2),
# then cross-cut by 6 slots (1.0 mm wide, normal to the airflow X) so every plate and finger becomes a row of
# rectangular pins, like a cross-cut extruded heatsink. Spine, base plate, boss, socket and latch web stay solid.
# Same envelope (X ±8.75, Y ±10.5, Z 30.5–46.03) and fan as stock.
HERE = r"C:\Users\natth\Documents\Asys Com aid\Ansys Project\cfd"
d2 = {}
exec(open(os.path.join(HERE, "cfd_geometry_d2.py"), encoding="utf-8").read(), d2)
base, cl = d2["base"], d2["cl"]
V, P, OP = cl["V"], cl["P"], cl["OP"]

d2["N_FIN"], d2["FIN_T"] = 5, 1.0           # read by d2's fins(): pins 1.0 mm tall
SLOT_W, N_PIN = 1.0, 7                     # 7 pins across X, 6 slots
HS_X, TOP, SPINE_Y = cl["HS_HALF_X"], d2["TOP"], 2.25
PIN_W = (2 * HS_X - (N_PIN - 1) * SLOT_W) / N_PIN
SLOTS = [(-HS_X + (i + 1) * PIN_W + i * SLOT_W, -HS_X + (i + 1) * (PIN_W + SLOT_W)) for i in range(N_PIN - 1)]
assert abs(SLOTS[-1][1] + PIN_W - HS_X) < 1e-9
# (y0, y1, z0, z1) bands to slot. The top plate stays solid (the Ø4.8 boss on it overhangs the spine);
# +Y between the base and z 41.2 stops at y 5.0 so the latch web stays whole.
CAP = TOP - d2["FIN_T"]
BANDS = [(-11.0, -SPINE_Y, d2["BASE_Z"][1], CAP),             # -Y plates
         (SPINE_Y, 5.0, d2["BASE_Z"][1], CAP),                # +Y plates next to the spine
         (5.0, 11.0, d2["SLOT"]["z_top"], CAP),               # +Y plates above the latch slot
         (-11.0, -SPINE_Y, 30.0, d2["FINGER_Z"][1]),          # bottom fingers
         (SPINE_Y, 11.0, 30.0, d2["FINGER_Z"][1])]


def build_cold_end_v3(comp):
    body = d2["build_cold_end_v2"](comp)
    for y0, y1, z0, z1 in BANDS:
        sk = comp.sketches.add(comp.xYConstructionPlane)
        for x0, x1 in SLOTS:
            sk.sketchCurves.sketchLines.addTwoPointRectangle(sk.modelToSketchSpace(P(x0, y0)), sk.modelToSketchSpace(P(x1, y1)))
        profs = adsk.core.ObjectCollection.create()
        for i in range(sk.profiles.count):
            profs.add(sk.profiles.item(i))
        inp = comp.features.extrudeFeatures.createInput(profs, OP.CutFeatureOperation)
        inp.startExtent = adsk.fusion.OffsetStartDefinition.create(V(z0 / 10))
        inp.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(V((z1 - z0) / 10)),
                             adsk.fusion.ExtentDirections.PositiveExtentDirection)
        inp.participantBodies = [body]
        comp.features.extrudeFeatures.add(inp)
    bb = body.boundingBox
    print("D3 heatsink: %d x %.3f mm pins, %d slots x %.1f mm, area %.0f mm2, vol %.0f mm3, bodies %d, bbox %s" % (
        N_PIN, PIN_W, len(SLOTS), SLOT_W, body.area * 100, body.volume * 1000, comp.bRepBodies.count,
        [round(v * 10, 2) for v in (bb.minPoint.x, bb.minPoint.y, bb.minPoint.z, bb.maxPoint.x, bb.maxPoint.y, bb.maxPoint.z)]))
    return body


cl["build_cold_end"] = build_cold_end_v3
base["STEP"] = os.path.join(HERE, "hotend_cfd_domain_d3.step")


def run(_context: str):
    base["run"](_context)
    app = adsk.core.Application.get()
    app.activeDocument.name = "Hotend CFD domain D3"
    root = adsk.fusion.Design.cast(app.activeProduct).rootComponent
    for occ in root.occurrences:                                   # picture of the new heatsink only
        occ.isLightBulbOn = occ.component.name in ("Heatsink", "HotEnd")
    vp = app.activeViewport
    VO = adsk.core.ViewOrientations
    for view, name in ((VO.IsoTopRightViewOrientation, "iso"), (VO.RightViewOrientation, "side"), (VO.TopViewOrientation, "top")):
        cam = vp.camera
        cam.viewOrientation = view
        cam.isFitView = True
        vp.camera = cam
        vp.refresh()
        vp.saveAsImageFile(os.path.join(HERE, "results", f"design3_heatsink_{name}.png"), 900, 900)
    for occ in root.occurrences:
        occ.isLightBulbOn = True
