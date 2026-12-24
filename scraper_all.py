#!/usr/bin/env python3
"""
闲鱼 / 二手回流商（wecatalog.cn）全分类价格锚点爬虫
- 自动抓取左上角「分类」全部机型
- iPad Pro 2025（含 25pro / 2025）：仅保留近 30 天
- 其他机型：保留近 90 天
- 仅提取标题中钱币 emoji（💰等）后的人民币价格，忽略网页独立价格字段
"""

import argparse
import csv
import json
import re
import statistics
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

MONEY_EMOJI_PATTERN = r"[💰💵💴💶💷🪙💲🤑🧧]"

PRICE_IN_TITLE_REGEX = re.compile(
    rf"({MONEY_EMOJI_PATTERN})\s*[¥￥$元]?\s*"
    r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
    r"(?:\s*[-~～到]\s*[¥￥$元]?\s*(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?))?"
    r"\s*([kKwW万]?)\s*(?:元|块|RMB|rmb)?\s*$"
)

PRICE_IN_TITLE_FALLBACK_REGEX = re.compile(
    rf"({MONEY_EMOJI_PATTERN})\s*[¥￥$元]?\s*"
    r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
    r"(?:\s*[-~～到]\s*[¥￥$元]?\s*(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?))?"
    r"\s*([kKwW万]?)"
)

ITEM_CODE_REGEX = re.compile(r"#([A-Za-z0-9_-]{2,20})")
USD_NOISE_LINE_REGEX = re.compile(r"^\$\s*\d+(?:\.\d+)?$")


def _normalize_number(num_str: str, unit: str) -> float:
    val = float(num_str.replace(",", ""))
    if unit in ("k", "K"):
        val *= 1000
    elif unit in ("w", "W", "万"):
        val *= 10000
    return round(val, 2)


def is_2025_pro(category_name: str, title: str) -> bool:
    text = f"{category_name} {title}".lower()
    patterns = [r"25\s*pro", r"2025\s*款?\s*ipad\s*pro", r"ipad\s*pro\s*2025", r"pro\s*2025"]
    return any(re.search(p, text) for p in patterns)


def parse_timestamp(val: Any) -> Optional[datetime]:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        ts = float(val)
        if ts > 1e12:
            ts /= 1000.0
        if 1e9 < ts < 2.5e9:
            return datetime.fromtimestamp(ts)
        return None
    if isinstance(val, str):
        s = val.strip()
        if s.isdigit():
            return parse_timestamp(int(s))
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d"):
            try:
                return datetime.strptime(s, fmt)
            except ValueError:
                continue
    return None


def extract_price_from_title(title: str) -> Optional[Dict]:
    if not title:
        return None
    raw_lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in title.splitlines()]
    lines = [ln for ln in raw_lines if ln and not USD_NOISE_LINE_REGEX.match(ln)]
    if not lines:
        return None
    full_text = " ".join(lines)
    if len(full_text) < 3:
        return None

    match = PRICE_IN_TITLE_REGEX.search(full_text) or PRICE_IN_TITLE_FALLBACK_REGEX.search(full_text)
    if not match:
        return None

    emoji, p1_str, p2_str, unit = match.groups()
    price_min = _normalize_number(p1_str, unit)
    price_max = _normalize_number(p2_str, unit) if p2_str else price_min
    anchor_price = round((price_min + price_max) / 2, 2) if p2_str else price_min

    ctx_start = max(0, match.start() - 12)
    matched_context = full_text[ctx_start : match.end()].strip()
    price_evidence = f"标题内命中「{matched_context}」（已忽略网页独立价格字段）"

    code_match = ITEM_CODE_REGEX.search(full_text)
    item_code = f"#{code_match.group(1)}" if code_match else ""

    first_line_clean = PRICE_IN_TITLE_FALLBACK_REGEX.sub("", lines[0])
    first_line_clean = ITEM_CODE_REGEX.sub("", first_line_clean).strip(" -|｜/·，,。.")
    before_price = full_text[: match.start()].strip(" -|｜/·，,。.")
    product_name = first_line_clean or before_price or full_text

    return {
        "product_name": product_name,
        "anchor_price": anchor_price,
        "price_min": price_min,
        "price_max": price_max,
        "price_evidence": price_evidence,
        "item_code": item_code,
        "emoji": emoji,
        "raw_title": " | ".join(lines),
    }


def _walk_json_for_tags(obj: Any, found: Dict[str, str]) -> None:
    if isinstance(obj, dict):
        tag_id = obj.get("tagId") or obj.get("tag_id")
        tag_name = obj.get("tagName") or obj.get("tag_name") or obj.get("name")
        if tag_id is not None and tag_name and str(tag_id).isdigit():
            found[str(tag_id)] = str(tag_name).strip()
        for v in obj.values():
            _walk_json_for_tags(v, found)
    elif isinstance(obj, list):
        for item in obj:
            _walk_json_for_tags(item, found)


