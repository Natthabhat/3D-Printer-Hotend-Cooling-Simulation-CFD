"""Add Design 3 (pin-fin heatsink) to the report: opens it in Word if needed, edits as one undo record, never saves.
Not re-runnable: stops if Design 3 is already in the report."""
import json, os
import numpy as np
import win32com.client as win32
from wordops import Doc
from run_case import fan_table, A_FAN

CFD = r"C:\Users\natth\Documents\Asys Com aid\Ansys Project\cfd"
RES = os.path.join(CFD, "results")
TABLE = fan_table()
f2 = lambda x: f"{x:.2f}"
mark = lambda t: "✓" if t <= 50.0 else "✗"


def load(tag):  # same quantities as word_revise.load (importing word_revise would re-run its edits)
    r = json.load(open(os.path.join(RES, f"{tag}.json")))
    v = r["fan_vol"] / A_FAN
    return dict(hb=r["t_stub_avg"] - 273.15, hs=r["t_heatsink_max"] - 273.15, q=r["q_heatsink"], flow=r["fan_vol"] * 3600,
                dp=float(np.interp(v, [p[0] for p in TABLE], [p[1] for p in TABLE])),
                d50=max(abs(r["change_last50"][k]) for k in ("t_stub_avg", "t_heatsink_max")),
                mass=r["balance"]["mass_imbalance_pct"], energy=r["balance"]["energy_imbalance_pct"],
                q_in=r["balance"]["q_nozzle_out"])


assert f"{load('design2_45C_pl')['dp']:.1f}" == "22.2", "loader must reproduce the report's Design 2 ΔP"
REPORT = os.path.join(os.path.dirname(CFD), "Hotend_Cooling_Report.docx")
D1, D2, D3 = load("design1_45C_pl"), load("design2_45C_pl"), load("design3_45C_pl")
CELLS_D3, AREA_D3, VOL_D3 = 454579, 5280, 2430      # mesh_d3_log.txt / Fusion (cfd_geometry_d3.py output)

try:
    wd = win32.GetActiveObject("Word.Application")
except Exception:
    wd = win32.Dispatch("Word.Application")
wd.Visible = True
if not any(wd.Documents(i).Name == os.path.basename(REPORT) for i in range(1, wd.Documents.Count + 1)):
    wd.Documents.Open(REPORT)

w = Doc()
assert w.find("แบบพัฒนา 3 (ฮีตเบรกไทเทเนียม") is None, "Design 3 is already in the report"


def row_table(head):
    for i in range(1, w.doc.Tables.Count + 1):
        t = w.doc.Tables(i)
        if t.Cell(1, 1).Range.Text.rstrip("\r\x07").strip() == head:
            return t
    raise LookupError(head)


def add_row(head, values):
    t = row_table(head)
    t.Rows.Add()
    for j, v in enumerate(values, 1):
        c = t.Cell(t.Rows.Count, j).Range
        c.Text = v
        c.HighlightColorIndex = 0
        w.thai_size(c)


