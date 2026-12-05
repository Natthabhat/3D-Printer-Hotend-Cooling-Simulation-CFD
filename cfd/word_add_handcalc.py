"""Add section 6 'hand calculation' (1-D thermal resistance network for Designs 1-3, compared with CFD) at the end of
Part 3. Opens the report in Word if needed, one undo record, never saves. Not re-runnable."""
import json, os, re, sys
from math import pi, sqrt, tanh
import win32com.client as win32
from wordops import Doc

CFD = r"C:\Users\natth\Documents\Asys Com aid\Ansys Project\cfd"
REPORT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(CFD), "Hotend_Cooling_Report.docx")   # a copy for dry runs

# ---------------- hand calculation ----------------
T0, TA = 220.0, 45.0
K_AIR, MU, RHO, CP = 0.0242, 1.79e-5, 1.225, 1006.0          # constant air properties of the CFD model
NU, PR = MU / RHO, MU * CP / K_AIR
VDOT = 2.40 / 3600                                            # fan operating point on the stall plateau (m3/s)
MCP = RHO * VDOT * CP
K_AL, K_SS, K_TI = 167.0, 16.27, 6.7
W_FREE, L_FLOW, L_FIN = 16.5e-3, 17.5e-3, 8.25e-3            # channel width beside the spine, fin depth, fin reach
PIN_W, PIN_T = 1.643e-3, 1.0e-3
A_SLOT = 922e-6                                               # D3 slot faces (in still air)


def r_hb(k):
    return 6e-3 / (k * pi * 2.5e-3 ** 2), 2e-3 / (k * pi * 1.46e-3 ** 2)


def channel(n, gap):
    a = n * gap * W_FREE
    v = VDOT / a
    dh = 2 * gap
    re = v * dh / NU
    x = L_FLOW / (dh * re * PR)
    nu = 7.55 + 0.024 * x ** -1.14 / (1 + 0.0358 * PR ** 0.17 * x ** -0.64)    # Stephan, parallel plates
    return dict(a=a, v=v, dh=dh, re=re, x=x, nu=nu, h=nu * K_AIR / dh)


def eta_plate(h, t):
    m = sqrt(2 * h / (K_AL * t)); ml = m * (L_FIN + t / 2); return ml, tanh(ml) / ml


def eta_pin(h):
    p, ac = 2 * (PIN_W + PIN_T), PIN_W * PIN_T
    m = sqrt(h * p / (K_AL * ac)); ml = m * (L_FIN + ac / p); return ml, tanh(ml) / ml


def network(rhb, rhs):
    tm = TA
    for _ in range(30):
        q = (T0 - tm) / (rhb + rhs); tm = TA + q / (2 * MCP)
    return q, tm, tm + q * rhs


SS, TI = r_hb(K_SS), r_hb(K_TI)
C5, C6 = channel(5, 1.106e-3), channel(6, 1.055e-3)
RE_PIN = C5["v"] * PIN_W / NU
NU_PIN = 0.664 * RE_PIN ** 0.5 * PR ** (1 / 3)
H_PIN = NU_PIN * K_AIR / PIN_W
FINS = {  # name: (h, area m2, (mLc, eta))
    "แบบเดิม / แบบพัฒนา 1": (C5["h"], 4634e-6, eta_plate(C5["h"], 1.0e-3)),
    "แบบพัฒนา 2": (C6["h"], 5980e-6, eta_plate(C6["h"], 0.7e-3)),
    "แบบพัฒนา 3 (ครีบเข็มเรียงตรงแนว)": (C5["h"], 5280e-6 - A_SLOT, eta_pin(C5["h"])),
    "แบบพัฒนา 3 (อุดมคติ: เยื้องร่อง)": (H_PIN, 5280e-6, eta_pin(H_PIN)),
}
RHS = {k: 1 / (e[1] * h * a) for k, (h, a, e) in FINS.items()}
CASES = [("แบบเดิม", sum(SS), RHS["แบบเดิม / แบบพัฒนา 1"], "stock_45C_pl"),
         ("แบบพัฒนา 1", sum(TI), RHS["แบบเดิม / แบบพัฒนา 1"], "design1_45C_pl"),
         ("แบบพัฒนา 2", sum(TI), RHS["แบบพัฒนา 2"], "design2_45C_pl"),
         ("แบบพัฒนา 3 (เรียงตรงแนว)", sum(TI), RHS["แบบพัฒนา 3 (ครีบเข็มเรียงตรงแนว)"], "design3_45C_pl"),
         ("แบบพัฒนา 3 (อุดมคติ)", sum(TI), RHS["แบบพัฒนา 3 (อุดมคติ: เยื้องร่อง)"], None)]