def _walk_json_for_goods(obj: Any, found: List[Dict]) -> None:
    if isinstance(obj, dict):
        title = obj.get("title") or obj.get("goods_name") or obj.get("goodsName") or obj.get("desp") or obj.get("content")
        goods_id = obj.get("goods_id") or obj.get("goodsId") or obj.get("id") or obj.get("item_id")
        ts_raw = (
            obj.get("time_stamp") or obj.get("timestamp")
            or obj.get("update_time") or obj.get("updateTime")
            or obj.get("create_time") or obj.get("createTime") or obj.get("time")
        )
        if isinstance(title, str) and len(title.strip()) >= 4 and (goods_id is not None or ts_raw is not None):
            found.append({"title": title, "goods_id": str(goods_id or ""), "dt": parse_timestamp(ts_raw)})
        for v in obj.values():
            _walk_json_for_goods(v, found)
    elif isinstance(obj, list):
        for item in obj:
            _walk_json_for_goods(item, found)


def extract_shop_base_url(url: str) -> Tuple[str, str]:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}", parsed.path.rstrip("/").split("/")[-1]


def deduplicate_records(records: List[Dict]) -> List[Dict]:
    sorted_recs = sorted(records, key=lambda r: (1 if r.get("published_at") else 0, len(r["raw_title"])), reverse=True)
    kept: List[Dict] = []
    for rec in sorted_recs:
        is_dup = False
        for existing in kept:
            if rec["anchor_price"] != existing["anchor_price"]:
                continue
            if rec.get("item_url") and rec["item_url"] == existing.get("item_url"):
                is_dup = True
                break
            if rec.get("item_code") and rec["item_code"] == existing.get("item_code") and rec["product_name"][:18] == existing["product_name"][:18]:
                is_dup = True
                break
            if rec["raw_title"] == existing["raw_title"] or rec["raw_title"] in existing["raw_title"]:
                is_dup = True
                break
        if not is_dup:
            kept.append(rec)
    return kept


def scrape_all_categories(url: str, max_scrolls_per_cat: int = 25, scroll_wait_ms: int = 1200, headless: bool = True) -> List[Dict]:
    from playwright.sync_api import sync_playwright

    base_url, shop_id = extract_shop_base_url(url)
    now = datetime.now()
    cutoff_30d, cutoff_90d = now - timedelta(days=30), now - timedelta(days=90)
    api_tags: Dict[str, str] = {}
    api_goods_buffer: List[Dict] = []

    def on_response(response):
        try:
            ct = response.headers.get("content-type", "")
            if ("json" not in ct and "javascript" not in ct) or ("wecatalog.cn" not in response.url and "szwego.com" not in response.url):
                return
            data = response.json()
            _walk_json_for_tags(data, api_tags)
            _walk_json_for_goods(data, api_goods_buffer)
        except Exception:
            pass

    all_records: List[Dict] = []
    with sync_playwright() as p:
        iphone = p.devices["iPhone 13"]
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(**iphone, locale="zh-CN", timezone_id="Asia/Shanghai")
        page = context.new_page()
        page.on("response", on_response)

        def goto_with_retry(target: str, label: str, attempts: int = 3, timeout_ms: int = 60000) -> bool:
            for attempt in range(1, attempts + 1):
                try:
                    page.goto(target, wait_until="domcontentloaded", timeout=timeout_ms)
                    return True
                except Exception as exc:
                    print(f"  [重试 {attempt}/{attempts}] 打开「{label}」失败：{type(exc).__name__}")
                    if attempt < attempts:
                        page.wait_for_timeout(3000)
            return False

        print(f"正在打开店铺主页以获取全部分类：{base_url}")
        if not goto_with_retry(base_url, "店铺主页"):
            print("店铺主页多次重试仍失败，退出本次抓取。")
            browser.close()
            return []
        page.wait_for_timeout(3000)
        try:
            cat_btn = page.locator("text=分类").first
            if cat_btn.is_visible(timeout=3000):
                cat_btn.click()
                page.wait_for_timeout(2000)
        except Exception:
            pass

        if not api_tags:
            qs = parse_qs(urlparse(url).query)
            if "tagId" in qs:
                api_tags[qs["tagId"][0]] = "默认分类"

        categories = [(tid, name) for tid, name in api_tags.items()] if api_tags else [(None, "全部商品")]
        print(f"共识别到 {len(categories)} 个分类：{[c[1] for c in categories]}")

        for idx, (tag_id, tag_name) in enumerate(categories, 1):
            api_goods_buffer.clear()
            target_url = f"{base_url}?tagId={tag_id}" if tag_id else url
            is_25 = is_2025_pro(tag_name, "")
            rule_label = "2025款近30天" if is_25 else "其他机型近90天"
            print(f"\n[{idx}/{len(categories)}] 抓取分类「{tag_name}」（规则：{rule_label}）...")

            if not goto_with_retry(target_url, tag_name):
                print(f"  -> 跳过分类「{tag_name}」（多次超时/失败，继续抓后续分类）")
                continue
            page.wait_for_timeout(2500)

            cat_records: List[Dict] = []
            last_height, stable_rounds = 0, 0
            for _ in range(max_scrolls_per_cat):
                reached_cutoff = False
                for g in list(api_goods_buffer):
                    parsed = extract_price_from_title(g["title"])
                    if not parsed:
                        continue
                    dt = g.get("dt")
                    item_is_25 = is_2025_pro(tag_name, parsed["raw_title"])
                    cutoff = cutoff_30d if item_is_25 else cutoff_90d
                    if dt and dt < cutoff:
                        reached_cutoff = True
                        continue
                    gid = g.get("goods_id", "")
                    goods_shop_token = "_dmCqfGys-9RBDy6pSQf9edZEYyOc29FXuxhizPg"
                    item_url = f"https://www.wecatalog.cn/weshop/goods/{goods_shop_token}/{gid}" if gid else target_url
                    cat_records.append({
                        **parsed,
                        "category": tag_name,
                        "published_at": dt.strftime("%Y-%m-%d %H:%M") if dt else "",
                        "time_rule": "2025款近30天" if item_is_25 else "其他机型近90天",
                        "item_url": item_url,
                    })

                if not api_goods_buffer:
                    candidates = page.evaluate("""() => {
                        const out = [];
                        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT, null);
                        let node;
                        while ((node = walker.nextNode())) {
                            if (['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(node.tagName)) continue;
                            const text = (node.innerText || '').trim();
                            if (!text || text.length > 320 || text.includes('\\n\\n\\n')) continue;
                            if (Array.from(node.children).some(c => (c.innerText || '').trim() === text)) continue;
                            const linkEl = node.closest('a');
                            out.push({ text, href: linkEl ? linkEl.href : '' });
                        }
                        return out;
                    }""")
                    for item in candidates:
                        parsed = extract_price_from_title(item["text"])
                        if not parsed:
                            continue
                        item_is_25 = is_2025_pro(tag_name, parsed["raw_title"])
                        cat_records.append({
                            **parsed,
                            "category": tag_name,
                            "published_at": "",
                            "time_rule": "2025款近30天" if item_is_25 else "其他机型近90天",
                            "item_url": item.get("href") or target_url,
                        })

                if reached_cutoff:
                    print(f"  -> 已到达时间边界（{rule_label}），停止翻页")
                    break

                curr_height = page.evaluate("document.body.scrollHeight")
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(scroll_wait_ms)
                new_height = page.evaluate("document.body.scrollHeight")
                if new_height == curr_height and curr_height == last_height:
                    stable_rounds += 1
                    if stable_rounds >= 2:
                        break
                else:
                    stable_rounds = 0
                last_height = curr_height

            deduped_cat = deduplicate_records(cat_records)
            print(f"  -> 提取 {len(deduped_cat)} 条")
            all_records.extend(deduped_cat)

        browser.close()
    return deduplicate_records(all_records)


