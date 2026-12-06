#!/usr/bin/env python3
"""
Script tự động lọc danh sách URL backlink (hỗ trợ 10.000+ URL),
tạo hệ thống trang HTML tĩnh chuẩn AhrefsBot (50 link/trang, Crawl Depth = 1),
tạo sitemap.xml, robots.txt, feed.xml, xuất file report.csv (chuẩn tiếng Việt cho iPhone/Excel),
và gửi thông báo kèm file báo cáo thẳng về Telegram.

Không cần cài thêm thư viện ngoài (chỉ dùng thư viện chuẩn của Python 3).
"""

import csv
import datetime
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

INPUT_FILE = Path("urls.txt")
OUTPUT_DIR = Path("docs")
REPORT_FILE = Path("report.csv")
LINKS_PER_PAGE = 50

# Các nền tảng nổi tiếng chặn hoặc hạn chế AhrefsBot (không thể ép Ahrefs ghi nhận)
BLOCKED_DOMAINS = (
    "linkedin.com",
    "quora.com",
    "slideshare.net",
    "facebook.com",
    "fb.com",
    "instagram.com",
    "tiktok.com",
)

URL_REGEX = re.compile(r"https?://[^\s,\"'<>]+", re.IGNORECASE)


def extract_urls(file_path: Path) -> list[str]:
    if not file_path.exists():
        return []
    raw_text = file_path.read_text(encoding="utf-8-sig", errors="ignore")
    found = URL_REGEX.findall(raw_text)
    cleaned = []
    for u in found:
        u = u.strip().rstrip(").,;]}")
        if u:
            cleaned.append(u)
    return cleaned


def classify_url(url: str) -> tuple[str, str]:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()

    if not host or "." not in host:
        return "INVALID", "URL không hợp lệ"

    if path.endswith(".pdf"):
        return "BLOCKED_PLATFORM", "AhrefsBot không quét link trong file PDF"

    for blocked in BLOCKED_DOMAINS:
        if host == blocked or host.endswith("." + blocked):
            return "BLOCKED_PLATFORM", f"Nền tảng {blocked} chặn hoặc hạn chế AhrefsBot"

    return "READY", "Đã đưa vào trang Hub để kéo AhrefsBot"