RES = {}
for name, rhb, rhs, tag in CASES:
    q, tm, thb = network(rhb, rhs)
    cfd = None
    if tag:
        r = json.load(open(os.path.join(CFD, "results", f"{tag}.json")))
        cfd = dict(thb=r["t_stub_avg"] - 273.15, ths=r["t_heatsink_max"] - 273.15, q=r["q_heatsink"])
    RES[name] = dict(rhb=rhb, rhs=rhs, q=q, tm=tm, thb=thb, cfd=cfd)
# self-check against the values worked in chat
assert [round(RES[n]["thb"], 1) for n in ("แบบเดิม", "แบบพัฒนา 1", "แบบพัฒนา 2", "แบบพัฒนา 3 (เรียงตรงแนว)",
                                          "แบบพัฒนา 3 (อุดมคติ)")] == [56.3, 49.8, 49.1, 50.1, 47.8]
D1 = RES["แบบพัฒนา 1"]
SENS = (T0 - TA) * sum(TI) / (sum(TI) + D1["rhs"]) ** 2                     # dT_hb / dR_hs, °C per K/W
cfd_rhs = [(v["cfd"]["ths"] - TA) / v["cfd"]["q"] for v in RES.values() if v["cfd"]]
diffs = [v["thb"] - v["cfd"]["thb"] for v in RES.values() if v["cfd"]]
f1, f2 = (lambda x: f"{x:.1f}"), (lambda x: f"{x:.2f}")

# ---------------- Word ----------------
try:
    wd = win32.GetActiveObject("Word.Application")
except Exception:
    wd = win32.Dispatch("Word.Application")
wd.Visible = True
if not any(wd.Documents(i).Name == os.path.basename(REPORT) for i in range(1, wd.Documents.Count + 1)):
    wd.Documents.Open(REPORT)
w = Doc(os.path.basename(REPORT))
assert w.find("การคำนวณด้วยมือเพื่อตรวจสอบผล") is None, "hand calculation is already in the report"


PAGE_BREAKS = w.doc.Content.Text.count("\x0c")


def intact(step):
    """Earlier runs lost the 'P' of the Part 4 heading and the page break before it: stop at the first sign."""
    assert w.find("Part 4: Comparison and Conclusion") is not None, f"Part 4 heading damaged after: {step}"
    assert w.doc.Content.Text.count("\x0c") == PAGE_BREAKS, f"a page break was lost after: {step}"

head_ref = w.find("5) การตรวจสอบความถูกต้องของผลการคำนวณ").Paragraphs(1)
sub_ref = w.find("5.1) การลู่เข้าและสมดุลมวล/พลังงาน").Paragraphs(1)
body_ref = w.find("จากผลการวิเคราะห์ของแบบเดิม แนวทางในการพัฒนา").Paragraphs(1)
title_ref = w.find("ผลของแบบจำลองความปั่นป่วนต่อแบบพัฒนา 2").Paragraphs(1)
ref_table = next(w.doc.Tables(i) for i in range(1, w.doc.Tables.Count + 1)
                 if w.doc.Tables(i).Cell(1, 1).Range.Text.startswith("แบบจำลอง"))
last = w.find("การเปลี่ยนแบบจำลองความปั่นป่วนทำให้อุณหภูมิทางเข้าฮีตเบรกเปลี่ยน").Paragraphs(1)


