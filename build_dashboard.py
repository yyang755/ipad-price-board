#!/usr/bin/env python3
"""自动读取最新抓取的 price_anchors_all_*.csv，生成全系列 iPad 最新报价速查看板（HTML 单文件，含语音播报）。"""
import csv
import glob
import html
import json
import os
import re
from collections import defaultdict

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "output")
IS_SITE_REPO = os.path.exists(os.path.join(BASE_DIR, ".git")) or os.path.basename(BASE_DIR) == "site"
SITE_DIR = BASE_DIR if IS_SITE_REPO else os.path.join(BASE_DIR, "site")

CAT_ORDER = [
    ("25pro 11寸", "2025款 iPad Pro 11寸 (M5)", "近30天"),
    ("25pro 13寸", "2025款 iPad Pro 13寸 (M5)", "近30天"),
    ("Pro 2024款11寸", "2024款 iPad Pro 11寸 (M4)", "近90天"),
    ("Pro 2024款13寸", "2024款 iPad Pro 13寸 (M4)", "近90天"),
    ("Pro 2022款11寸", "2022款 iPad Pro 11寸 (M2)", "近90天"),
    ("Pro 2022款12.9寸", "2022款 iPad Pro 12.9寸 (M2)", "近90天"),
    ("Pro 2021款11寸", "2021款 iPad Pro 11寸 (M1)", "近90天"),
    ("Pro 2021款12.9寸", "2021款 iPad Pro 12.9寸 (M1)", "近90天"),
    ("Pro 2020款11寸", "2020款 iPad Pro 11寸", "近90天"),
    ("Pro 2020款12.9寸", "2020款 iPad Pro 12.9寸", "近90天"),
    ("18pro 12.9寸", "2018款 iPad Pro 12.9寸", "近90天"),
    ("17pro Max", "17pro Max / 其他老款Pro", "近90天"),
    ("13pro", "老款 Pro", "近90天"),
    ("pro第一代", "iPad Pro 第一代", "近90天"),
    ("Air8 11寸", "iPad Air 8 (11寸)", "近90天"),
    ("Air8 13", "iPad Air 8 (13寸)", "近90天"),
    ("Air7 11寸", "iPad Air 7 (11寸)", "近90天"),
    ("Air7 13寸", "iPad Air 7 (13寸)", "近90天"),
    ("Air6 11寸", "iPad Air 6 (11寸)", "近90天"),
    ("Air6 13寸", "iPad Air 6 (13寸)", "近90天"),
    ("Air5", "iPad Air 5", "近90天"),
    ("Air4", "iPad Air 4", "近90天"),
    ("Mini7", "iPad Mini 7", "近90天"),
    ("Mini6", "iPad Mini 6", "近90天"),
    ("Mini5", "iPad Mini 5", "近90天"),
    ("mini4", "iPad Mini 4", "近90天"),
    ("11代", "iPad 11代", "近90天"),
    ("11代（A16）", "iPad 11代 (A16)", "近90天"),
    ("10代", "iPad 10代", "近90天"),
    ("9代", "iPad 9代", "近90天"),
    ("8代", "iPad 8代", "近90天"),
    ("7代", "iPad 7代", "近90天"),
    ("6代", "iPad 6代", "近90天"),
    ("键盘", "苹果妙控键盘 / 配件", "近90天"),
]

CAP_ORDER = {
    "32G": 0, "64G": 1, "128G": 2, "256G": 3, "512G": 4,
    "1TB": 5, "2TB": 6, "11寸": 7, "12.9寸": 8, "13寸": 9, "通用": 10, "未标": 11,
}