def build_site(base_url: str) -> dict:
    raw_urls = extract_urls(INPUT_FILE)
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    now_vn = (
        datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=7)
    ).strftime("%d/%m/%Y %H:%M")

    seen = set()
    ready_urls = []
    report_rows = []
    stats = {
        "total_raw": len(raw_urls),
        "unique": 0,
        "duplicates": 0,
        "ready": 0,
        "blocked": 0,
        "invalid": 0,
        "pages": 0,
    }

    for url in raw_urls:
        if url in seen:
            stats["duplicates"] += 1
            continue
        seen.add(url)
        stats["unique"] += 1

        status, note = classify_url(url)
        if status == "READY":
            stats["ready"] += 1
            ready_urls.append(url)
            page_num = ((len(ready_urls) - 1) // LINKS_PER_PAGE) + 1
            hub_page_url = f"{base_url}/page-{page_num}.html"
            report_rows.append((url, "San_Sang_Crawl", hub_page_url, note))
        elif status == "BLOCKED_PLATFORM":
            stats["blocked"] += 1
            report_rows.append((url, "Nen_Tang_Chan_Bot", "", note))
        else:
            stats["invalid"] += 1
            report_rows.append((url, "Loi_URL", "", note))

    # Dọn thư mục docs cũ và tạo mới
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for old_file in OUTPUT_DIR.glob("*.html"):
        old_file.unlink()

    # Chia trang HTML tĩnh (50 link/trang)
    total_pages = (len(ready_urls) + LINKS_PER_PAGE - 1) // LINKS_PER_PAGE
    stats["pages"] = total_pages

    for page_idx in range(1, total_pages + 1):
        start = (page_idx - 1) * LINKS_PER_PAGE
        chunk = ready_urls[start : start + LINKS_PER_PAGE]
        items_html = "\n".join(
            f'      <li><a href="{html.escape(u, quote=True)}">{html.escape(u)}</a></li>'
            for u in chunk
        )
        prev_link = f'<a href="page-{page_idx - 1}.html">Trang trước</a>' if page_idx > 1 else ""
        next_link = (
            f'<a href="page-{page_idx + 1}.html">Trang sau</a>' if page_idx < total_pages else ""
        )
        page_html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="robots" content="index, follow">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Directory Page {page_idx} - Updated {now_vn}</title>
</head>
<body>
  <header>
    <h1>Directory Batch #{page_idx}</h1>
    <p>Updated: {now_vn} (GMT+7) | <a href="index.html">Trang chủ</a></p>
  </header>
  <main>
    <ol start="{start + 1}">
{items_html}
    </ol>
  </main>
  <footer>
    <nav>{prev_link} | <a href="index.html">Mục lục</a> | {next_link}</nav>
  </footer>
</body>
</html>
"""
        (OUTPUT_DIR / f"page-{page_idx}.html").write_text(page_html, encoding="utf-8")

    # Tạo index.html (Crawl Depth = 1 tới tất cả các trang con)
    index_links = "\n".join(
        f'      <li><a href="page-{i}.html">Danh sách #{i} ({min(LINKS_PER_PAGE, len(ready_urls) - (i - 1) * LINKS_PER_PAGE)} liên kết)</a></li>'
        for i in range(1, total_pages + 1)
    )
    index_html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="robots" content="index, follow">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Resource Directory Hub</title>
</head>
<body>
  <header>
    <h1>Resource Directory Hub</h1>
    <p>Cập nhật: {now_vn} (GMT+7) | Tổng liên kết hợp lệ: {stats['ready']}</p>
  </header>
  <main>
    <ul>
{index_links}
    </ul>
  </main>
  <footer>
    <p><a href="sitemap.xml">Sitemap XML</a> | <a href="feed.xml">RSS Feed</a></p>
  </footer>
</body>
</html>
"""
    (OUTPUT_DIR / "index.html").write_text(index_html, encoding="utf-8")

    # Tạo robots.txt mở hoàn toàn cho AhrefsBot
    robots_txt = (
        "User-agent: AhrefsBot\n"
        "Allow: /\n\n"
        "User-agent: *\n"
        "Allow: /\n\n"
        f"Sitemap: {base_url}/sitemap.xml\n"
    )
    (OUTPUT_DIR / "robots.txt").write_text(robots_txt, encoding="utf-8")

    # Tạo sitemap.xml
    sitemap_entries = [
        f"  <url><loc>{html.escape(base_url)}/</loc><lastmod>{now_iso}</lastmod></url>"
    ]
    for i in range(1, total_pages + 1):
        sitemap_entries.append(
            f"  <url><loc>{html.escape(base_url)}/page-{i}.html</loc><lastmod>{now_iso}</lastmod></url>"
        )
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(sitemap_entries)
        + "\n</urlset>\n"
    )
    (OUTPUT_DIR / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")

    # Tạo feed.xml (RSS 2.0)
    rss_items = "\n".join(
        f"""    <item>
      <title>Directory Batch #{i}</title>
      <link>{html.escape(base_url)}/page-{i}.html</link>
      <guid>{html.escape(base_url)}/page-{i}.html</guid>
      <description>Resource batch #{i} updated {now_vn}</description>
    </item>"""
        for i in range(1, min(total_pages + 1, 51))
    )
    rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Resource Directory Feed</title>
    <link>{html.escape(base_url)}/</link>
    <description>Latest directory updates</description>
{rss_items}
  </channel>
</rss>
"""
    (OUTPUT_DIR / "feed.xml").write_text(rss_xml, encoding="utf-8")

    # Tạo file .nojekyll để GitHub Pages không chạy Jekyll (deploy nhanh hơn)
    (OUTPUT_DIR / ".nojekyll").write_text("", encoding="utf-8")

    # Xuất report.csv chuẩn UTF-8 BOM để mở không lỗi font tiếng Việt trên iPhone/Excel
    with REPORT_FILE.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["STT", "URL_Backlink", "Trang_Thai", "Trang_Hub_Chua_Link", "Ghi_Chu"])
        for idx, row in enumerate(report_rows, start=1):
            writer.writerow([idx, *row])

    return stats


def send_telegram_message(bot_token: str, chat_id: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = json.dumps(
        {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    ).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        resp.read()


def send_telegram_document(
    bot_token: str, chat_id: str, file_path: Path, caption: str
) -> None:
    url = f"https://api.telegram.org/bot{bot_token}/sendDocument"
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    body = bytearray()

    def add_field(name: str, value: str):
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        body.extend(value.encode("utf-8"))
        body.extend(b"\r\n")

    add_field("chat_id", chat_id)
    add_field("caption", caption)

    file_bytes = file_path.read_bytes()
    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(
        f'Content-Disposition: form-data; name="document"; filename="{file_path.name}"\r\n'.encode(
            "utf-8"
        )
    )
    body.extend(b"Content-Type: text/csv\r\n\r\n")
    body.extend(file_bytes)
    body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode("utf-8"))

    req = urllib.request.Request(
        url,
        data=bytes(body),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        resp.read()


def main():
    base_url = os.environ.get("SITE_BASE_URL", "https://example.github.io/backlink-hub").rstrip("/")
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    stats = build_site(base_url)
    print(f"Build completed: {json.dumps(stats, ensure_ascii=False)}")

    if bot_token and chat_id:
        summary = (
            "HOÀN TẤT BUILD HUB KÉO AHREFSBOT\n\n"
            f"- Tổng URL trong file: {stats['total_raw']:,}\n"
            f"- URL trùng đã lọc bỏ: {stats['duplicates']:,}\n"
            f"- Sẵn sàng kéo AhrefsBot: {stats['ready']:,} ({stats['pages']} trang HTML)\n"
            f"- Nền tảng chặn AhrefsBot (LinkedIn/Quora/PDF...): {stats['blocked']:,}\n"
            f"- URL lỗi định dạng: {stats['invalid']:,}\n\n"
            f"Link Hub chính: {base_url}/\n"
            f"Sitemap: {base_url}/sitemap.xml"
        )
        try:
            send_telegram_message(bot_token, chat_id, summary)
            if REPORT_FILE.exists():
                send_telegram_document(
                    bot_token,
                    chat_id,
                    REPORT_FILE,
                    "File báo cáo chi tiết từng URL (mở tốt trên Excel / Numbers iPhone).",
                )
        except urllib.error.URLError as e:
            print(f"Telegram notification error: {e}")


if __name__ == "__main__":
    main()