SUB = re.compile("|".join(map(re.escape, ["R_hb", "R_hs", "T_hb", "D_h", "L_c", "L_f", "A_c", "c_p", "η_f", "Re_L"])))


def sub_in(rng):
    """'R_hb' -> R with subscript 'hb' inside one plain-text range (positions taken from its own text, last first;
    never a document-wide Find: on equations that deleted whole paragraphs)."""
    start, text = rng.Start, rng.Text
    for m in reversed(list(SUB.finditer(text))):
        a, i = start + m.start(), m.group().index("_")
        w.doc.Range(a + i, a + i + 1).Delete()
        w.doc.Range(a + i, a + len(m.group()) - 1).Font.Subscript = True


def add(prev, text, ref, sub=True):
    n = w.para_after(prev, text)
    w.paint(ref.Range, n.Range)
    w.thai_size(n.Range)
    if sub:
        sub_in(n.Range)
    intact(text[:30])
    return n


EQS = []


def eq(prev, linear):
    """Equation paragraph as linear text; build_equations() turns them into Word equations at the end, because a new
    paragraph inserted after a built equation merged into the next one (it took the 'P' of the Part 4 heading)."""
    # Word reads "Pr" and "Re" as function names; building such an equation swallowed its paragraph mark and the next
    # letter. A zero-width space inside the names stops that and stays invisible.
    linear = linear.replace("Pr", "P​r").replace("Re", "R​e")
    n = add(prev, linear, body_ref, sub=False)
    n.Format.Alignment, n.Format.FirstLineIndent = 1, 0
    EQS.append(n.Range.Start)
    return n


def build_equations():
    for s in reversed(EQS):                      # last first: building one shifts the positions after it
        r = w.doc.Range(s, s).Paragraphs(1).Range
        r.MoveEnd(1, -1)
        nxt = w.doc.Range(r.End, r.End + 12).Text
        w.doc.OMaths.Add(r)
        r.OMaths(1).BuildUp()
        m = w.doc.Range(s, s).Paragraphs(1).Range.OMaths(1).Range
        assert w.doc.Range(m.End, m.End + 12).Text == nxt, f"equation at {s} swallowed the next paragraph"
    intact("building equations")


def table(prev, title, rows):
    t = add(prev, title, title_ref)
    w.numbered(t.Range, "ตารางที่", "Table")
    tail = w.table_after(t, rows, ref_table)
    tb = tail.Previous().Range.Tables(1)
    tb.Range.Font.Underline = 0                                     # cells inherited the heading's underline
    for c in tb.Range.Cells:
        sub_in(c.Range)
        for i, ch in enumerate(c.Range.Text):      # TH SarabunPSK has no Greek: η showed as a box on screen
            if 0x370 <= ord(ch) <= 0x3FF:
                g = w.doc.Range(c.Range.Start + i, c.Range.Start + i + 1)
                g.Font.Name = g.Font.NameBi = "Calibri"
                g.Font.Size = g.Font.SizeBi = round(g.Font.Size * 0.75 * 2) / 2      # Calibri looks bigger at the same pt
    intact("table " + title)
    return tail