def save_outputs(records: List[Dict], output_dir: Path, prefix: str = "price_anchors_all") -> Tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path, json_path = output_dir / f"{prefix}_{ts}.csv", output_dir / f"{prefix}_{ts}.json"
    scraped_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    csv_rows = [{
        "分类": r.get("category", ""),
        "机型名称": r["product_name"],
        "锚点价格(元)": r["anchor_price"],
        "发布时间": r.get("published_at", "") or "未知(页面展示)",
        "筛选规则": r.get("time_rule", ""),
        "价格依据": r["price_evidence"],
        "货号": r["item_code"],
        "原始完整标题": r["raw_title"],
        "商品链接": r.get("item_url", ""),
        "抓取时间": scraped_at,
    } for r in records]

    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(csv_rows, f, ensure_ascii=False, indent=2)
    return csv_path, json_path


def main():
    parser = argparse.ArgumentParser(description="闲鱼/二手回流商全分类价格锚点爬虫")
    parser.add_argument("url", nargs="?", default="https://www.wecatalog.cn/weshop/goods_list/A202507281410213662001430?tagId=87443934")
    parser.add_argument("--scrolls", type=int, default=25)
    parser.add_argument("--wait", type=int, default=1200)
    parser.add_argument("--show-browser", action="store_true")
    parser.add_argument("--out", default="./output")
    args = parser.parse_args()

    records = scrape_all_categories(args.url, args.scrolls, args.wait, not args.show_browser)
    if not records:
        print("未提取到符合条件的数据，可加 --show-browser 观察。")
        return
    prices = [r["anchor_price"] for r in records]
    print(f"\n全分类共提取 {len(records)} 条 | 最低 ¥{min(prices):.0f} | 最高 ¥{max(prices):.0f} | 中位数 ¥{statistics.median(prices):.0f}")
    csv_path, json_path = save_outputs(records, Path(args.out))
    print(f"已导出：\n  CSV : {csv_path.resolve()}\n  JSON: {json_path.resolve()}")


if __name__ == "__main__":
    main()