def load_csv(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def pval(r):
    s = re.sub(r"[^\d.]", "", str(r.get("锚点价格(元)", "")))
    return int(float(s)) if s else 0


def get_cap(t, cat):
    if cat == "键盘":
        if "13" in t: return "13寸"
        if "12.9" in t: return "12.9寸"
        if "11" in t: return "11寸"
        return "通用"
    tl = t.lower()
    if "2tb" in tl or "2t" in tl: return "2TB"
    if "1tb" in tl or "1t" in tl: return "1TB"
    if "512" in tl: return "512G"
    if "256" in tl: return "256G"
    if "128" in tl: return "128G"
    if "64" in tl: return "64G"
    if "32" in tl: return "32G"
    return "未标"


def get_cond(t):
    if "未拆封" in t or "未激活" in t: return "全新"
    if "99新" in t: return "99新"
    if "98新" in t: return "98新"
    if "95新" in t: return "95新"
    if "9新" in t: return "9新"
    if "8新" in t: return "8新"
    return "未标"


def get_bat(t):
    m = re.search(r"(?:本机)?电池\s*(\d{2,3})%?", t)
    return f"电池{m.group(1)}%" if m else ""


def get_region(t, cat):
    if cat == "键盘":
        if "白" in t: return "白色"
        if "黑" in t: return "黑色"
        return "配件"
    if "资源机" in t:
        return "外版/未标"
    return "国行" if "国行" in t else "外版/未标"


def series_of(cat):
    if cat in ("25pro 11寸", "25pro 13寸", "Pro 2024款11寸", "Pro 2024款13寸"):
        return "pro_new"
    if "pro" in cat.lower():
        return "pro_old"
    if "air" in cat.lower():
        return "air"
    if "mini" in cat.lower():
        return "mini"
    if "代" in cat:
        return "num"
    return "acc"


def format_speak_date(tstr):
    s = str(tstr or "")
    m = re.search(r"\d{4}-(\d{1,2})-(\d{1,2})", s)
    if not m:
        m = re.search(r"(?<!\d)(\d{1,2})-(\d{1,2})(?!\d)", s)
    if m:
        return f"{int(m.group(1))}月{int(m.group(2))}号"
    return ""


def main():
    files = sorted(glob.glob(os.path.join(OUT_DIR, "price_anchors_all_*.csv")))
    if not files:
        raise SystemExit("未找到 price_anchors_all_*.csv")

    latest_path = files[-1]
    latest_rows = load_csv(latest_path)
    latest_scrape = latest_rows[0].get("抓取时间", "") if latest_rows else ""
    latest_date = latest_scrape[:10] if len(latest_scrape) >= 10 else os.path.basename(latest_path)

    present_cats = {r.get("分类", "").strip() for r in latest_rows}
    combined = []
    for r in latest_rows:
        r["_src"] = "latest"
        r["_src_date"] = latest_date[5:] if len(latest_date) == 10 else latest_date
        combined.append(r)

    fallback_notes = []
    if len(files) >= 2:
        prev_rows = load_csv(files[-2])
        prev_date = prev_rows[0].get("抓取时间", "")[:10] if prev_rows else "上期"
        prev_short = prev_date[5:] if len(prev_date) == 10 else prev_date
        prev_by_cat = defaultdict(list)
        for r in prev_rows:
            prev_by_cat[r.get("分类", "").strip()].append(r)
        for cat_key, _, _ in CAT_ORDER:
            if cat_key not in present_cats and prev_by_cat.get(cat_key):
                for r in prev_by_cat[cat_key]:
                    r["_src"] = "fallback"
                    r["_src_date"] = f"{prev_short}兜底"
                    combined.append(r)
                fallback_notes.append(f"{cat_key}({len(prev_by_cat[cat_key])}条,{prev_short}兜底)")

    all_items = []
    for r in combined:
        cat = r.get("分类", "").strip()
        t = r.get("原始完整标题", "")
        real_cat = cat
        is_mistag = False
        if cat == "25pro 11寸" and "2024款" in t:
            real_cat = "Pro 2024款11寸"
            is_mistag = True
        all_items.append({
            "cat": real_cat,
            "series": series_of(real_cat),
            "is_mistag": is_mistag,
            "src": r["_src"],
            "src_date": r["_src_date"],
            "cap": get_cap(t, real_cat),
            "reg": get_region(t, real_cat),
            "cond": get_cond(t),
            "bat": get_bat(t),
            "is_res": "资源机" in t,
            "is_cell": ("蜂窝" in t or "5G" in t or "4G" in t),
            "is_nano": "纳米" in t,
            "price": pval(r),
            "time": r.get("发布时间", ""),
            "code": r.get("货号", ""),
            "title": t,
            "url": r.get("商品链接", ""),
        })
    all_items.sort(key=lambda x: x["time"], reverse=True)

    def render_group(cat_key, label, sublabel):
        sub = [x for x in all_items if x["cat"] == cat_key]
        if not sub:
            return ""
        ser = series_of(cat_key)
        speak_model = re.sub(r"[()（）]", " ", label)
        speak_model = re.sub(r"\s+", " ", speak_model).strip()
        groups = defaultdict(list)
        for x in sub:
            groups[(x["cap"], x["reg"])].append(x)
        boxes = []
        for (cap, reg), lst in sorted(
            groups.items(),
            key=lambda kv: (CAP_ORDER.get(kv[0][0], 99), 0 if kv[0][1] in ("国行", "黑色") else 1),
        ):
            lst.sort(key=lambda x: x["time"], reverse=True)
            top = lst[0]
            reg_cls = "mb-cn" if reg == "国行" else ("mb-kb" if reg in ("黑色", "白色", "配件") else "mb-noncn")
            extra = []
            if top["is_res"]: extra.append('<span class="mb mb-res">资源机</span>')
            if top["is_cell"]: extra.append('<span class="mb mb-cell">蜂窝</span>')
            if top["is_nano"]: extra.append('<span class="mb mb-nano">纳米屏</span>')
            if top["src"] != "latest": extra.append(f'<span class="mb mb-fb">{html.escape(top["src_date"])}</span>')
            short_time = top["time"][5:16] if len(top["time"]) >= 16 else top["time"]
            search_txt = f"{label} {cat_key} {cap} {reg} {top['cond']} {top['code']} {top['title']}".lower()

            speak_reg = "外版" if reg == "外版/未标" else reg
            parts = [f"{speak_model}，{cap}{speak_reg}"]
            if top["is_cell"]: parts.append("蜂窝版")
            if top["is_res"]: parts.append("资源机")
            if top["is_nano"]: parts.append("纳米屏")
            if top["cond"] and top["cond"] != "未标": parts.append(top["cond"])
            if top["bat"]: parts.append(top["bat"])
            parts.append(f"价格{top['price']}元")
            sdate = format_speak_date(top["time"])
            if sdate: parts.append(sdate)
            speak_text = "，".join(parts) + "。"
            speak_label = f"{label} · {cap} {speak_reg} · ¥{top['price']:,}"

            boxes.append(f'''
        <a class="mbox" data-search="{html.escape(search_txt)}" data-speak="{html.escape(speak_text)}" data-speak-label="{html.escape(speak_label)}" data-cat="{html.escape(cat_key)}" data-cap="{html.escape(cap)}" data-reg="{html.escape(reg)}" data-label="{html.escape(label)}" href="{html.escape(top['url'])}" target="_blank" rel="noopener noreferrer">
          <div class="mbox-head">
            <span class="mbox-cap">{html.escape(cap)}</span>
            <span class="mb {reg_cls}">{html.escape(reg)}</span>
          </div>
          <div class="mbox-price">¥{top['price']:,}</div>
          <div class="mbox-tags">
            <span class="mb mb-cond">{html.escape(top['cond'])}</span>
            {f'<span class="mb mb-bat">{html.escape(top["bat"])}</span>' if top['bat'] else ''}
            {''.join(extra)}
          </div>
          <div class="mbox-foot">
            <span>{html.escape(short_time)} · {html.escape(top['code'])}</span>
            <button type="button" class="mbox-cnt" onclick="openGroupModal(event, this)" title="查看全部 {len(lst)} 条报价（从新到旧）">{len(lst)}条 ▾</button>
          </div>
        </a>''')
        is_fb = any(x["src"] != "latest" for x in sub)
        lbl_disp = f"{label}（兜底）" if is_fb else label
        return f'''
    <div class="mgroup" data-series="{ser}" data-cat="{html.escape(cat_key)}">
      <div class="mgroup-title">
        <span>{html.escape(lbl_disp)}</span>
        <span class="mgroup-sub">{html.escape(sublabel)} · 共 {len(sub)} 条 · 点框直达原链接</span>
        <button type="button" class="grp-play" onclick="startFromGroup(this)" title="从这组开始语音播报">▶ 从这组听</button>
      </div>
      <div class="mgrid">{''.join(boxes)}</div>
    </div>'''

    matrix_html = "\n".join(render_group(k, l, s) for k, l, s in CAT_ORDER)
    data_json = json.dumps(all_items, ensure_ascii=False).replace("</", "<\\/")
    total_rows = len(all_items)
    total_groups = sum(1 for k, _, _ in CAT_ORDER if any(x["cat"] == k for x in all_items))
    fb_html = f"；缺失已自动兜底：{'、'.join(fallback_notes)}" if fallback_notes else ""
    cat_options = "".join(
        f'<option value="{html.escape(k)}">{html.escape(l)}</option>'
        for k, l, _ in CAT_ORDER if any(x["cat"] == k for x in all_items)
    )

    doc = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="color-scheme" content="light">
<title>全系列 iPad 最新报价速查看板 · {html.escape(latest_date)}</title>
<style>
  :root {{
    color-scheme: light;
    --bg: #f1f5f9; --surface: #ffffff; --text: #0f172a;
    --text-2: #334155; --muted: #64748b; --border-soft: #e2e8f0;
    --accent: #1d4ed8; --accent-dark: #1e40af; --price: #b91c1c;
  }}
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0; padding: 0; background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    line-height: 1.45;
  }}
  .wrap {{ max-width: 1160px; margin: 0 auto; padding: 16px 14px 56px; }}
  header {{ background: var(--surface); border: 1px solid var(--border-soft); border-radius: 14px; padding: 16px 18px; margin-bottom: 12px; }}
  .head-row {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; }}
  h1 {{ margin: 0 0 6px; font-size: 20px; font-weight: 800; color: var(--text); }}
  .sub {{ color: var(--muted); font-size: 13px; }}
  .notice {{ margin-top: 9px; background: #eff6ff; border: 1px solid #bfdbfe; color: #1e3a8a; border-radius: 10px; padding: 8px 12px; font-size: 12.5px; }}
  button.tts-launch {{
    appearance: none; -webkit-appearance: none;
    border: 0; background: #1d4ed8; color: #ffffff;
    border-radius: 10px; padding: 9px 14px; font-size: 13.5px; font-weight: 800;
    cursor: pointer; white-space: nowrap; box-shadow: 0 2px 6px rgba(29, 78, 216, 0.25);
  }}
  button.tts-launch:hover {{ background: #1e40af; }}
  button.tts-launch.playing {{ background: #b91c1c; }}
  .head-actions {{ display: flex; flex-wrap: wrap; gap: 7px; align-items: center; }}
  button.head-btn, a.head-btn {{
    appearance: none; -webkit-appearance: none; text-decoration: none;
    border: 1.5px solid #cbd5e1; background: #f8fafc; color: #0f172a;
    border-radius: 10px; padding: 8px 11px; font-size: 12.5px; font-weight: 700;
    cursor: pointer; white-space: nowrap; line-height: 1.2;
  }}
  button.head-btn:hover, a.head-btn:hover {{ border-color: #1d4ed8; color: #1d4ed8; background: #eff6ff; }}
  .fresh-badge {{
    display: inline-block; font-size: 11px; font-weight: 800; padding: 2px 7px;
    border-radius: 999px; margin-left: 6px; vertical-align: middle;
  }}
  .fresh-ok {{ background: #dcfce7; color: #166534; }}
  .fresh-old {{ background: #fef3c7; color: #92400e; }}
  .nav-bar {{
    position: sticky; top: 0; z-index: 20;
    background: rgba(241, 245, 249, 0.96); backdrop-filter: blur(8px);
    padding: 10px 0; display: flex; flex-wrap: wrap; gap: 7px; align-items: center;
    border-bottom: 1px solid var(--border-soft); margin-bottom: 12px;
  }}
  button.tab {{
    appearance: none; -webkit-appearance: none;
    border: 1.5px solid #cbd5e1; background: #ffffff; color: #0f172a;
    padding: 7px 12px; border-radius: 999px; font-size: 13px; font-weight: 600; cursor: pointer; line-height: 1.2;
  }}
  button.tab:hover {{ border-color: #1d4ed8; color: #1d4ed8; background: #eff6ff; }}
  button.tab.active {{ background: #1d4ed8; color: #ffffff; border-color: #1d4ed8; }}
  button.chip {{
    appearance: none; -webkit-appearance: none;
    border: 1px solid #cbd5e1; background: #f8fafc; color: #334155;
    padding: 5px 10px; border-radius: 8px; font-size: 12px; font-weight: 600; cursor: pointer;
  }}
  button.chip.active {{ background: #0f172a; color: #ffffff; border-color: #0f172a; }}
  input.search, select.sort {{
    appearance: none; -webkit-appearance: none;
    background: #ffffff; color: #0f172a; border: 1.5px solid #cbd5e1;
    border-radius: 8px; padding: 7px 11px; font-size: 13px; font-weight: 500;
  }}
  .top-search {{ margin-left: auto; min-width: 220px; }}
  input.search::placeholder {{ color: #94a3b8; }}
  .mgroup {{ background: var(--surface); border: 1px solid var(--border-soft); border-radius: 14px; padding: 13px 15px; margin-bottom: 11px; }}
  .mgroup-title {{ font-size: 15px; font-weight: 800; color: var(--text); margin-bottom: 9px; display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }}
  .mgroup-sub {{ font-size: 12px; font-weight: 500; color: var(--muted); }}
  button.grp-play {{
    appearance: none; -webkit-appearance: none;
    margin-left: auto; border: 1px solid #bfdbfe; background: #eff6ff; color: #1d4ed8;
    border-radius: 999px; padding: 3px 10px; font-size: 11.5px; font-weight: 700; cursor: pointer;
  }}
  button.grp-play:hover {{ background: #1d4ed8; color: #ffffff; border-color: #1d4ed8; }}
  .mgrid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(185px, 1fr)); gap: 9px; }}
  .mbox {{
    display: flex; flex-direction: column; gap: 5px; text-decoration: none;
    background: #f8fafc; border: 1.5px solid var(--border-soft);
    border-radius: 10px; padding: 10px 11px; color: var(--text);
    transition: border-color .15s, box-shadow .15s, background .15s;
  }}
  .mbox:hover {{ border-color: var(--accent); background: #eff6ff; }}
  .mbox.speaking {{
    border-color: #2563eb; background: #eff6ff;
    box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.25);
  }}
  .mbox-head {{ display: flex; justify-content: space-between; align-items: center; gap: 4px; }}
  .mbox-cap {{ font-size: 14px; font-weight: 800; color: var(--text); }}
  .mbox-price {{ font-size: 22px; font-weight: 900; color: var(--price); letter-spacing: -0.02em; line-height: 1.1; }}
  .mbox-tags {{ display: flex; flex-wrap: wrap; gap: 4px; }}
  .mbox-foot {{ display: flex; justify-content: space-between; align-items: center; font-size: 11px; color: var(--muted); margin-top: auto; padding-top: 2px; }}
  button.mbox-cnt {{
    appearance: none; -webkit-appearance: none;
    border: 1px solid #bfdbfe; background: #eff6ff; color: var(--accent);
    font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 999px;
    cursor: pointer; line-height: 1.2; white-space: nowrap;
  }}
  button.mbox-cnt:hover {{ background: var(--accent); color: #ffffff; border-color: var(--accent); }}
  .gm-backdrop {{
    position: fixed; inset: 0; z-index: 80;
    background: rgba(15, 23, 42, 0.52); backdrop-filter: blur(2px);
    display: none; align-items: center; justify-content: center; padding: 14px;
  }}
  .gm-backdrop.show {{ display: flex; }}
  .gm-dialog {{
    width: min(96vw, 620px); max-height: 86vh;
    background: #ffffff; color: #0f172a;
    border: 1.5px solid #cbd5e1; border-radius: 16px;
    box-shadow: 0 20px 50px rgba(15, 23, 42, 0.28);
    display: flex; flex-direction: column; overflow: hidden;
  }}
  .gm-head {{
    padding: 13px 16px; border-bottom: 1px solid #e2e8f0; background: #f8fafc;
    display: flex; justify-content: space-between; align-items: flex-start; gap: 10px;
  }}
  .gm-title {{ font-size: 15.5px; font-weight: 800; color: #0f172a; margin: 0; }}
  .gm-sub {{ font-size: 12px; color: #64748b; margin-top: 2px; }}
  button.gm-close {{
    appearance: none; -webkit-appearance: none;
    border: 1.5px solid #cbd5e1; background: #ffffff; color: #0f172a;
    border-radius: 8px; padding: 5px 10px; font-size: 13px; font-weight: 800; cursor: pointer;
  }}
  button.gm-close:hover {{ background: #e2e8f0; }}
  .gm-body {{
    padding: 12px 14px 16px; overflow-y: auto;
    display: flex; flex-direction: column; gap: 9px; background: #f1f5f9;
  }}
  .gm-card {{
    background: #ffffff; border: 1.5px solid #e2e8f0; border-radius: 12px;
    padding: 11px 13px; display: flex; flex-direction: column; gap: 6px;
  }}
  .gm-card.is-latest {{ border-color: #2563eb; background: #f8fbff; }}
  .gm-top {{ display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; }}
  .gm-price-wrap {{ display: flex; align-items: center; gap: 7px; }}
  .gm-price {{ font-size: 22px; font-weight: 900; color: var(--price); line-height: 1.1; }}
  .gm-rank {{ font-size: 10.5px; font-weight: 800; padding: 2px 6px; border-radius: 5px; background: #e2e8f0; color: #334155; }}
  .gm-card.is-latest .gm-rank {{ background: #dbeafe; color: #1d4ed8; }}
  .gm-time {{ font-size: 11.5px; color: #64748b; text-align: right; }}
  .gm-time strong {{ color: #334155; }}
  .gm-title-txt {{ font-size: 12.5px; color: #1e293b; line-height: 1.45; }}
  .gm-chart {{
    background: #ffffff; border: 1.5px solid #cbd5e1; border-radius: 12px;
    padding: 12px 13px 10px; margin-top: 4px;
  }}
  .gm-chart-head {{
    display: flex; justify-content: space-between; align-items: baseline;
    flex-wrap: wrap; gap: 6px; margin-bottom: 8px;
  }}
  .gm-chart-title {{ font-size: 13.5px; font-weight: 800; color: #0f172a; }}
  .gm-chart-stats {{ font-size: 11.5px; color: #475569; display: flex; flex-wrap: wrap; gap: 8px; }}
  .gm-chart-stats b {{ color: #0f172a; }}
  .gm-chart-stats .up {{ color: #b91c1c; font-weight: 800; }}
  .gm-chart-stats .dn {{ color: #15803d; font-weight: 800; }}
  .gm-chart svg {{ width: 100%; height: auto; display: block; }}
  .mb {{ font-size: 10.5px; font-weight: 700; padding: 2px 5px; border-radius: 5px; white-space: nowrap; }}
  .mb-cn {{ background: #dcfce7; color: #166534; }}
  .mb-noncn {{ background: #fef3c7; color: #92400e; }}
  .mb-kb {{ background: #e2e8f0; color: #1e293b; }}
  .mb-cond {{ background: #dbeafe; color: #1e40af; }}
  .mb-bat {{ background: #f1f5f9; color: #334155; border: 1px solid #cbd5e1; }}
  .mb-res {{ background: #fee2e2; color: #991b1b; }}
  .mb-cell {{ background: #e0f2fe; color: #0369a1; }}
  .mb-nano {{ background: #ede9fe; color: #5b21b6; }}
  .mb-fb {{ background: #ffedd5; color: #9a3412; }}
  details.detail-wrap {{ margin-top: 18px; background: var(--surface); border: 1.5px solid #cbd5e1; border-radius: 14px; overflow: hidden; }}
  details.detail-wrap > summary {{ list-style: none; cursor: pointer; padding: 14px 18px; font-size: 15px; font-weight: 800; color: var(--text); background: #f8fafc; display: flex; justify-content: space-between; align-items: center; }}
  details.detail-wrap > summary::-webkit-details-marker {{ display: none; }}
  .sum-hint {{ font-size: 12.5px; font-weight: 600; color: var(--accent); }}
  .detail-body {{ padding: 14px 16px 18px; border-top: 1px solid var(--border-soft); }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }}
  .count-pill {{ font-size: 12px; font-weight: 700; color: #1e40af; background: #dbeafe; padding: 4px 10px; border-radius: 999px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 10px; margin-top: 10px; }}
  .card {{ background: #f8fafc; border: 1px solid var(--border-soft); border-radius: 11px; padding: 12px; display: flex; flex-direction: column; gap: 7px; }}
  .card-top {{ display: flex; justify-content: space-between; align-items: baseline; }}
  .price {{ font-size: 21px; font-weight: 900; color: var(--price); }}
  .meta {{ display: flex; flex-direction: column; align-items: flex-end; font-size: 11.5px; color: var(--muted); }}
  .code {{ font-weight: 700; color: var(--text-2); }}
  .badges {{ display: flex; flex-wrap: wrap; gap: 4px; }}
  .badge {{ font-size: 10.5px; font-weight: 700; padding: 2px 6px; border-radius: 5px; }}
  .b-cat {{ background: #dbeafe; color: #1e40af; }}
  .b-size {{ background: #e2e8f0; color: #334155; }}
  .b-cn {{ background: #dcfce7; color: #166534; }}
  .b-noncn {{ background: #fef3c7; color: #92400e; }}
  .b-res {{ background: #fee2e2; color: #991b1b; }}
  .b-cell {{ background: #e0f2fe; color: #0369a1; }}
  .b-warn {{ background: #ffedd5; color: #9a3412; }}
  .title {{ font-size: 12.5px; color: #1e293b; flex: 1; }}
  .card-actions {{ display: flex; gap: 7px; }}
  .btn {{ flex: 1; text-align: center; text-decoration: none; background: var(--accent); color: #fff; padding: 8px 10px; border-radius: 7px; font-size: 12.5px; font-weight: 700; }}
  button.btn-copy {{ appearance: none; -webkit-appearance: none; background: #ffffff; color: #0f172a; border: 1px solid #cbd5e1; padding: 8px 11px; border-radius: 7px; font-size: 12px; font-weight: 600; cursor: pointer; }}
  .tts-bar {{
    position: fixed; left: 50%; bottom: 14px; transform: translateX(-50%);
    width: min(96vw, 760px); z-index: 50;
    background: #ffffff; color: #0f172a;
    border: 1.5px solid #cbd5e1; border-radius: 14px;
    box-shadow: 0 10px 30px rgba(15, 23, 42, 0.16);
    padding: 10px 12px; display: none; flex-direction: column; gap: 7px;
  }}
  .tts-bar.show {{ display: flex; }}
  .tts-top {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }}
  .tts-status {{ font-size: 12.5px; font-weight: 700; color: #0f172a; flex: 1; min-width: 180px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .tts-controls {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
  button.tts-btn {{
    appearance: none; -webkit-appearance: none;
    border: 1.5px solid #cbd5e1; background: #f8fafc; color: #0f172a;
    border-radius: 8px; padding: 5px 10px; font-size: 12.5px; font-weight: 700; cursor: pointer;
  }}
  button.tts-btn.primary {{ background: #1d4ed8; border-color: #1d4ed8; color: #ffffff; }}
  select.tts-sel {{
    appearance: none; -webkit-appearance: none;
    background: #f8fafc; color: #0f172a; border: 1.5px solid #cbd5e1;
    border-radius: 8px; padding: 5px 8px; font-size: 12px; font-weight: 600; max-width: 190px;
  }}
  .tts-opts {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 11.5px; color: #475569; }}
  .tts-opts label {{ display: inline-flex; align-items: center; gap: 4px; cursor: pointer; }}
  body.tts-open {{ padding-bottom: 125px; }}
  @media (max-width: 640px) {{
    .mgrid {{ grid-template-columns: repeat(2, 1fr); }}
    .top-search {{ width: 100%; margin-left: 0; }}
    .tts-bar {{ bottom: 8px; }}
    select.tts-sel {{ max-width: 140px; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="head-row">
      <div>
        <h1>全系列 iPad 最新报价速查看板 · {html.escape(latest_date)}<span class="fresh-badge fresh-ok" id="freshBadge" data-date="{html.escape(latest_date)}">检查中…</span></h1>
        <div class="sub">最新抓取：{html.escape(latest_scrape)} ｜ 共 {total_groups} 个分类 / {total_rows} 条{html.escape(fb_html)}</div>
      </div>
      <div class="head-actions">
        <button type="button" class="tts-launch" id="ttsLaunchBtn" onclick="toggleTtsFromTop()">🔊 语音播报速查表</button>
        <button type="button" class="head-btn" onclick="forceRefresh()" title="跳过手机缓存刷新最新网页">🔄 强制刷新</button>
      </div>
    </div>
    <div class="notice">
      <strong>使用说明：</strong>顶部速查表按 <strong>机型 × 尺寸 × 容量 × 国行/外版</strong> 展示最新一条报价，点任意方框直达原商品。点右上角 <strong>语音播报速查表</strong> 可从 25 款往下依次听报价（含成色、电池、价格与日期，跳过货号），也可点每组右侧 <strong>▶ 从这组听</strong>。
    </div>
  </header>
  <div class="nav-bar">
    <button type="button" class="tab active" data-ser="all" onclick="setSeries('all', this)">全部系列</button>
    <button type="button" class="tab" data-ser="pro_new" onclick="setSeries('pro_new', this)">Pro 25/24款</button>
    <button type="button" class="tab" data-ser="pro_old" onclick="setSeries('pro_old', this)">Pro 22/21/20款</button>
    <button type="button" class="tab" data-ser="air" onclick="setSeries('air', this)">Air 系列</button>
    <button type="button" class="tab" data-ser="mini" onclick="setSeries('mini', this)">Mini 系列</button>
    <button type="button" class="tab" data-ser="num" onclick="setSeries('num', this)">数字系列</button>
    <button type="button" class="tab" data-ser="acc" onclick="setSeries('acc', this)">键盘/配件</button>
    <input class="search top-search" type="text" id="matrixSearch" placeholder="速查搜索：如 25款 512 / Air7 / 货号..." oninput="filterMatrix()">
  </div>
  <div id="matrixWrap">{matrix_html}</div>
  <details class="detail-wrap" id="detailSection" ontoggle="if(this.open) renderList()">
    <summary><span>全部商品明细列表（共 {total_rows} 条 · 点击展开/折叠）</span><span class="sum-hint">展开筛选与排序 ▾</span></summary>
    <div class="detail-body">
      <div class="controls">
        <select class="sort" id="catFilter" onchange="renderList()"><option value="all">全部分类</option>{cat_options}</select>
        <select class="sort" id="sortSel" onchange="renderList()">
          <option value="time_desc">按发布时间（最新优先）</option>
          <option value="price_asc">按价格（从低到高）</option>
          <option value="price_desc">按价格（从高到低）</option>
        </select>
        <input class="search" style="flex:1;min-width:180px;" type="text" id="listSearch" placeholder="搜货号 / 容量 / 颜色 / 成色..." oninput="renderList()">
        <span class="count-pill" id="listCount">0 条</span>
      </div>
      <div class="controls">
        <button type="button" class="chip active" data-ltag="all" onclick="setLTag('all', this)">全部</button>
        <button type="button" class="chip" data-ltag="cn" onclick="setLTag('cn', this)">国行</button>
        <button type="button" class="chip" data-ltag="noncn" onclick="setLTag('noncn', this)">外版/未标国行</button>
        <button type="button" class="chip" data-ltag="cell" onclick="setLTag('cell', this)">蜂窝版</button>
        <button type="button" class="chip" data-ltag="res" onclick="setLTag('res', this)">资源机</button>
        <button type="button" class="chip" data-ltag="99新" onclick="setLTag('99新', this)">99新</button>
        <button type="button" class="chip" data-ltag="98新" onclick="setLTag('98新', this)">98新</button>
        <button type="button" class="chip" data-ltag="95新" onclick="setLTag('95新', this)">95新</button>
      </div>
      <div class="grid" id="listGrid"></div>
    </div>
  </details>
</div>
<div class="gm-backdrop" id="groupModal" onclick="if(event.target===this) closeGroupModal()">
  <div class="gm-dialog" role="dialog" aria-modal="true" aria-labelledby="gmTitle">
    <div class="gm-head">
      <div>
        <h2 class="gm-title" id="gmTitle">同规格全部报价</h2>
        <div class="gm-sub" id="gmSub"></div>
      </div>
      <button type="button" class="gm-close" onclick="closeGroupModal()">✕ 关闭</button>
    </div>
    <div class="gm-body" id="gmBody"></div>
  </div>
</div>
<div class="tts-bar" id="ttsBar" aria-live="polite">
  <div class="tts-top">
    <div class="tts-status" id="ttsStatus">准备播报（从 25 款往下，每格 1 条）</div>
    <div class="tts-controls">
      <button type="button" class="tts-btn" onclick="ttsStep(-1)" title="上一条">⏮</button>
      <button type="button" class="tts-btn primary" id="ttsPlayBtn" onclick="ttsTogglePlay()">▶ 播放</button>
      <button type="button" class="tts-btn" onclick="ttsStep(1)" title="下一条">⏭</button>
      <button type="button" class="tts-btn" onclick="ttsClose()" title="停止并关闭">✕</button>
    </div>
  </div>
  <div class="tts-opts">
    <label>倍速
      <select class="tts-sel" id="ttsRate" onchange="onRateChange()">
        <option value="0.8">0.8x</option>
        <option value="1">1.0x</option>
        <option value="1.2" selected>1.2x</option>
        <option value="1.5">1.5x</option>
        <option value="1.8">1.8x</option>
        <option value="2">2.0x</option>
      </select>
    </label>
    <label>语调
      <select class="tts-sel" id="ttsPitch" onchange="onPitchChange()">
        <option value="0.85">0.85 低沉</option>
        <option value="0.95">0.95 沉稳</option>
        <option value="1">1.00 标准</option>
        <option value="1.08" selected>1.08 明亮</option>
        <option value="1.18">1.18 轻快</option>
        <option value="1.3">1.30 偏高</option>
      </select>
    </label>
    <label>声音
      <select class="tts-sel" id="ttsVoice" onchange="onVoiceChange()"></select>
    </label>
    <label><input type="checkbox" id="ttsFollow" checked> 跟随高亮</label>
    <span style="color:#64748b;">提示：Edge 浏览器自带「云希/云健」自然男声</span>
  </div>
</div>
<script>
const ITEMS = {data_json};
let curSeries = 'all', curLTag = 'all';
function forceRefresh() {{
  const base = window.location.href.split('?')[0].split('#')[0];
  window.location.replace(base + '?t=' + Date.now());
}}
(function updateFreshBadge() {{
  const el = document.getElementById('freshBadge');
  if (!el) return;
  const ds = (el.dataset.date || '').trim();
  const m = ds.match(/^(\\d{{4}})-(\\d{{2}})-(\\d{{2}})$/);
  if (!m) {{ el.style.display = 'none'; return; }}
  try {{
    const nowCn = new Intl.DateTimeFormat('en-CA', {{ timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' }}).format(new Date());
    const d1 = new Date(ds + 'T00:00:00Z');
    const d2 = new Date(nowCn + 'T00:00:00Z');
    const diffDays = Math.round((d2 - d1) / 86400000);
    if (diffDays <= 0) {{
      el.textContent = '今日已更新';
      el.className = 'fresh-badge fresh-ok';
    }} else if (diffDays === 1) {{
      el.textContent = '昨日数据 · 点右云端重抓';
      el.className = 'fresh-badge fresh-old';
    }} else {{
      el.textContent = `${{diffDays}}天未更新 · 建议点云端重抓`;
      el.className = 'fresh-badge fresh-old';
    }}
  }} catch (e) {{ el.style.display = 'none'; }}
}})();
function esc(s) {{ return String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }}
function setSeries(ser, btn) {{
  curSeries = ser;
  document.querySelectorAll('[data-ser]').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  filterMatrix();
}}
function filterMatrix() {{
  const q = document.getElementById('matrixSearch').value.trim().toLowerCase();
  document.querySelectorAll('.mgroup').forEach(g => {{
    if (curSeries !== 'all' && g.dataset.series !== curSeries) {{ g.style.display = 'none'; return; }}
    let any = false;
    g.querySelectorAll('.mbox').forEach(box => {{
      const ok = !q || box.dataset.search.includes(q);
      box.style.display = ok ? 'flex' : 'none';
      if (ok) any = true;
    }});
    g.style.display = any ? 'block' : 'none';
  }});
}}
function setLTag(t, btn) {{
  curLTag = t;
  document.querySelectorAll('[data-ltag]').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderList();
}}
function copyText(str, btn) {{
  const done = () => {{ const o = btn.textContent; btn.textContent = '已复制'; setTimeout(() => btn.textContent = o, 1200); }};
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(str).then(done);
  else {{ const ta = document.createElement('textarea'); ta.value = str; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); document.body.removeChild(ta); done(); }}
}}
function renderList() {{
  const cat = document.getElementById('catFilter').value;
  const sort = document.getElementById('sortSel').value;
  const q = document.getElementById('listSearch').value.trim().toLowerCase();
  let list = ITEMS.filter(x => {{
    if (cat !== 'all' && x.cat !== cat) return false;
    if (curLTag === 'cn' && x.reg !== '国行') return false;
    if (curLTag === 'noncn' && x.reg === '国行') return false;
    if (curLTag === 'cell' && !x.is_cell) return false;
    if (curLTag === 'res' && !x.is_res) return false;
    if ((curLTag === '99新' || curLTag === '98新' || curLTag === '95新') && x.cond !== curLTag) return false;
    if (q && !(x.cat+' '+x.cap+' '+x.reg+' '+x.cond+' '+x.code+' '+x.title).toLowerCase().includes(q)) return false;
    return true;
  }});
  if (sort === 'price_asc') list.sort((a,b) => a.price - b.price);
  else if (sort === 'price_desc') list.sort((a,b) => b.price - a.price);
  else list.sort((a,b) => b.time.localeCompare(a.time));
  document.getElementById('listCount').textContent = `显示 ${{list.length}} / ${{ITEMS.length}} 条`;
  document.getElementById('listGrid').innerHTML = list.map(x => {{
    const b = [`<span class="badge b-cat">${{esc(x.cat)}}</span>`, `<span class="badge b-size">${{esc(x.cap)}} · ${{esc(x.cond)}}</span>`, `<span class="badge ${{x.reg==='国行'?'b-cn':'b-noncn'}}">${{esc(x.reg)}}</span>`];
    if (x.is_cell) b.push('<span class="badge b-cell">蜂窝</span>');
    if (x.is_res) b.push('<span class="badge b-res">资源机</span>');
    if (x.is_mistag) b.push('<span class="badge b-warn">原误标25款</span>');
    if (x.src !== 'latest') b.push(`<span class="badge b-warn">${{esc(x.src_date)}}</span>`);
    const cstr = `${{x.cat}} ${{x.cap}} ¥${{x.price}} ${{x.code}}`.replace(/'/g, '');
    return `<div class="card"><div class="card-top"><div class="price">¥${{x.price.toLocaleString()}}</div><div class="meta"><span class="code">${{esc(x.code)}}</span><span>${{esc(x.time)}}</span></div></div><div class="badges">${{b.join('')}}</div><div class="title">${{esc(x.title)}}</div><div class="card-actions"><a class="btn" href="${{esc(x.url)}}" target="_blank" rel="noopener noreferrer">一键打开原商品 ↗</a><button type="button" class="btn-copy" onclick="copyText('${{cstr}}', this)">复制</button></div></div>`;
  }}).join('');
}}

/* ===== 语音播报（优先自然中文男声，按速查表顺序） ===== */
const TTS_RATE_KEY = 'ipad_tts_rate_v1';
const TTS_PITCH_KEY = 'ipad_tts_pitch_v1';
const TTS_VOICE_KEY = 'ipad_tts_voice_v2';
let ttsQueue = [];
let ttsIdx = 0;
let ttsPlaying = false;
let ttsPaused = false;
let ttsTimer = null;
let ttsVoices = [];

function scoreMaleZhVoice(v) {{
  const name = (v.name || '').toLowerCase();
  const lang = (v.lang || '').toLowerCase();
  const isZh = lang.startsWith('zh') || lang.startsWith('cmn') || name.includes('chinese') || name.includes('中文') || name.includes('普通话');
  if (!isZh) return -1;
  let score = lang.includes('zh-cn') || lang.includes('zh-hans') ? 40 : 20;
  if (name.includes('natural') || name.includes('online')) score += 25;
  const noveltyHints = ['reed','eddy','rocko','grandpa','grandma','flo','sandy','shelley','bubbles','boing','whisper','zarvox','bells','cellos','jester','superstar','wobble'];
  if (noveltyHints.some(k => name.includes(k))) score -= 80;
  const maleHints = ['yunxi','yunjian','yunyang','yunze','yunhao','yunfeng','yunxuan','kangkang','云希','云健','云扬','云泽','云皓','云枫','男','male'];
  const femaleHints = ['xiaoxiao','xiaoyi','xiaochen','xiaohan','xiaomo','xiaorui','xiaoxuan','xiaoyan','xiaoyou','tingting','yaoyao','huihui','meijia','sinji','晓晓','晓伊','晓辰','婷婷','瑶瑶','慧慧','女','female'];
  if (maleHints.some(k => name.includes(k))) score += 50;
  if (name.includes('yunxi') || name.includes('云希')) score += 20;
  if (name.includes('yunjian') || name.includes('云健')) score += 18;
  if (name.includes('yunyang') || name.includes('云扬')) score += 15;
  if (femaleHints.some(k => name.includes(k))) score -= 25;
  return score;
}}

function loadTtsVoices() {{
  if (!('speechSynthesis' in window)) return;
  const list = window.speechSynthesis.getVoices() || [];
  const zh = list.filter(v => scoreMaleZhVoice(v) >= 0).sort((a,b) => scoreMaleZhVoice(b) - scoreMaleZhVoice(a));
  ttsVoices = zh.length ? zh : list;
  const sel = document.getElementById('ttsVoice');
  if (!sel) return;
  let saved = '';
  try {{ saved = localStorage.getItem(TTS_VOICE_KEY) || ''; }} catch (e) {{}}
  sel.innerHTML = '';
  if (!ttsVoices.length) {{
    sel.innerHTML = '<option value="">系统默认声音</option>';
    return;
  }}
  ttsVoices.forEach((v, i) => {{
    const opt = document.createElement('option');
    opt.value = v.name;
    const tag = (v.name.toLowerCase().includes('natural') || v.name.toLowerCase().includes('online')) ? ' [自然]' : '';
    opt.textContent = v.name.replace(/Microsoft |Google |Online \\(Natural\\) - /gi, '').slice(0, 22) + tag;
    if (saved ? v.name === saved : i === 0) opt.selected = true;
    sel.appendChild(opt);
  }});
}}

if ('speechSynthesis' in window) {{
  loadTtsVoices();
  window.speechSynthesis.onvoiceschanged = loadTtsVoices;
  try {{
    const savedRate = localStorage.getItem(TTS_RATE_KEY);
    if (savedRate) document.getElementById('ttsRate').value = savedRate;
    const savedPitch = localStorage.getItem(TTS_PITCH_KEY);
    if (savedPitch) document.getElementById('ttsPitch').value = savedPitch;
  }} catch (e) {{}}
}}

function collectVisibleBoxes() {{
  const arr = [];
  document.querySelectorAll('.mgroup').forEach(g => {{
    if (g.style.display === 'none') return;
    g.querySelectorAll('.mbox').forEach(box => {{
      if (box.style.display !== 'none') arr.push(box);
    }});
  }});
  return arr;
}}

function clearSpeakingHighlight() {{
  document.querySelectorAll('.mbox.speaking').forEach(el => el.classList.remove('speaking'));
}}

function updateTtsUi(labelText) {{
  const bar = document.getElementById('ttsBar');
  const playBtn = document.getElementById('ttsPlayBtn');
  const launch = document.getElementById('ttsLaunchBtn');
  const status = document.getElementById('ttsStatus');
  if (ttsPlaying && !ttsPaused) {{
    playBtn.textContent = '⏸ 暂停';
    launch.textContent = '⏸ 播报中';
    launch.classList.add('playing');
  }} else if (ttsPaused) {{
    playBtn.textContent = '▶ 继续';
    launch.textContent = '▶ 继续播报';
    launch.classList.remove('playing');
  }} else {{
    playBtn.textContent = '▶ 播放';
    launch.textContent = '🔊 语音播报速查表';
    launch.classList.remove('playing');
  }}
  if (labelText) status.textContent = labelText;
  bar.classList.add('show');
  document.body.classList.add('tts-open');
}}

function speakCurrent() {{
  if (!('speechSynthesis' in window)) {{
    updateTtsUi('当前浏览器不支持语音播报，请用 Chrome 或 Edge 打开');
    return;
  }}
  clearTimeout(ttsTimer);
  if (ttsIdx >= ttsQueue.length) {{
    window.speechSynthesis.cancel();
    clearSpeakingHighlight();
    ttsPlaying = false; ttsPaused = false; ttsIdx = 0;
    updateTtsUi(`已全部播报完成（共 ${{ttsQueue.length}} 条）`);
    return;
  }}
  const box = ttsQueue[ttsIdx];
  clearSpeakingHighlight();
  box.classList.add('speaking');
  if (document.getElementById('ttsFollow').checked) {{
    box.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
  }}
  const text = box.dataset.speak || '';
  const lbl = box.dataset.speakLabel || '';
  updateTtsUi(`${{ttsIdx + 1}} / ${{ttsQueue.length}} · ${{lbl}}`);

  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = 'zh-CN';
  const rate = parseFloat(document.getElementById('ttsRate').value) || 1.2;
  u.rate = rate;
  const pitch = parseFloat(document.getElementById('ttsPitch').value) || 1.08;
  u.pitch = pitch;
  const vName = document.getElementById('ttsVoice').value;
  if (vName && ttsVoices.length) {{
    const found = ttsVoices.find(v => v.name === vName);
    if (found) u.voice = found;
  }}
  const myIdx = ttsIdx;
  u.onend = () => {{
    if (!ttsPlaying || ttsPaused || myIdx !== ttsIdx) return;
    ttsIdx += 1;
    ttsTimer = setTimeout(speakCurrent, 180);
  }};
  u.onerror = (ev) => {{
    if (ev && (ev.error === 'interrupted' || ev.error === 'canceled')) return;
    if (!ttsPlaying || ttsPaused) return;
    ttsIdx += 1;
    ttsTimer = setTimeout(speakCurrent, 180);
  }};
  window.speechSynthesis.speak(u);
}}

function startQueue(startBox) {{
  ttsQueue = collectVisibleBoxes();
  if (!ttsQueue.length) {{
    updateTtsUi('当前筛选下没有可播报的条目');
    return;
  }}
  ttsIdx = startBox ? Math.max(0, ttsQueue.indexOf(startBox)) : 0;
  ttsPlaying = true;
  ttsPaused = false;
  speakCurrent();
}}

function toggleTtsFromTop() {{
  if (ttsPlaying && !ttsPaused) {{
    ttsTogglePlay();
  }} else if (ttsPaused && ttsQueue.length) {{
    ttsTogglePlay();
  }} else {{
    startQueue(null);
  }}
}}

function startFromGroup(btn) {{
  const grp = btn.closest('.mgroup');
  if (!grp) return;
  const firstBox = Array.from(grp.querySelectorAll('.mbox')).find(b => b.style.display !== 'none');
  if (!firstBox) return;
  startQueue(firstBox);
}}

function ttsTogglePlay() {{
  if (!('speechSynthesis' in window)) return;
  if (!ttsPlaying && !ttsPaused) {{
    startQueue(null);
    return;
  }}
  if (ttsPlaying && !ttsPaused) {{
    ttsPaused = true;
    clearTimeout(ttsTimer);
    window.speechSynthesis.cancel();
    updateTtsUi(`已暂停 · ${{ttsIdx + 1}} / ${{ttsQueue.length}}`);
  }} else {{
    ttsPaused = false;
    ttsPlaying = true;
    speakCurrent();
  }}
}}

function ttsStep(delta) {{
  if (!ttsQueue.length) ttsQueue = collectVisibleBoxes();
  if (!ttsQueue.length) return;
  ttsIdx = Math.max(0, Math.min(ttsQueue.length - 1, ttsIdx + delta));
  ttsPlaying = true;
  ttsPaused = false;
  speakCurrent();
}}

function ttsClose() {{
  clearTimeout(ttsTimer);
  if ('speechSynthesis' in window) window.speechSynthesis.cancel();
  ttsPlaying = false; ttsPaused = false;
  clearSpeakingHighlight();
  document.getElementById('ttsBar').classList.remove('show');
  document.body.classList.remove('tts-open');
  const launch = document.getElementById('ttsLaunchBtn');
  launch.textContent = '🔊 语音播报速查表';
  launch.classList.remove('playing');
}}

function onPitchChange() {{
  const p = document.getElementById('ttsPitch').value;
  try {{ localStorage.setItem(TTS_PITCH_KEY, p); }} catch (e) {{}}
  if (ttsPlaying && !ttsPaused) speakCurrent();
}}

function onRateChange() {{
  const r = document.getElementById('ttsRate').value;
  try {{ localStorage.setItem(TTS_RATE_KEY, r); }} catch (e) {{}}
  if (ttsPlaying && !ttsPaused) speakCurrent();
}}

function openGroupModal(ev, btn) {{
  if (ev) {{ ev.preventDefault(); ev.stopPropagation(); }}
  const box = btn.closest('.mbox');
  if (!box) return;
  const cat = box.dataset.cat;
  const cap = box.dataset.cap;
  const reg = box.dataset.reg;
  const label = box.dataset.label || cat;
  const list = ITEMS
    .filter(x => x.cat === cat && x.cap === cap && x.reg === reg)
    .sort((a, b) => (b.time || '').localeCompare(a.time || ''));
  document.getElementById('gmTitle').textContent = `${{label}} · ${{cap}} ${{reg}}`;
  document.getElementById('gmSub').textContent = `共 ${{list.length}} 条数据 · 按发布时间从新到旧排列`;
  document.getElementById('gmBody').innerHTML = list.map((x, idx) => {{
    const tags = [`<span class="mb mb-cond">${{esc(x.cond)}}</span>`];
    if (x.bat) tags.push(`<span class="mb mb-bat">${{esc(x.bat)}}</span>`);
    tags.push(`<span class="mb ${{x.reg==='国行'?'mb-cn':(x.reg==='黑色'||x.reg==='白色'||x.reg==='配件'?'mb-kb':'mb-noncn')}}">${{esc(x.reg)}}</span>`);
    if (x.is_cell) tags.push('<span class="mb mb-cell">蜂窝</span>');
    if (x.is_res) tags.push('<span class="mb mb-res">资源机</span>');
    if (x.is_nano) tags.push('<span class="mb mb-nano">纳米屏</span>');
    if (x.is_mistag) tags.push('<span class="mb mb-fb">原误标25款</span>');
    if (x.src !== 'latest') tags.push(`<span class="mb mb-fb">${{esc(x.src_date)}}</span>`);
    const cstr = `${{label}} ${{x.cap}} ${{x.reg}} ¥${{x.price}} ${{x.code}}`.replace(/'/g, '');
    return `<div class="gm-card ${{idx === 0 ? 'is-latest' : ''}}">
      <div class="gm-top">
        <div class="gm-price-wrap">
          <span class="gm-price">¥${{x.price.toLocaleString()}}</span>
          <span class="gm-rank">${{idx === 0 ? '最新' : '#' + (idx + 1)}}</span>
        </div>
        <div class="gm-time"><strong>${{esc(x.code)}}</strong> · ${{esc(x.time)}}</div>
      </div>
      <div class="mbox-tags">${{tags.join('')}}</div>
      <div class="gm-title-txt">${{esc(x.title)}}</div>
      <div class="card-actions">
        <a class="btn" href="${{esc(x.url)}}" target="_blank" rel="noopener noreferrer">一键打开原商品 ↗</a>
        <button type="button" class="btn-copy" onclick="copyText('${{cstr}}', this)">复制</button>
      </div>
    </div>`;
  }}).join('') + (list.length > 2 ? buildPriceChartSvg(list) : '');
  document.getElementById('groupModal').classList.add('show');
  document.body.style.overflow = 'hidden';
}}

function buildPriceChartSvg(newestFirstList) {{
  const chrono = [...newestFirstList].reverse();
  const n = chrono.length;
  const prices = chrono.map(x => Number(x.price) || 0);
  const minP = Math.min(...prices);
  const maxP = Math.max(...prices);
  const avgP = Math.round(prices.reduce((a, b) => a + b, 0) / n);
  const diff = prices[n - 1] - prices[0];
  const diffTxt = diff === 0 ? '持平' : (diff > 0 ? `+¥${{diff.toLocaleString()}}` : `-¥${{Math.abs(diff).toLocaleString()}}`);
  const diffCls = diff > 0 ? 'up' : (diff < 0 ? 'dn' : '');

  const W = 540, H = 205;
  const padL = 56, padR = 22, padT = 24, padB = 34;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;
  const span = maxP - minP;
  const yMin = span === 0 ? Math.max(0, minP - 100) : Math.max(0, minP - Math.round(span * 0.12));
  const yMax = span === 0 ? maxP + 100 : maxP + Math.round(span * 0.14);
  const ySpan = Math.max(1, yMax - yMin);

  const px = i => n === 1 ? padL + innerW / 2 : padL + (i / (n - 1)) * innerW;
  const py = p => padT + innerH - ((p - yMin) / ySpan) * innerH;

  const pts = chrono.map((x, i) => ({{ x: px(i), y: py(prices[i]), p: prices[i], d: (x.time || '').slice(5, 10) || `#${{i+1}}`, code: x.code || '', cond: x.cond || '' }}));
  const linePath = pts.map((pt, i) => `${{i === 0 ? 'M' : 'L'}}${{pt.x.toFixed(1)}},${{pt.y.toFixed(1)}}`).join(' ');
  const areaPath = `${{linePath}} L${{pts[n-1].x.toFixed(1)}},${{(padT + innerH).toFixed(1)}} L${{pts[0].x.toFixed(1)}},${{(padT + innerH).toFixed(1)}} Z`;

  const midY = (yMin + yMax) / 2;
  const grids = [yMax, midY, yMin].map(v => {{
    const yy = py(v).toFixed(1);
    return `<line x1="${{padL}}" y1="${{yy}}" x2="${{W - padR}}" y2="${{yy}}" stroke="#e2e8f0" stroke-dasharray="4 3" />
      <text x="${{padL - 7}}" y="${{(py(v) + 4).toFixed(1)}}" text-anchor="end" font-size="11" fill="#64748b">¥${{Math.round(v).toLocaleString()}}</text>`;
  }}).join('');

  const minIdx = prices.indexOf(minP);
  const maxIdx = prices.indexOf(maxP);
  const showPriceIdx = new Set([0, n - 1, minIdx, maxIdx]);
  if (n <= 10) for (let i = 0; i < n; i++) showPriceIdx.add(i);

  const showDateIdx = new Set([0, n - 1]);
  if (n <= 8) for (let i = 0; i < n; i++) showDateIdx.add(i);
  else showDateIdx.add(Math.floor((n - 1) / 2));

  const dots = pts.map((pt, i) => {{
    const isLast = i === n - 1;
    const r = isLast ? 5 : 3.6;
    const fill = isLast ? '#b91c1c' : '#1d4ed8';
    const labelSvg = showPriceIdx.has(i)
      ? `<text x="${{pt.x.toFixed(1)}}" y="${{(pt.y - 9).toFixed(1)}}" text-anchor="${{i === 0 ? 'start' : (isLast ? 'end' : 'middle')}}" font-size="10.5" font-weight="700" fill="${{isLast ? '#b91c1c' : '#1e3a8a'}}">¥${{pt.p.toLocaleString()}}</text>`
      : '';
    const dateSvg = showDateIdx.has(i)
      ? `<text x="${{pt.x.toFixed(1)}}" y="${{(padT + innerH + 17).toFixed(1)}}" text-anchor="${{i === 0 ? 'start' : (isLast ? 'end' : 'middle')}}" font-size="10.5" fill="#64748b">${{esc(pt.d)}}</text>`
      : '';
    return `<g><circle cx="${{pt.x.toFixed(1)}}" cy="${{pt.y.toFixed(1)}}" r="${{r}}" fill="${{fill}}" stroke="#ffffff" stroke-width="1.5"><title>${{esc(pt.d)}} · ¥${{pt.p.toLocaleString()}} · ${{esc(pt.code)}} · ${{esc(pt.cond)}}</title></circle>${{labelSvg}}${{dateSvg}}</g>`;
  }}).join('');

  return `<div class="gm-chart">
    <div class="gm-chart-head">
      <div class="gm-chart-title">价格趋势折线图（从旧到新 · 共 ${{n}} 条）</div>
      <div class="gm-chart-stats">
        <span>最低 <b>¥${{minP.toLocaleString()}}</b></span>
        <span>最高 <b>¥${{maxP.toLocaleString()}}</b></span>
        <span>均价 <b>¥${{avgP.toLocaleString()}}</b></span>
        <span>较最早 <span class="${{diffCls}}">${{diffTxt}}</span></span>
      </div>
    </div>
    <svg viewBox="0 0 ${{W}} ${{H}}" role="img" aria-label="价格趋势折线图">
      ${{grids}}
      <path d="${{areaPath}}" fill="rgba(37, 99, 235, 0.10)" />
      <path d="${{linePath}}" fill="none" stroke="#1d4ed8" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" />
      ${{dots}}
    </svg>
  </div>`;
}}

function closeGroupModal() {{
  document.getElementById('groupModal').classList.remove('show');
  document.body.style.overflow = '';
}}

document.addEventListener('keydown', (e) => {{
  if (e.key === 'Escape') closeGroupModal();
}});

function onVoiceChange() {{
  const v = document.getElementById('ttsVoice').value;
  try {{ localStorage.setItem(TTS_VOICE_KEY, v); }} catch (e) {{}}
  if (ttsPlaying && !ttsPaused) speakCurrent();
}}
</script>
</body>
</html>'''

    os.makedirs(SITE_DIR, exist_ok=True)
    out_site = os.path.join(SITE_DIR, "index.html")
    with open(out_site, "w", encoding="utf-8") as f:
        f.write(doc)
    if IS_SITE_REPO:
        print(f"OK: {total_groups} groups, {total_rows} rows -> {out_site}")
    else:
        out_local = os.path.join(OUT_DIR, "ipad_latest_dashboard.html")
        with open(out_local, "w", encoding="utf-8") as f:
            f.write(doc)
        print(f"OK: {total_groups} groups, {total_rows} rows -> {out_local} & {out_site}")


if __name__ == "__main__":
    main()