with w.undo_record("Add hand calculation (section 6)"):
    p = add(last, "6) การคำนวณด้วยมือเพื่อตรวจสอบผล (Hand Calculation)", head_ref)
    p = add(p, "เพื่อตรวจสอบผลจาก CFD ของแบบพัฒนาทั้ง 3 แบบ จึงประมาณอุณหภูมิทางเข้าฮีตเบรกด้วยวงจรความต้านทานความร้อนแบบหนึ่งมิติ "
               "ความร้อนไหลจากลำตัวหัวฉีด (220 °C) ผ่านฮีตเบรก (R_hb) เข้าสู่ฮีตซิงก์ แล้วระบายสู่อากาศ (R_hs) โดยมีสมมติฐานดังนี้ "
               "(1) ไม่คิดการพาความร้อนที่ผิวข้างของฮีตเบรก (2) อากาศจากพัดลมทั้งหมดไหลผ่านช่องครีบ ด้วยอัตราการไหล "
               f"{VDOT * 3600:.2f} m³/h ซึ่งเป็นจุดทำงานบนช่วงกราฟแบนของพัดลม (3) สัมประสิทธิ์การพาความร้อนสม่ำเสมอทั่วผิวฮีตซิงก์ "
               "(4) ใช้อุณหภูมิอากาศเฉลี่ยระหว่างทางเข้าและทางออก และ (5) ใช้คุณสมบัติอากาศเดียวกับแบบจำลอง CFD "
               f"(k = {K_AIR} W/m·K, ν = {NU * 1e5:.3f} × 10⁻⁵ m²/s, Pr = {PR:.3f})", body_ref)
    p = eq(p, "Q=(T_0-T_air)/(R_hb+R_hs)")
    p = eq(p, "T_hb=T_air+Q R_hs")
    p = eq(p, "T_air=T_∞+Q/(2ṁc_p )")
    p = add(p, f"โดย ṁc_p = ρV̇c_p = 1.225 × ({VDOT * 3600:.2f}/3600) × 1006 = {MCP:.3f} W/K", body_ref)

    p = add(p, "6.1) ความต้านทานความร้อนของฮีตเบรก", sub_ref)
    p = add(p, "ฮีตเบรกประกอบด้วยคอ Ø5.0 mm ยาว 6 mm และแกน Ø2.92 mm ยาว 2 mm ก่อนเข้าซ็อกเก็ตของฮีตซิงก์ "
               "คิดเป็นความต้านทานการนำความร้อนต่ออนุกรมกัน", body_ref)
    p = eq(p, "R_hb=L_1/(kA_1 )+L_2/(kA_2 )")
    p = table(p, "ความต้านทานความร้อนของฮีตเบรก", [
        ["ส่วน", "ขนาด", "A (mm²)", f"R เหล็กกล้าไร้สนิม k = {K_SS} (K/W)", f"R ไทเทเนียม k = {K_TI} (K/W)"],
        ["คอ", "Ø5.0 × 6 mm", f2(pi * 2.5 ** 2), f2(SS[0]), f2(TI[0])],
        ["แกนก่อนเข้าซ็อกเก็ต", "Ø2.92 × 2 mm", f2(pi * 1.46 ** 2), f2(SS[1]), f2(TI[1])],
        ["รวม R_hb", "–", "–", f1(sum(SS)), f1(sum(TI))]])
    p = add(p, f"การเปลี่ยนเป็นไทเทเนียมเพิ่มความต้านทานของฮีตเบรก {sum(TI) / sum(SS):.1f} เท่า ({f1(sum(SS))} → {f1(sum(TI))} K/W) "
               "ซึ่งเป็นการเปลี่ยนแปลงหลักของแบบพัฒนา 1", body_ref)

    p = add(p, "6.2) สัมประสิทธิ์การพาความร้อนในช่องครีบ", sub_ref)
    p = add(p, "ความเร็วลมในช่องครีบ V = V̇/(n s W) โดย n คือจำนวนช่อง s คือระยะห่างระหว่างครีบ และ W = 21 − 4.5 = 16.5 mm "
               "(ความกว้างหักผนังกลาง) การไหลในช่องครีบเป็นแบบราบเรียบที่กำลังพัฒนาระหว่างแผ่นขนาน จึงใช้สมการของ Stephan "
               "(Shah & London, 1978) โดย L = 17.5 mm คือความยาวครีบตามทิศลม", body_ref)
    p = eq(p, "Nu_m=7.55+(0.024 X^(-1.14))/(1+0.0358 〖Pr〗^0.17 X^(-0.64) )")
    p = eq(p, "X=L/(D_h Re Pr),  h=(Nu_m k)/D_h")
    p = add(p, "สำหรับแบบพัฒนา 3 หากชั้นขอบเขต (Boundary Layer) เริ่มใหม่ที่ครีบเข็มทุกแท่ง (ยาว 1.643 mm ตามทิศลม) "
               "ใช้สมการแผ่นเรียบแบบราบเรียบ (Incropera et al., 2011)", body_ref)
    p = eq(p, "Nu_L=0.664 〖Re〗_L^(1/2) 〖Pr〗^(1/3)")
    p = table(p, "ความเร็วลมและสัมประสิทธิ์การพาความร้อนในช่องครีบ", [
        ["แบบ", "ช่องครีบ", "V (m/s)", "D_h (mm)", "Re", "X", "Nu", "h (W/m²·K)"],
        ["แบบเดิม / 1 / 3", "5 × 1.106 mm", f2(C5["v"]), f2(C5["dh"] * 1e3), f"{C5['re']:.0f}", f"{C5['x']:.4f}",
         f1(C5["nu"]), f"{C5['h']:.0f}"],
        ["แบบพัฒนา 2", "6 × 1.055 mm", f2(C6["v"]), f2(C6["dh"] * 1e3), f"{C6['re']:.0f}", f"{C6['x']:.4f}",
         f1(C6["nu"]), f"{C6['h']:.0f}"],
        ["แบบพัฒนา 3 (อุดมคติ)", "ครีบเข็มยาว 1.643 mm", f2(C5["v"]), "–", f"{RE_PIN:.0f} (Re_L)", "–",
         f1(NU_PIN), f"{H_PIN:.0f}"]])

    p = add(p, "6.3) ประสิทธิภาพครีบและความต้านทานความร้อนของฮีตซิงก์", sub_ref)
    p = add(p, "ครีบยื่นจากผนังกลางยาว L_f = 8.25 mm (อะลูมิเนียม k = 167 W/m·K) สำหรับครีบแผ่น m = √(2h/kt) และสำหรับครีบเข็ม "
               "m = √(hP/kA_c) (P = 5.29 mm, A_c = 1.643 mm²) โดย L_c คือความยาวครีบที่ปรับแก้", body_ref)
    p = eq(p, "η_f=tanh(mL_c )/(mL_c ),  R_hs=1/(η_f hA)")
    p = add(p, "แบบพัฒนา 3 คำนวณ 2 กรณี (ก) กรณีอุดมคติ: ชั้นขอบเขตเริ่มใหม่ทุกแท่งและใช้พื้นที่ผิวทั้งหมด "
               "(ข) กรณีครีบเข็มเรียงตรงแนว (In-line) ตามแบบจริง: ครีบเข็มด้านท้ายอยู่ในแนวกระแสลมร้อนของครีบด้านหน้า "
               "ชั้นขอบเขตจึงไม่เริ่มใหม่ ใช้ h เท่าช่องครีบปกติ และไม่นับผิวในร่องตัด 922 mm² ซึ่งเป็นอากาศนิ่งตามภาพความเร็วลม "
               "เหลือพื้นที่ 4,358 mm²", body_ref)
    p = table(p, "ประสิทธิภาพครีบและความต้านทานความร้อนของฮีตซิงก์", [
        ["แบบ", "h (W/m²·K)", "A (mm²)", "mL_c", "η_f", "R_hs (K/W)"]] +
        [[k, f"{h:.0f}", f"{a * 1e6:,.0f}", f"{e[0]:.3f}", f"{e[1]:.3f}", f2(RHS[k])] for k, (h, a, e) in FINS.items()])

    p = add(p, "6.4) ผลการคำนวณด้วยมือเทียบกับ CFD", sub_ref)
    p = add(p, f"แทนค่าในวงจรความต้านทาน (วนคำนวณอุณหภูมิอากาศเฉลี่ย) ตัวอย่างแบบพัฒนา 1: Q = (220 − {f2(D1['tm'])})/"
               f"({f1(D1['rhb'])} + {f2(D1['rhs'])}) = {f2(D1['q'])} W และ T_hb = {f2(D1['tm'])} + {f2(D1['q'])} × "
               f"{f2(D1['rhs'])} = {f1(D1['thb'])} °C", body_ref)
    p = table(p, "อุณหภูมิทางเข้าฮีตเบรกจากการคำนวณด้วยมือเทียบกับ CFD", [
        ["แบบ", "R_hb (K/W)", "R_hs (K/W)", "Q (W)", "T_hb มือ (°C)", "T_hb CFD (°C)", "ผลต่าง (°C)"]] +
        [[n, f1(v["rhb"]), f2(v["rhs"]), f2(v["q"]), f1(v["thb"]),
          f2(v["cfd"]["thb"]) if v["cfd"] else "–",
          f"{v['thb'] - v['cfd']['thb']:+.1f}" if v["cfd"] else "–"] for n, v in RES.items()])
    add(p, f"การคำนวณด้วยมือได้อุณหภูมิต่ำกว่า CFD {min(abs(d) for d in diffs):.1f}–{max(abs(d) for d in diffs):.1f} °C "
           "แต่เรียงลำดับแบบเหมือนกัน (แบบพัฒนา 2 ดีที่สุด แบบพัฒนา 1 และ 3 ใกล้เคียงกัน) และยืนยันว่าการเปลี่ยนวัสดุฮีตเบรกมีผลมากที่สุด "
           f"เนื่องจาก R_hb ≈ {sum(TI):.0f} K/W มากกว่า R_hs ≈ 2 K/W มาก อุณหภูมิทางเข้าฮีตเบรกจึงเปลี่ยนเพียงประมาณ {SENS:.1f} °C "
           "ต่อ R_hs ที่เปลี่ยน 1 K/W การพัฒนาครีบจึงให้ผลน้อย ผลต่างจาก CFD เกิดจากความคลาดเคลื่อน 2 ส่วนที่หักล้างกันบางส่วน คือ "
           f"(1) ไม่คิดความร้อนที่ระบายออกจากผิวคอฮีตเบรก ทำให้ Q ที่เข้าฮีตซิงก์ ({f2(D1['q'])} W) สูงกว่า CFD "
           f"({f2(D1['cfd']['q'])} W) และ (2) สมมติให้อากาศทั้งหมดไหลผ่านช่องครีบด้วย h สม่ำเสมอ ทำให้ R_hs "
           f"({RHS['แบบพัฒนา 2']:.1f}–{RHS['แบบพัฒนา 3 (ครีบเข็มเรียงตรงแนว)']:.1f} K/W) "
           f"ต่ำกว่าค่าจาก CFD ({min(cfd_rhs):.1f}–{max(cfd_rhs):.1f} K/W) ซึ่งมีลมบางส่วนไหลอ้อมใต้ฮีตซิงก์ "
           "ผลการคำนวณด้วยมือจึงใช้ตรวจสอบแนวโน้มและขนาดของการเปลี่ยนแปลง ไม่ใช่ใช้แทน CFD "
           f"กรณีอุดมคติของแบบพัฒนา 3 ({f1(RES['แบบพัฒนา 3 (อุดมคติ)']['thb'])} °C) แสดงว่าหากเยื้องร่องตัดของแต่ละชั้น "
           "(Staggered / Offset Pin) ให้ชั้นขอบเขตเริ่มใหม่ อาจลดอุณหภูมิได้อีกประมาณ "
           f"{D1['thb'] - RES['แบบพัฒนา 3 (อุดมคติ)']['thb']:.0f} °C เทียบกับแบบพัฒนา 1 แต่ยังไม่ได้ตรวจสอบด้วย CFD", body_ref)

    ref = w.find("I. B. Celik, U. Ghia")
    assert ref is not None
    w.para_after(ref.Paragraphs(1), "R. K. Shah and A. L. London, Laminar Flow Forced Convection in Ducts. New York, NY, USA: "
                                    "Academic Press, 1978.")
    build_equations()
    w.doc.Fields.Update()

print("skipped:", w.skipped or "none")
for n, v in RES.items():
    print(f"{n:28s} Rhb {v['rhb']:.1f} Rhs {v['rhs']:.2f} Q {v['q']:.2f} Thb {v['thb']:.2f}",
          f"CFD {v['cfd']['thb']:.2f}" if v["cfd"] else "")