with w.undo_record("Add Design 3 (pin fins)"):
    # 1.3 mesh
    assert w.replace("แบบพัฒนา 2: 441,435 เซลล์ (Orthogonal Quality ต่ำสุด 0.20)",
                     f"แบบพัฒนา 2: 441,435 เซลล์ และแบบพัฒนา 3: {CELLS_D3:,} เซลล์ (Orthogonal Quality ต่ำสุด 0.20 ทั้งสองแบบ)")

    # Part 3 §4: Design 3 after the last Design 2 figure
    body_ref = w.find("จากผลการวิเคราะห์ของแบบเดิม แนวทางในการพัฒนา").Paragraphs(1)
    cap_ref = w.find("รูปแสดงความเร็วอากาศผ่านช่องครีบของแบบพัฒนา 2").Paragraphs(1)

    def body(prev, text, lead=""):
        n = w.para_after(prev, lead + text)
        w.paint(body_ref.Range, n.Range)
        w.thai_size(n.Range)
        if lead:
            r = w.doc.Range(n.Range.Start, n.Range.Start + len(lead))
            r.Font.Bold = r.Font.BoldBi = True
        return n

    def figure(prev, path, width, caption):
        pic = w.picture_after(prev, path, width)
        cap = w.para_after(pic, caption)
        w.paint(cap_ref.Range, cap.Range)
        w.thai_size(cap.Range)
        w.numbered(cap.Range, "รูปที่", "Figure")
        return cap

    p = body(cap_ref,
             "ใช้ฮีตเบรกไทเทเนียมเช่นเดียวกับแบบพัฒนา 1 และ 2 ร่วมกับฮีตซิงก์แบบครีบเข็มในลักษณะเดียวกับฮีตซิงก์ระบายความร้อนชิป"
             "บนแผงวงจรคอมพิวเตอร์ (Cross-cut Heatsink) ภายในขนาดเดิม 17.5 × 21 × 18.5 mm และใช้พัดลมเดิม โดยใช้ครีบแนวนอน "
             "5 ชั้น หนา 1.0 mm แล้วตัดร่องตั้งฉากกับทิศทางลม 6 ร่อง กว้าง 1.0 mm ทำให้ครีบแต่ละชั้นกลายเป็นครีบเข็มสี่เหลี่ยม "
             "7 แท่ง ขนาดหน้าตัด 1.64 × 1.0 mm ครีบตั้งด้านล่าง 5 ครีบต่อข้างถูกตัดในลักษณะเดียวกัน ส่วนผนังกลาง แผ่นฐาน "
             f"และครีบบนสุดคงไว้เป็นชิ้นตันเพื่อนำความร้อน พื้นที่ผิว {AREA_D3:,} mm² (มากกว่าแบบเดิม 14% แต่น้อยกว่าแบบพัฒนา 2 "
             f"ประมาณ 12%) และปริมาตร {VOL_D3:,} mm³ (น้อยกว่าแบบพัฒนา 2 ประมาณ 11%)",
             lead="แบบพัฒนา 3 (ฮีตเบรกไทเทเนียม + ฮีตซิงก์แบบครีบเข็ม Pin Fin): ")
    p = figure(p, os.path.join(RES, "design3_heatsink_iso.png"), 300,
               "รูปแสดงฮีตซิงก์แบบพัฒนา 3 แบบครีบเข็ม (Pin Fin) ครีบ 5 ชั้น ตัดร่อง 6 ร่อง เป็นครีบเข็ม 7 แท่งต่อชั้น")
    p = figure(p, os.path.join(RES, "design3_45C_pl", "temp_solids_iso.png"), 400,
               "รูปแสดงการกระจายอุณหภูมิของแบบพัฒนา 3 (อากาศแวดล้อม 45 °C, ช่วงสี 45–60 °C; หัวฉีด 220 °C แสดงเป็นสีแดงเกินช่วง)")
    p = figure(p, os.path.join(RES, "design3_45C_pl", "velocity_section_fins.png"), 400,
               "รูปแสดงความเร็วอากาศผ่านช่องครีบของแบบพัฒนา 3 (y = −6 mm)")
    body(p, f"แบบพัฒนา 3 มีอุณหภูมิทางเข้าฮีตเบรก {f2(D3['hb'])} °C และฮีตซิงก์สูงสุด {f2(D3['hs'])} °C ซึ่งเกินเกณฑ์เล็กน้อย "
            f"ใกล้เคียงกับแบบพัฒนา 1 ({f2(D1['hb'])} °C) และสูงกว่าแบบพัฒนา 2 ประมาณ {D3['hb'] - D2['hb']:.1f} °C "
            "ภาพความเร็วลมแสดงว่าอากาศจากท่อนำลมไหลผ่านช่องระหว่างชั้นครีบในแนวนอนเป็นหลัก ส่วนร่องตัดแนวตั้งมีความเร็วลมต่ำ "
            "ครีบเข็มจะได้ประโยชน์เมื่ออากาศไหลผ่านรอบแท่งได้หลายทิศทาง เช่น พัดลมเป่าลงตั้งฉากกับฐาน แต่ในฮอตเอนด์นี้ท่อนำลม"
            "บังคับให้อากาศไหลขนานกับชั้นครีบ การตัดร่องจึงลดพื้นที่ผิวและเนื้อโลหะโดยเพิ่มการระบายความร้อนได้น้อย "
            "ผลต่างจากแบบพัฒนา 2 อยู่ในระดับเดียวกับความไม่แน่นอนจาก Mesh (หัวข้อ 5.2)")

    # 5.1 balances
    assert w.replace("ค่าความไม่สมดุลทุกกรณีน้อยกว่า 0.01%", "ค่าความไม่สมดุลทุกกรณีน้อยกว่า 0.02%")
    add_row("กรณี", ["แบบพัฒนา 3", f"{D3['mass']:.4f}", f"{D3['energy']:.4f}", f2(D3["q_in"]), f"{D3['d50']:.1e}"])

    # Part 4 comparison + conclusion + limitations
    add_row("แบบ", ["แบบพัฒนา 3", f"{f2(D3['hb'])} {mark(D3['hb'])}", f"{f2(D3['hs'])} {mark(D3['hs'])}", f2(D3["q"]),
                    f"{D3['dp']:.1f}"])
    assert w.replace("ทั้งสองแบบพัฒนามีอุณหภูมิต่ำกว่าแบบเดิม", "ทุกแบบพัฒนามีอุณหภูมิต่ำกว่าแบบเดิม")
    concl = w.find("ที่อุณหภูมิหัวฉีด 220 °C (พิมพ์ PLA) และอากาศแวดล้อม 45 °C แบบเดิม").Paragraphs(1)
    end = concl.Range.End - 1
    w.doc.Range(end, end).InsertAfter(
        f" แบบพัฒนา 3 (ฮีตเบรกไทเทเนียม + ฮีตซิงก์แบบครีบเข็ม) ได้ {f2(D3['hb'])} °C และ {f2(D3['hs'])} °C ซึ่งเกินเกณฑ์เล็กน้อย "
        "เนื่องจากอากาศไหลตามช่องระหว่างชั้นครีบเป็นหลัก ร่องตัดแนวตั้งจึงช่วยได้น้อยแต่ลดพื้นที่ผิวลง "
        "แบบพัฒนา 2 จึงยังเป็นแบบที่ดีที่สุด")
    w.thai_size(concl.Range)
    assert w.replace("ส่วนแบบเดิมและแบบพัฒนา 1 ใช้การตั้งค่า Mesh เดียวกันแต่ไม่ได้ศึกษาแยก",
                     "ส่วนแบบเดิม แบบพัฒนา 1 และแบบพัฒนา 3 ใช้การตั้งค่า Mesh เดียวกันแต่ไม่ได้ศึกษาแยก")
    w.doc.Fields.Update()

print("skipped:", w.skipped or "none")
print(f"D3 hb {D3['hb']:.2f} hs {D3['hs']:.2f} Q {D3['q']:.3f} flow {D3['flow']:.2f} dp {D3['dp']:.1f} "
      f"mass {D3['mass']:.4f} energy {D3['energy']:.4f} q_in {D3['q_in']:.2f} d50 {D3['d50']:.1e}")
