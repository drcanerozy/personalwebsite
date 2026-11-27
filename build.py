#!/usr/bin/env python3
"""
Academic Website Builder for Dr. Caner ÖZYILDIRIM
Compiles Obsidian Markdown content (with YAML frontmatter) into bilingual HTML websites (TR & EN).
Zero external dependencies (pure Python 3 standard library).
"""

import os
import re
import json
import glob
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

BASE_DIR = Path(__file__).parent.resolve()
CONTENT_DIR = BASE_DIR / "content"
TEMPLATES_DIR = BASE_DIR / "_templates"

_rss_cache = None

def fetch_substack_rss():
    """
    Fetches and parses the latest articles directly from Substack.
    Prioritizes Substack Archive JSON API for high-res cover images and metadata,
    falling back to RSS XML feed if API is unreachable.
    """
    global _rss_cache
    if _rss_cache is not None:
        return _rss_cache

    feed_articles = []
    
    # 1. PRIMARY: Substack Official Archive API (Accurate cover_image, titles, dates)
    api_url = "https://drcaner.substack.com/api/v1/archive?sort=new&limit=50"
    try:
        import socket
        socket.setdefaulttimeout(5.0)
        req = urllib.request.Request(
            api_url,
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
        )
        with urllib.request.urlopen(req, timeout=5.0) as response:
            posts = json.loads(response.read().decode("utf-8"))
        
        for p in posts:
            post_type = p.get("type", "newsletter")
            # Sadece blog yazıları/postları alınmalı; podcast yayınları ayrı sayfada/bölümde paylaşılıyor
            if post_type == "podcast" or p.get("podcast_url"):
                continue

            title = (p.get("title") or "").strip()
            link = p.get("canonical_url") or f"https://drcaner.substack.com/p/{p.get('slug', '')}"
            date_raw = p.get("post_date") or ""
            date_str = date_raw[:10] if date_raw else ""
            summary = (p.get("description") or "").strip()
            cover_img = p.get("cover_image") or ""
            
            feed_articles.append({
                "title": title,
                "url": link,
                "date": date_str,
                "summary": summary,
                "image_url": cover_img,
                "badge": "Substack",
                "read_time": "6-8 dk",
                "draft": False
            })
            
        if feed_articles:
            _rss_cache = feed_articles
            return _rss_cache
    except Exception:
        pass

    # 2. FALLBACK: Substack RSS Feed
    rss_url = "https://drcaner.substack.com/feed"
    try:
        import socket
        socket.setdefaulttimeout(3.0)
        req = urllib.request.Request(
            rss_url,
            headers={"User-Agent": "Mozilla/5.0 (AcademicWebsiteBuilder/2.0)"}
        )
        with urllib.request.urlopen(req, timeout=3.0) as response:
            xml_data = response.read()
        root = ET.fromstring(xml_data)
        
        for item in root.findall(".//item"):
            # Eğer enclosure ses dosyasıysa podcasttir, hariç tut
            enclosure = item.find("enclosure")
            if enclosure is not None:
                enc_type = enclosure.get("type", "").lower()
                enc_url = enclosure.get("url", "").lower()
                if enc_type.startswith("audio/") or enc_url.endswith(".mp3"):
                    continue

            title = item.findtext("title", "").strip()
            link = item.findtext("link", "").strip()
            pub_date = item.findtext("pubDate", "").strip()
            description = item.findtext("description", "").strip()
            
            # Extract date
            date_str = ""
            if pub_date:
                try:
                    parts = pub_date.split()
                    if len(parts) >= 4:
                        month_map = {
                            "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04",
                            "May": "05", "Jun": "06", "Jul": "07", "Aug": "08",
                            "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"
                        }
                        day = parts[1].zfill(2)
                        mon = month_map.get(parts[2], "01")
                        year = parts[3]
                        date_str = f"{year}-{mon}-{day}"
                except Exception:
                    date_str = pub_date[:10]
            
            # Extract cover image safely
            image_url = ""
            if enclosure is not None:
                enc_url = enclosure.get("url", "")
                enc_type = enclosure.get("type", "").lower()
                if enc_url and (enc_type.startswith("image/") or any(enc_url.endswith(ext) for ext in [".jpg", ".jpeg", ".png", ".webp"])):
                    image_url = enc_url
            
            if not image_url:
                content_elem = item.find("{http://purl.org/rss/1.0/modules/content/}encoded")
                if content_elem is not None and content_elem.text:
                    img_match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', content_elem.text)
                    if img_match:
                        image_url = img_match.group(1)
            
            # Clean description for abstract summary
            clean_desc = re.sub(r'<[^>]+>', '', description).strip()
            if len(clean_desc) > 230:
                clean_desc = clean_desc[:227] + "..."
            
            feed_articles.append({
                "title": title,
                "url": link,
                "date": date_str,
                "summary": clean_desc,
                "image_url": image_url,
                "badge": "Substack",
                "read_time": "6-8 dk",
                "draft": False
            })
        _rss_cache = feed_articles
        return _rss_cache
    except Exception:
        _rss_cache = []
        return _rss_cache

def parse_frontmatter(content):
    """Simple, robust YAML frontmatter parser without external dependencies."""
    if not content.startswith("---"):
        return {}, content
    
    parts = content.split("---", 2)
    if len(parts) < 3:
        return {}, content
    
    frontmatter_text = parts[1].strip()
    body = parts[2].strip()
    
    data = {}
    current_key = None
    in_list = False
    
    for line in frontmatter_text.splitlines():
        line = line.rstrip()
        if not line or line.startswith("#"):
            continue
        
        # List item
        if line.strip().startswith("- ") and current_key:
            val = line.strip()[2:].strip().strip('"\'')
            if current_key not in data or not isinstance(data[current_key], list):
                data[current_key] = []
            data[current_key].append(val)
            continue
        
        if ":" in line:
            key, val = line.split(":", 1)
            key = key.strip()
            val = val.strip()
            
            # Remove inline comments
            if "#" in val and not (val.startswith('"') or val.startswith("'")):
                val = val.split("#", 1)[0].strip()
            
            val = val.strip('"\'')
            
            if val.lower() == "true":
                data[key] = True
            elif val.lower() == "false":
                data[key] = False
            elif val.isdigit():
                data[key] = int(val)
            elif val == "" or val == "[]":
                data[key] = [] if val == "[]" else ""
                current_key = key
            else:
                data[key] = val
                current_key = key
                
    return data, body

def read_md_file(file_path):
    if not os.path.exists(file_path):
        return {}, ""
    with open(file_path, "r", encoding="utf-8") as f:
        return parse_frontmatter(f.read())

def load_section_items(lang_dir, section_name):
    folder = lang_dir / section_name
    if not folder.exists() or not any(folder.glob("*.md")):
        aliases = {
            "projects": "projeler",
            "projeler": "projects",
            "publications": "yayinlar",
            "yayinlar": "publications",
            "teaching": "acik-dersler",
            "tools": "lab-araclari",
            "articles": "yazilar",
            "yazilar": "articles",
            "podcasts": "bulten-podcast"
        }
        if section_name in aliases:
            alt_folder = lang_dir / aliases[section_name]
            if alt_folder.exists() and any(alt_folder.glob("*.md")):
                folder = alt_folder
            elif not folder.exists():
                folder = None
        elif not folder.exists():
            folder = None
    
    items = []
    if folder and folder.exists():
        for md_file in sorted(folder.glob("*.md")):
            data, body = read_md_file(md_file)
            if not data.get("draft", False):
                data["body"] = body
                data["_filename"] = md_file.name
                items.append(data)
                
    # Articles processing: mark local markdown articles and merge with Substack RSS
    if section_name in ["articles", "yazilar"]:
        url_prefix = "yazilar" if lang_dir.name == "tr" else "articles"
        for item in items:
            if item.get("slug"):
                item["is_local"] = True
                item["url"] = f"{url_prefix}/{item['slug']}.html"
                if not item.get("image_url") and item.get("cover_image"):
                    item["image_url"] = item.get("cover_image")

        existing_substacks = set()
        for item in items:
            if item.get("substack_url"):
                existing_substacks.add(item["substack_url"].split("?")[0].rstrip("/"))
            if item.get("slug"):
                existing_substacks.add(f"https://drcaner.substack.com/p/{item['slug']}")
            if item.get("url"):
                existing_substacks.add(item["url"].split("?")[0].rstrip("/"))

        rss_articles = fetch_substack_rss()
        for r_art in rss_articles:
            base_url = r_art.get("url", "").split("?")[0].rstrip("/")
            if base_url and base_url not in existing_substacks:
                r_art["is_local"] = False
                items.append(r_art)
                existing_substacks.add(base_url)
            
    # Sort items
    if section_name in ["articles", "yazilar"]:
        items.sort(key=lambda x: str(x.get("date", "")), reverse=True)
    else:
        items.sort(key=lambda x: (x.get("order", 999), str(x.get("date", "")), str(x.get("year", ""))), reverse=False)
    return items

def generate_html(lang="tr"):
    lang_dir = CONTENT_DIR / lang
    is_tr = (lang == "tr")
    
    # Load Profile Bio & Education
    bio_data, bio_body = read_md_file(lang_dir / "bio.md")
    edu_data, edu_body = read_md_file(lang_dir / "education.md")
    
    # Load Collections
    publications = load_section_items(lang_dir, "publications")
    projects = load_section_items(lang_dir, "projects")
    teaching = load_section_items(lang_dir, "teaching")
    presentations = load_section_items(lang_dir, "presentations")
    tools = load_section_items(lang_dir, "tools")
    articles = load_section_items(lang_dir, "articles")
    podcasts = load_section_items(lang_dir, "podcasts")
    podcasts = list(reversed(podcasts))
    
    # UI Texts
    ui = {
        "title": "Dr. Caner Özyıldırım | Beslenme ve Diyetetik Akademisyeni" if is_tr else "Dr. Caner Özyıldırım | Nutrition & Dietetics Academic",
        "role_subtitle": "Beslenme ve Diyetetik Akademisyeni" if is_tr else "Nutrition & Dietetics Academic",
        "institution": "Akdeniz Üniversitesi Sağlık Bilimleri Fakültesi" if is_tr else "Akdeniz University Faculty of Health Sciences",
        "department": "Beslenme ve Diyetetik Bölümü • Antalya, Türkiye" if is_tr else "Department of Nutrition and Dietetics • Antalya, Turkey",
        "nav_about": "Hakkımda" if is_tr else "About",
        "nav_education": "Eğitim" if is_tr else "Education",
        "nav_publications": "Yayınlar" if is_tr else "Publications",
        "nav_projects": "Projeler" if is_tr else "Projects",
        "nav_teaching": "Dersler" if is_tr else "Teaching",
        "nav_presentations": "Sunumlar" if is_tr else "Presentations",
        "nav_tools": "Araçlar" if is_tr else "Tools",
        "nav_articles": "Yazılar" if is_tr else "Articles",
        "nav_podcasts": "Podcastler" if is_tr else "Podcasts",
        "contact_btn": "İletişim" if is_tr else "Contact",
        "cv_btn": "Özgeçmiş (CV PDF)" if is_tr else "Curriculum Vitae (PDF)",
        "switch_lang_url": "en/" if is_tr else "../",
        "switch_lang_label": "EN" if is_tr else "TR",
        "current_lang_badge": "TR" if is_tr else "EN",
        "all_filter": "Tümü" if is_tr else "All",
        "sci_filter": "Uluslararası SCI/SCI-E" if is_tr else "International SCI/SCI-E",
        "national_filter": "Ulusal Hakemli" if is_tr else "National Peer-Reviewed",
        "book_filter": "Kitap Bölümleri" if is_tr else "Book Chapters",
        "conf_filter": "Konferans Bildirileri" if is_tr else "Conference Proceedings",
        "lay_summary_btn": "Halk İçin Özet" if is_tr else "Lay Summary",
        "bibtex_btn": "BibTeX Al" if is_tr else "Get BibTeX",
        "toggle_pubs_more": f"Tüm Yayınları Gör ({len(publications)} Eser)" if is_tr else f"View All Publications ({len(publications)} Works)",
        "toggle_pubs_less": "Daha Az Göster" if is_tr else "Show Less",
        "toggle_podcasts_more": f"Tüm Bölümleri Gör ({len(podcasts)} Bölüm)" if is_tr else f"View All Episodes ({len(podcasts)} Episodes)",
        "toggle_podcasts_less": "Daha Az Göster" if is_tr else "Show Less",
        "toggle_articles_more": f"Tüm Yazıları Gör ({len(articles)} Yazı)" if is_tr else f"View All Articles ({len(articles)} Articles)",
        "toggle_articles_less": "Daha Az Göster" if is_tr else "Show Less",
        "nav_menu": "Menü" if is_tr else "Menu",
        "footer_rights": "© 2026 Bütün Hakları Saklıdır. Beslenme ve Diyetetik Akademisyeni • Akdeniz Üniversitesi" if is_tr else "© 2026 All Rights Reserved. Nutrition & Dietetics Academic • Akdeniz University",
        "live_slide_btn": "Sunumu Canlı İzle (HTML)" if is_tr else "View Live Slides (HTML)",
        "download_slide_btn": "Slaytları İndir (PDF)" if is_tr else "Download Slides (PDF)",
        "launch_tool_btn": "Aracı Başlat" if is_tr else "Launch Tool",
        "read_more_btn": "Devamını Oku" if is_tr else "Read Article",
        "listen_podcast_btn": "Bölümü Dinle" if is_tr else "Listen Episode",
        "asset_prefix": "" if is_tr else "../"
    }

    # Avatar resolution
    avatar_src = bio_data.get("avatar_url", "")
    if avatar_src:
        avatar_img = f"{ui['asset_prefix']}{avatar_src}" if not avatar_src.startswith("http") else avatar_src
    elif (Path("assets/images/profil.jpg")).exists():
        avatar_img = f"{ui['asset_prefix']}assets/images/profil.jpg"
    elif (Path("assets/images/profile.jpg")).exists():
        avatar_img = f"{ui['asset_prefix']}assets/images/profile.jpg"
    elif (Path("assets/images/avatar.jpg")).exists():
        avatar_img = f"{ui['asset_prefix']}assets/images/avatar.jpg"
    elif (Path("assets/images/profile.png")).exists():
        avatar_img = f"{ui['asset_prefix']}assets/images/profile.png"
    elif (Path("profil.jpg")).exists():
        avatar_img = f"{ui['asset_prefix']}profil.jpg"
    else:
        avatar_img = "https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&q=80&w=600"

    # Helper for rendering publications HTML
    pubs_html = []
    bibtex_dict = {}
    for idx, pub in enumerate(publications, 1):
        pid = f"bib-{idx}"
        abs_id = f"abs-{idx}"
        cat_class = pub.get("category", "sci")
        badge = pub.get("badge", "SCI-E")
        title = pub.get("title", f"Publication {idx}")
        authors = pub.get("authors_formatted", pub.get("authors", ""))
        if isinstance(authors, list):
            authors = ", ".join(authors)
        journal_info = pub.get("journal_info", pub.get("journal", ""))
        doi = pub.get("doi", "")
        doi_url = pub.get("url", f"https://doi.org/{doi}" if doi and not doi.startswith("http") else doi)
        link_label = "Makale Linki" if is_tr else "View Article"
        if not doi and "dergipark" in doi_url:
            link_label = "Dergide Gör" if is_tr else "Journal Page"
        elif not doi and ("pdf" in doi_url.lower() or "cv" in doi_url.lower()):
            link_label = "Kitap Detayı (CV PDF)" if is_tr else "Book Details (CV PDF)"
            doi_url = f"{ui['asset_prefix']}CV_Ozyildirim.pdf"

        lay_summary = pub.get("lay_summary", "")
        bibtex = pub.get("bibtex", "")
        if bibtex:
            bibtex_dict[pid] = bibtex

        doi_btn = f"<a href='{doi_url}' target='_blank' rel='noopener noreferrer' class='inline-flex items-center space-x-1 text-academic-700 font-semibold hover:underline'><i class='fa-solid fa-arrow-up-right-from-square'></i><span>{link_label}</span></a>" if doi_url else ""
        bib_btn = f"<button onclick=\"copyBibtex('{pid}')\" class='inline-flex items-center space-x-1 text-slate-600 hover:text-academic-700 transition'><i class='fa-solid fa-quote-right'></i><span>{ui['bibtex_btn']}</span></button>" if bibtex else ""

        init_style = 'style="display: none;"' if idx > 5 else ''

        card = f"""
                <!-- {idx}. {title} -->
                <div class="pub-item {cat_class} border border-slate-200 rounded-xl p-6 bg-warmBg hover:shadow-md transition" {init_style}>
                    <div class="flex flex-wrap items-start justify-between gap-2">
                        <span class="text-xs font-semibold bg-emerald-100 text-emerald-800 px-2.5 py-1 rounded-full">{badge}</span>
                    </div>
                    <h3 class="text-lg font-bold text-academic-900 mt-3 font-serif">
                        {idx}. {title}
                    </h3>
                    <p class="text-sm text-slate-600 mt-2">
                        {authors}
                    </p>
                    <p class="text-xs text-slate-500 mt-2">
                        <em>{journal_info}</em>
                    </p>
                    <div class="mt-4 flex flex-wrap gap-3 text-xs">
                        {doi_btn}
                        {bib_btn}
                    </div>
                </div>"""
        pubs_html.append(card)

    # Helper for Projects HTML
    projects_html = []
    for prj in projects:
        p_badge = prj.get("badge", "Proje" if is_tr else "Project")
        p_badge_color = prj.get("badge_color", "blue")
        p_icon = prj.get("icon", "fa-diagram-project" if "cost" in p_badge.lower() else "fa-flask")
        p_title = prj.get("title", "")
        p_summary = prj.get("summary", prj.get("body", ""))
        p_contribution = prj.get("contribution", "")
        p_role = prj.get("role", "")
        p_wg = prj.get("working_groups", "")
        p_funder = prj.get("funder", "")
        p_scope = prj.get("scope", "")
        p_date = prj.get("date", "")
        p_active = prj.get("active_status", "")
        p_url = prj.get("url", "")
        p_label = prj.get("link_label", "")
        
        # Color styling for badge
        if "amber" in p_badge_color or "ca24166" in p_badge.lower():
            badge_style = "bg-amber-100 text-amber-900 border border-amber-200"
        elif "emerald" in p_badge_color or "green" in p_badge_color or "ca23110" in p_badge.lower():
            badge_style = "bg-emerald-100 text-emerald-900 border border-emerald-200"
        elif "purple" in p_badge_color or "bap" in p_badge.lower():
            badge_style = "bg-purple-100 text-purple-900 border border-purple-200"
        else:
            badge_style = "bg-blue-100 text-blue-900 border border-blue-200"
            
        # Role and Working Groups block
        role_block = ""
        if p_role or p_wg or p_active:
            role_parts = []
            if p_role:
                role_parts.append(f"<span class='font-semibold text-slate-800'>{'Görev:' if is_tr else 'Role:'}</span> {p_role}")
            if p_wg:
                role_parts.append(f"<span class='font-semibold text-slate-800'>{'Çalışma Grupları:' if is_tr else 'Working Groups:'}</span> {p_wg}")
            if p_active:
                role_parts.append(f"<span class='inline-block text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200/60 mt-1'>{p_active}</span>")
            role_block = f"<div class='mt-3 p-3 bg-slate-50/80 rounded-lg border border-slate-200/70 text-xs text-slate-600 space-y-1.5'>{'<br>'.join(role_parts)}</div>"
            
        # Footer info & button
        footer_info = p_funder if p_funder else (p_scope if p_scope else "")
        if p_url:
            if p_url.startswith("http"):
                target_attr = "target='_blank' rel='noopener noreferrer'"
                btn_url = p_url
                btn_label = p_label or ("COST Aksiyon Portalı" if is_tr else "COST Action Portal")
            else:
                target_attr = "target='_blank'"
                btn_url = f"{ui['asset_prefix']}{p_url}"
                btn_label = p_label or ("Detaylar (CV PDF)" if is_tr else "Details (CV PDF)")
            action_btn = f"<a href='{btn_url}' {target_attr} class='text-academic-700 font-semibold hover:underline flex items-center space-x-1'><span>{btn_label}</span> <i class='fa-solid fa-arrow-up-right-from-square text-[10px] ml-1'></i></a>"
        else:
            action_btn = ""

        card = f"""
                <!-- Project: {p_title} -->
                <div class="bg-warmBg rounded-xl border border-slate-200 p-6 shadow-sm flex flex-col justify-between hover:shadow-md hover:border-academic-700 transition">
                    <div>
                        <div class="flex flex-wrap justify-between items-center gap-2 mb-3">
                            <span class="text-xs font-bold px-3 py-1 rounded-full flex items-center {badge_style}">
                                <i class="fa-solid {p_icon} mr-1.5 text-[11px]"></i> {p_badge}
                            </span>
                            {f'<span class="text-xs text-slate-400 font-mono">{p_date}</span>' if p_date else ''}
                        </div>
                        <h3 class="text-xl font-serif font-bold text-academic-900">
                            {p_title}
                        </h3>
                        <p class="text-sm text-slate-600 mt-3 leading-relaxed">
                            {p_summary}
                        </p>
                        {role_block}
                    </div>
                    <div class="mt-6 pt-4 border-t border-slate-200 flex flex-wrap justify-between items-center gap-2 text-xs">
                        <span class="text-slate-600 font-medium">{footer_info}</span>
                        {action_btn}
                    </div>
                </div>"""
        projects_html.append(card)

    # Helper for Presentations HTML
    pres_html = []
    for pres in presentations:
        p_badge = pres.get("badge", "[Kongre / Etkinlik]")
        p_date = pres.get("date", "[Tarih]")
        p_title = pres.get("title", "[Sunum Başlığı]")
        p_desc = pres.get("summary", pres.get("body", "[Sunum Açıklaması]"))
        p_slides = pres.get("slide_count", "[Slayt Sayısı]")
        p_live = pres.get("html_url", "")
        if p_live and not p_live.startswith("http") and not is_tr and not p_live.startswith("../"):
            p_live = f"../{p_live}"
        p_dl = pres.get("download_url", "")
        if p_dl and not p_dl.startswith("http") and not is_tr and not p_dl.startswith("../"):
            p_dl = f"../{p_dl}"
        
        # Title links directly to presentation
        title_html = f"<a href='{p_live}' target='_blank' rel='noopener noreferrer' class='hover:text-emerald-700 transition flex items-center justify-between group'><span>{p_title}</span><i class='fa-solid fa-arrow-up-right-from-square text-xs text-slate-400 group-hover:text-emerald-700 transition ml-2'></i></a>" if p_live else p_title

        card = f"""
                <div class="bg-warmBg rounded-xl border border-slate-200 p-6 flex flex-col justify-between hover:shadow-md hover:border-academic-700 transition">
                    <div>
                        <div class="flex justify-between items-center mb-3">
                            <span class="text-[11px] font-bold bg-amber-100 text-amber-900 px-2.5 py-0.5 rounded-full">{p_badge}</span>
                            <span class="text-xs text-slate-400 font-mono">{p_date}</span>
                        </div>
                        <h3 class="font-serif font-bold text-lg text-academic-900">
                            {title_html}
                        </h3>
                        <p class="text-xs text-slate-600 mt-2.5 leading-relaxed">
                            {p_desc}
                        </p>
                    </div>
                    <div class="mt-5 pt-4 border-t border-slate-200 flex flex-wrap justify-between items-center gap-2 text-xs">
                        <span class="text-slate-500 font-mono text-[11px]"><i class="fa-solid fa-file-powerpoint text-amber-600 mr-1"></i> {p_slides}</span>
                    </div>
                </div>"""
        pres_html.append(card)

    if not pres_html:
        empty_pres_msg = "Yakında konferans ve ders sunumları buraya eklenecektir." if is_tr else "Conference and lecture slides will be added here soon."
        pres_html.append(f"""
                <div class="col-span-full py-12 px-6 rounded-2xl bg-white border border-slate-200 text-center flex flex-col items-center justify-center">
                    <div class="w-12 h-12 rounded-full bg-amber-50 text-amber-700 flex items-center justify-center mb-3">
                        <i class="fa-solid fa-person-chalkboard text-lg"></i>
                    </div>
                    <p class="text-sm text-slate-600 font-medium">{empty_pres_msg}</p>
                </div>""")

    # Helper for Teaching HTML
    teaching_cards_html = []
    for idx, course in enumerate(teaching, 1):
        det_id = f"course-det-{idx}"
        icon_id = f"course-icon-{idx}"
        c_title = course.get("title", f"Course {idx}")
        c_badge = course.get("badge", "Lisans Modülü" if is_tr else "Undergraduate")
        c_semester = course.get("semester", "")
        badge_text = f"{c_badge} ({c_semester})" if c_semester else c_badge
        c_icon = course.get("icon", "fa-graduation-cap")
        c_summary = course.get("summary", "")
        c_topics = course.get("topics", "")
        c_lab = course.get("lab_ai_practice", "")
        c_classroom = course.get("classroom_practices", "")
        c_seminars = course.get("student_seminars", "")
        c_notebooklm = course.get("notebooklm_url", "")
        c_outcomes = course.get("learning_outcomes", "")
        c_syllabus = course.get("syllabus_url", "")
        
        detail_blocks = []
        if c_topics:
            detail_blocks.append(f"<p><strong>🎯 {'Ana Konular:' if is_tr else 'Core Topics:'}</strong> {c_topics}</p>")
        if c_classroom:
            detail_blocks.append(f"<p><strong>💡 {'Sınıf İçi Uygulamalar & AI:' if is_tr else 'Classroom Practice & AI:'}</strong> {c_classroom}</p>")
        elif c_lab:
            detail_blocks.append(f"<p><strong>💡 {'Pratik & Uygulama:' if is_tr else 'Practice & Lab:'}</strong> {c_lab}</p>")
        if c_seminars:
            detail_blocks.append(f"<p><strong>🎤 {'Öğrenci Seminerleri & Sunumlar:' if is_tr else 'Student Seminars & Presentations:'}</strong> {c_seminars}</p>")
        if c_outcomes:
            detail_blocks.append(f"<p><strong>🚀 {'Kazanımlar:' if is_tr else 'Outcomes:'}</strong> {c_outcomes}</p>")
        if c_notebooklm:
            detail_blocks.append(f"<p class='pt-2'><a href='{c_notebooklm}' target='_blank' rel='noopener noreferrer' class='inline-flex items-center space-x-1.5 px-3 py-1 bg-purple-50 text-purple-700 hover:bg-purple-100 rounded-lg text-xs font-semibold border border-purple-200 transition'><i class='fa-solid fa-robot'></i><span>{'Yapay Zeka Destekli Ders Notları (NotebookLM)' if is_tr else 'AI Interactive Notebook (NotebookLM)'} &rarr;</span></a></p>")
        c_slides_url = course.get("slides_url", "")
        if c_slides_url:
            c_slides_title = course.get("slides_title", "İnteraktif Ders Sunumu (Canlı İzle)" if is_tr else "Interactive Presentation (Live)")
            slides_link = c_slides_url.replace("../", ui["asset_prefix"])
            detail_blocks.append(f"<p class='pt-2'><a href='{slides_link}' target='_blank' class='inline-flex items-center space-x-1.5 px-3 py-1 bg-amber-50 text-amber-900 hover:bg-amber-100 rounded-lg text-xs font-semibold border border-amber-300 transition'><i class='fa-solid fa-play text-amber-700 text-[10px]'></i><span>{c_slides_title} &rarr;</span></a></p>")
        if c_syllabus:
            detail_blocks.append(f"<p class='pt-2'><a href='{ui['asset_prefix']}{c_syllabus}' target='_blank' class='inline-flex items-center space-x-1 text-academic-700 font-semibold hover:underline'><i class='fa-solid fa-file-pdf'></i><span>{'Ders İzlencesi (PDF)' if is_tr else 'Syllabus (PDF)'}</span></a></p>")
            
        details_inner = "\n                            ".join(detail_blocks)
        
        c_filename = course.get("_filename", f"course-{idx}.md")
        slug = c_filename.replace(".md", "")
        course_url = f"dersler/{slug}.html" if is_tr else f"courses/{slug}.html"
        
        card = f"""
                <!-- Course {idx}: {c_title} -->
                <div class="bg-white rounded-xl border border-slate-200 shadow-sm hover:border-academic-700 transition flex flex-col justify-between overflow-hidden">
                    <div class="p-5">
                        <div class="flex items-center justify-between">
                            <span class="text-[11px] font-bold text-academic-700 bg-academic-50 px-2.5 py-1 rounded">{badge_text}</span>
                            <i class="fa-solid {c_icon} text-academic-700 text-lg"></i>
                        </div>
                        <h3 class="font-bold text-slate-900 text-base mt-3">
                            <a href="{course_url}" class="hover:text-academic-700 transition flex items-center justify-between group">
                                <span>{c_title}</span>
                                <i class="fa-solid fa-arrow-up-right-from-square text-xs text-slate-400 group-hover:text-academic-700 transition ml-2"></i>
                            </a>
                        </h3>
                        <p class="text-xs text-slate-600 mt-2 leading-relaxed">
                            {c_summary}
                        </p>
                    </div>
                    <div class="border-t border-slate-100 bg-warmBg p-5">
                        <button onclick="toggleCourseDetails('{det_id}', '{icon_id}')" class="w-full flex items-center justify-between text-xs font-bold text-academic-700 hover:text-academic-900 transition">
                            <span>{'Ders İçeriği & Detaylar' if is_tr else 'Course Details & Highlights'}</span>
                            <i id="{icon_id}" class="fa-solid fa-chevron-down text-[11px] transition-transform duration-200"></i>
                        </button>
                        <div id="{det_id}" class="hidden mt-3 text-xs text-slate-600 space-y-2 border-t border-slate-200 pt-3">
                            {details_inner}
                        </div>
                    </div>
                </div>"""
        teaching_cards_html.append(card)

    teaching_section_cards = "\n".join(teaching_cards_html)

    # Helper for Tools HTML
    tools_html = []
    for tool in tools:
        t_badge = tool.get("badge", "[Kategori]")
        t_tech = tool.get("tech", "[R / Shiny / Python]")
        t_title = tool.get("title", "[Araç Adı]")
        t_desc = tool.get("summary", tool.get("body", "[Araç Açıklaması]"))
        t_url = tool.get("url", "https://github.com/drcanerozy")
        t_status = tool.get("status", "Açık Kaynak" if is_tr else "Open Source")
        
        card = f"""
                <div class="bg-white rounded-xl border border-slate-200 p-6 flex flex-col justify-between hover:shadow-md hover:border-purple-600 transition group">
                    <div>
                        <div class="flex justify-between items-center mb-3">
                            <span class="text-[11px] font-bold bg-purple-100 text-purple-900 px-2.5 py-0.5 rounded-full">{t_badge}</span>
                            <span class="text-xs text-purple-600 font-mono font-bold">{t_tech}</span>
                        </div>
                        <h3 class="font-serif font-bold text-lg text-slate-900 group-hover:text-purple-700 transition">
                            {t_title}
                        </h3>
                        <p class="text-xs text-slate-600 mt-2.5 leading-relaxed">
                            {t_desc}
                        </p>
                    </div>
                    <div class="mt-5 pt-4 border-t border-slate-100 flex justify-between items-center text-xs">
                        <span class="text-slate-500 flex items-center"><i class="fa-solid fa-code mr-1.5 text-purple-600"></i> {t_status}</span>
                        <a href="{t_url}" target="_blank" rel="noopener noreferrer" class="text-purple-700 font-bold group-hover:underline flex items-center space-x-1">
                            <span>{ui['launch_tool_btn']} &rarr;</span>
                        </a>
                    </div>
                </div>"""
        tools_html.append(card)

    if not tools_html:
        empty_tools_msg = "Yakında interaktif hesaplama ve analiz araçları buraya eklenecektir." if is_tr else "Interactive calculation and analysis tools will be added here soon."
        tools_html.append(f"""
                <div class="col-span-full py-12 px-6 rounded-2xl bg-white border border-slate-200 text-center flex flex-col items-center justify-center">
                    <div class="w-12 h-12 rounded-full bg-purple-50 text-purple-700 flex items-center justify-center mb-3">
                        <i class="fa-solid fa-code text-lg"></i>
                    </div>
                    <p class="text-sm text-slate-600 font-medium">{empty_tools_msg}</p>
                </div>""")

    # Helper for Articles HTML (Substack Showcase Cards)
    articles_html = []
    for art_idx, art in enumerate(articles):
        is_local = art.get("is_local", False)
        a_badge = art.get("badge", "Bilimsel Analiz" if is_local else "Substack")
        a_date = art.get("date", "[Tarih]")
        a_title = art.get("title", "[Yazı Başlığı]")
        a_desc = art.get("summary", art.get("body", "[Yazı Özeti]"))
        a_time = art.get("read_time", "6 dk" if is_tr else "6 min")
        a_img = art.get("image_url", "")
        if a_img and not a_img.startswith("http"):
            a_img = f"{ui['asset_prefix']}{a_img.lstrip('/')}"

        if is_local:
            a_url = art.get("url", f"yazilar/{art.get('slug')}.html")
            target_attr = ""
            read_btn_label = "Yazıyı Oku" if is_tr else "Read Article"
            btn_icon = "fa-solid fa-arrow-right"
            btn_style = "bg-amber-100 hover:bg-academic-700 text-amber-900 hover:text-white"
        else:
            a_url = art.get("url", "https://drcaner.substack.com")
            target_attr = 'target="_blank" rel="noopener noreferrer"'
            read_btn_label = "Substack'te Oku & Abone Ol" if is_tr else "Read & Subscribe"
            btn_icon = "fa-solid fa-arrow-up-right-from-square"
            btn_style = "bg-amber-100 hover:bg-[#FF6719] text-amber-900 hover:text-white"
        
        if a_img:
            webp_src = ""
            if not a_img.startswith("http"):
                base_no_ext = os.path.splitext(a_img)[0]
                webp_src = f'<source srcset="{base_no_ext}.webp" type="image/webp">'
            img_block = f"""
                    <a href="{a_url}" {target_attr} class="block h-44 sm:h-48 w-full overflow-hidden relative bg-slate-100 border-b border-slate-100">
                        <picture>
                            {webp_src}
                            <img src="{a_img}" alt="{a_title}" loading="lazy" decoding="async" width="600" height="340" class="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500">
                        </picture>
                        <span class="absolute top-3 left-3 text-[11px] font-bold bg-white/95 backdrop-blur-md text-amber-900 border border-amber-200/80 px-2.5 py-0.5 rounded-full shadow-sm">{a_badge}</span>
                    </a>"""
            content_padding = "p-6"
            meta_header = f'<div class="text-xs text-slate-400 font-mono mb-2 flex items-center"><i class="fa-regular fa-calendar mr-1.5 text-slate-400"></i>{a_date}</div>'
        else:
            img_block = ""
            content_padding = "p-6"
            meta_header = f"""
                        <div class="flex justify-between items-center mb-3">
                            <span class="text-[11px] font-bold bg-amber-100 text-amber-900 px-2.5 py-0.5 rounded-full">{a_badge}</span>
                            <span class="text-xs text-slate-400 font-mono">{a_date}</span>
                        </div>"""

        sub_btn_title = "Substack'te Oku & Abone Ol" if is_tr else "Read on Substack & Subscribe"
        hide_style = ' style="display: none;"' if art_idx >= 6 else ''
        card = f"""
                <article class="article-item bg-warmBg rounded-2xl border border-slate-200 overflow-hidden flex flex-col justify-between hover:shadow-lg hover:border-amber-400/80 transition-all duration-300 group"{hide_style}>
                    <div>
                        {img_block}
                        <div class="{content_padding}">
                            {meta_header}
                            <h3 class="font-serif font-bold text-lg text-academic-900 group-hover:text-amber-700 transition leading-snug">
                                <a href="{a_url}" {target_attr} class="block">
                                    {a_title}
                                </a>
                            </h3>
                            <p class="text-xs text-slate-600 mt-2.5 leading-relaxed">
                                {a_desc}
                            </p>
                        </div>
                    </div>
                    <div class="px-6 pb-5 pt-3.5 border-t border-slate-200/70 flex justify-between items-center text-xs bg-white/40">
                        <span class="flex items-center text-slate-500 font-medium"><i class="fa-regular fa-clock mr-1.5 text-amber-600"></i> {a_time}</span>
                        <div class="flex items-center space-x-2">
                            {f'''<a href="{art.get('substack_url', 'https://drcaner.substack.com')}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center space-x-1 text-slate-600 hover:text-[#FF6719] bg-white hover:bg-orange-50 border border-slate-200 hover:border-orange-200 font-semibold px-2.5 py-1.5 rounded-lg transition shadow-2xs" title="{sub_btn_title}">
                                <svg class="w-3.5 h-3.5 fill-current text-[#FF6719]" viewBox="0 0 24 24"><path d="M22.539 8.242H1.46V5.406h21.08v2.836zM1.46 10.812V24L12 18.11 22.54 24V10.812H1.46zM22.54 0H1.46v2.836h21.08V0z"/></svg>
                                <span class="text-[11px] hidden sm:inline">Substack</span>
                            </a>''' if is_local else ''}
                            <a href="{a_url}" {target_attr} class="inline-flex items-center space-x-1.5 {btn_style} font-bold px-3 py-1.5 rounded-lg transition shadow-xs">
                                <span>{read_btn_label}</span>
                                <i class="{btn_icon} text-[10px]"></i>
                            </a>
                        </div>
                    </div>
                </article>"""
        articles_html.append(card)

    hide_archive_style = ' style="display: none;"' if len(articles) >= 6 else ''
    articles_html.append(f"""
                <div class="article-item bg-warmBg rounded-2xl border border-slate-200 p-6 flex flex-col justify-center items-center text-center hover:shadow-md hover:border-amber-400/80 transition"{hide_archive_style}>
                    <div class="w-12 h-12 rounded-full bg-amber-100 text-amber-700 flex items-center justify-center mb-3 shadow-xs">
                        <svg class="w-6 h-6 fill-current text-[#FF6719]" viewBox="0 0 24 24"><path d="M22.539 8.242H1.46V5.406h21.08v2.836zM1.46 10.812V24L12 18.11 22.54 24V10.812H1.46zM22.54 0H1.46v2.836h21.08V0z"/></svg>
                    </div>
                    <h3 class="font-serif font-bold text-base text-slate-800">{"Tüm Bülten Arşivi" if is_tr else "Full Newsletter Archive"}</h3>
                    <p class="text-xs text-slate-500 mt-1.5 max-w-xs leading-relaxed">
                        {"Tüm güncel ve geçmiş yazı dizilerine Substack bültenim üzerinden ulaşabilirsiniz." if is_tr else "Access all past and current articles directly on my Substack publication."}
                    </p>
                    <a href="https://drcaner.substack.com" target="_blank" rel="noopener noreferrer" class="mt-4 inline-flex items-center space-x-1.5 text-xs font-semibold text-amber-900 bg-white hover:bg-[#FF6719] hover:text-white border border-amber-300 px-3.5 py-1.5 rounded-lg transition shadow-xs">
                        <span>{"Substack'e Git" if is_tr else "Visit Substack"}</span>
                        <span>&rarr;</span>
                    </a>
                </div>""")

    # Helper for Podcasts HTML
    podcasts_html = []
    for idx, pod in enumerate(podcasts, 1):
        p_ep = pod.get("episode", "Bölüm #01" if is_tr else "Episode #01")
        p_dur = pod.get("duration", "30 dk" if is_tr else "30 min")
        p_date = pod.get("date", "[Tarih]")
        p_title = pod.get("title", "[Bölüm Başlığı]")
        p_desc = pod.get("summary", pod.get("body", "[Bölüm Özeti]"))
        p_url = pod.get("spotify_url", pod.get("url", "https://open.spotify.com"))
        init_style = 'style="display: none;"' if idx > 6 else ''
        
        card = f"""
                <div class="pod-item bg-warmBg rounded-xl border border-slate-200 p-6 flex flex-col justify-between hover:shadow-md hover:border-emerald-600 transition group" {init_style}>
                    <div>
                        <div class="flex justify-between items-center mb-3">
                            <span class="text-[11px] font-bold bg-emerald-100 text-emerald-900 px-2.5 py-0.5 rounded-full border border-emerald-200/80">{p_ep}</span>
                            <span class="text-xs text-slate-400 font-mono flex items-center"><i class="fa-regular fa-clock mr-1"></i> {p_dur}</span>
                        </div>
                        <h3 class="font-serif font-bold text-lg text-academic-900 group-hover:text-emerald-700 transition">
                            {p_title}
                        </h3>
                        <p class="text-xs text-slate-600 mt-2.5 leading-relaxed">
                            {p_desc}
                        </p>
                    </div>

                    <div class="mt-5 pt-4 border-t border-slate-200 flex justify-between items-center text-xs">
                        <a href="{p_url}" target="_blank" rel="noopener noreferrer" class="text-emerald-700 font-semibold group-hover:underline flex items-center space-x-1.5">
                            <i class="fa-brands fa-spotify text-sm"></i>
                            <span>{ui['listen_podcast_btn']}</span>
                        </a>
                        <span class="text-slate-400 text-[11px] font-mono">{p_date}</span>
                    </div>
                </div>"""
        podcasts_html.append(card)

    if not podcasts_html:
        empty_pod_msg = "Yakında yeni podcast bölümleri buraya eklenecektir." if is_tr else "New podcast episodes will be added here soon."
        podcasts_html.append(f"""
                <div class="col-span-full py-12 px-6 rounded-2xl bg-white border border-slate-200 text-center flex flex-col items-center justify-center">
                    <div class="w-12 h-12 rounded-full bg-emerald-50 text-emerald-700 flex items-center justify-center mb-3">
                        <i class="fa-solid fa-microphone text-lg"></i>
                    </div>
                    <p class="text-sm text-slate-600 font-medium">{empty_pod_msg}</p>
                </div>""")

    # Format BibTeX dictionary for JS
    bibtex_js_obj = "{\n"
    for k, v in bibtex_dict.items():
        escaped_v = v.replace("\\", "\\\\").replace("`", "\\`").replace("$", "\\$")
        bibtex_js_obj += f"            '{k}': `{escaped_v}`,\n"
    bibtex_js_obj += "        }"

    page_url = "https://canerozy.com/" if is_tr else "https://canerozy.com/en/"
    meta_desc = bio_data.get('meta_description', 'Dr. Caner Özyıldırım - Akdeniz Üniversitesi Beslenme ve Diyetetik Bölümü. Beslenme Örüntüleri, Obezite, Biyoistatistik, Veri Görselleştirme ve Yapay Zeka.' if is_tr else 'Dr. Caner Özyıldırım - Akdeniz University Department of Nutrition and Dietetics. Dietary Patterns, Obesity, Biostatistics, Data Visualization, and Artificial Intelligence.')
    schema_job = "Beslenme ve Diyetetik Akademisyeni" if is_tr else "Nutrition & Dietetics Academic"
    schema_inst = "Akdeniz Üniversitesi" if is_tr else "Akdeniz University"
    schema_alumni = "Ankara Üniversitesi Sağlık Bilimleri Enstitüsü" if is_tr else "Ankara University Graduate School of Health Sciences"

    html = f"""<!DOCTYPE html>
<html lang="{lang}" class="scroll-smooth">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{ui['title']}</title>
    <meta name="description" content="{meta_desc}">
    <link rel="canonical" href="{page_url}">
    <link rel="alternate" hreflang="tr" href="https://canerozy.com/">
    <link rel="alternate" hreflang="en" href="https://canerozy.com/en/">
    <link rel="alternate" hreflang="x-default" href="https://canerozy.com/">
    <link rel="alternate" type="application/rss+xml" title="{'Dr. Caner Özyıldırım — Bilimsel Yazılar' if is_tr else 'Dr. Caner Özyıldırım — Scientific Articles'}" href="{'https://canerozy.com/yazilar/feed.xml' if is_tr else 'https://canerozy.com/en/articles/feed.xml'}">

    <!-- Open Graph / Facebook -->
    <meta property="og:type" content="website">
    <meta property="og:url" content="{page_url}">
    <meta property="og:title" content="{ui['title']}">
    <meta property="og:description" content="{meta_desc}">
    <meta property="og:image" content="https://canerozy.com/assets/images/profil.jpg">
    <meta property="og:site_name" content="Dr. Caner Özyıldırım">
    <meta property="og:locale" content="{'tr_TR' if is_tr else 'en_US'}">

    <!-- Twitter Cards -->
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:url" content="{page_url}">
    <meta name="twitter:title" content="{ui['title']}">
    <meta name="twitter:description" content="{meta_desc}">
    <meta name="twitter:image" content="https://canerozy.com/assets/images/profil.jpg">
    <meta name="twitter:site" content="@CanerOzy">
    <meta name="twitter:creator" content="@CanerOzy">

    <!-- Academic Schema.org (JSON-LD) for Google Search Knowledge Graph -->
    <script type="application/ld+json">
    {{
      "@context": "https://schema.org",
      "@graph": [
        {{
          "@type": "WebSite",
          "@id": "https://canerozy.com/#website",
          "url": "https://canerozy.com/",
          "name": "Dr. Caner Özyıldırım",
          "alternateName": ["Dr. Caner ÖZYILDIRIM", "Caner Özyıldırım", "canerozy.com"],
          "description": "{meta_desc}",
          "inLanguage": "{'tr' if is_tr else 'en'}",
          "publisher": {{ "@id": "https://canerozy.com/#person" }}
        }},
        {{
          "@type": "Person",
          "@id": "https://canerozy.com/#person",
          "name": "Dr. Caner Özyıldırım",
          "honorificPrefix": "Dr.",
          "alternateName": ["Dr. Caner ÖZYILDIRIM", "Caner Özyıldırım"],
          "jobTitle": "{schema_job}",
          "url": "https://canerozy.com",
          "image": "https://canerozy.com/assets/images/profil.jpg",
          "worksFor": {{
            "@type": "EducationalOrganization",
            "name": "{schema_inst}",
            "url": "https://www.akdeniz.edu.tr"
          }},
          "alumniOf": [
            {{
              "@type": "EducationalOrganization",
              "name": "{schema_alumni}"
            }},
            {{
              "@type": "EducationalOrganization",
              "name": "Ondokuz Mayıs Üniversitesi"
            }}
          ],
          "sameAs": [
            "https://scholar.google.com/citations?user=AEqyhhgAAAAJ&hl=tr",
            "https://orcid.org/0000-0001-8227-9575",
            "https://avesis.akdeniz.edu.tr/canerozyildirim",
            "https://drcaner.substack.com",
            "https://open.spotify.com/show/1iDkEseWWy9Sd75Qkmb1Ab",
            "https://www.linkedin.com/in/caner-ozyildirim-35345b228",
            "https://x.com/CanerOzy"
          ],
          "knowsAbout": [
            "Nutrition and Dietetics",
            "Dietary Patterns",
            "Obesity Management",
            "GLP-1 and Incretin Therapies",
            "Intermittent Fasting",
            "Ultra-Processed Foods",
            "Biostatistics",
            "Data Visualization",
            "Artificial Intelligence"
          ]
        }}
      ]
    }}
    </script>

    <!-- Favicon -->
    <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🧬</text></svg>">

    <!-- Tailwind CSS -->
    <script src="https://cdn.tailwindcss.com"></script>
    
    <!-- Google Fonts -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=Playfair+Display:ital,wght@0,500;0,600;0,700;1,400&display=swap" rel="stylesheet">
    
    <!-- FontAwesome Icons -->
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
    
    <script>
        tailwind.config = {{
            theme: {{
                extend: {{
                    colors: {{
                        academic: {{
                            50: '#f4f6f8',
                            100: '#e5e9ef',
                            200: '#cbd4e1',
                            700: '#2b4c6f',
                            800: '#1e3854',
                            900: '#0f1f31',
                        }},
                        warmBg: '#fbfaf8',
                        accent: '#c5a059',
                    }},
                    fontFamily: {{
                        serif: ['Playfair Display', 'serif'],
                        sans: ['Inter', 'sans-serif'],
                    }}
                }}
            }}
        }}
    </script>
    <style>
        body {{
            background-color: #fbfaf8;
            color: #2d3748;
        }}
        .glass-header {{
            background: rgba(251, 250, 248, 0.94);
            backdrop-filter: blur(10px);
            -webkit-backdrop-filter: blur(10px);
        }}
        .academic-border {{
            border-color: rgba(43, 76, 111, 0.12);
        }}
        ::-webkit-scrollbar {{
            width: 8px;
        }}
        ::-webkit-scrollbar-track {{
            background: #f1f1f1;
        }}
        ::-webkit-scrollbar-thumb {{
            background: #cbd4e1;
            border-radius: 4px;
        }}
        ::-webkit-scrollbar-thumb:hover {{
            background: #2b4c6f;
        }}
        @keyframes fadeInOut {{
            0% {{ opacity: 0; transform: translateY(10px); }}
            15% {{ opacity: 1; transform: translateY(0); }}
            85% {{ opacity: 1; transform: translateY(0); }}
            100% {{ opacity: 0; transform: translateY(-10px); }}
        }}
        .toast-active {{
            animation: fadeInOut 3s ease forwards;
        }}
    </style>
</head>
<body class="font-sans antialiased selection:bg-academic-700 selection:text-white pb-16 md:pb-0">

    <!-- Toast Notification -->
    <div id="toast" class="fixed bottom-6 right-6 z-50 hidden bg-academic-900 text-white px-5 py-3 rounded-xl shadow-2xl border border-academic-700 flex items-center space-x-3 text-sm">
        <i class="fa-solid fa-circle-check text-emerald-400 text-base"></i>
        <span id="toast-message">BibTeX alıntısı panoya kopyalandı!</span>
    </div>

    <!-- NAVIGATION BAR -->
    <header class="sticky top-0 z-50 glass-header border-b academic-border transition-all duration-300">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="flex justify-between h-20 items-center">
                <div class="flex items-center space-x-3">
                    <div class="w-10 h-10 rounded-full bg-academic-700 text-white flex items-center justify-center font-serif font-bold text-xl shadow-sm">
                        CÖ
                    </div>
                    <div>
                        <a href="#" class="font-serif font-bold text-xl text-academic-900 tracking-tight hover:text-academic-700 transition">Dr. Caner ÖZYILDIRIM</a>
                        <p class="text-xs text-slate-500 font-medium">{ui['role_subtitle']}</p>
                    </div>
                </div>

                <!-- Desktop Navigation -->
                <nav class="hidden xl:flex items-center space-x-5 text-sm font-medium text-slate-700">
                    <a href="#about" class="hover:text-academic-700 transition">{ui['nav_about']}</a>
                    <a href="#education" class="hover:text-academic-700 transition">{ui['nav_education']}</a>
                    <a href="#publications" class="hover:text-academic-700 transition">{ui['nav_publications']}</a>
                    <a href="#projects" class="hover:text-academic-700 transition">{ui['nav_projects']}</a>
                    <a href="#teaching" class="hover:text-academic-700 transition">{ui['nav_teaching']}</a>
                    <a href="#articles" class="hover:text-academic-700 transition">{ui['nav_articles']}</a>
                    <a href="#presentations" class="hover:text-academic-700 transition font-semibold text-academic-700">{ui['nav_presentations']}</a>
                    <a href="#tools" class="hover:text-academic-700 transition font-semibold text-purple-700">{ui['nav_tools']}</a>
                    <a href="#podcasts" class="hover:text-academic-700 transition">{ui['nav_podcasts']}</a>
                </nav>

                <!-- Language Switcher & Contact CTA -->
                <div class="hidden sm:flex items-center space-x-3">
                    <!-- Language Toggle Button -->
                    <a href="{ui['switch_lang_url']}" class="inline-flex items-center space-x-1.5 bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-bold px-3 py-2 rounded-lg border border-slate-300 transition shadow-sm" title="{'Switch to English' if is_tr else 'Türkçe Sayfaya Geç'}">
                        <i class="fa-solid fa-globe text-slate-600"></i>
                        <span>{ui['switch_lang_label']}</span>
                    </a>

                    <a href="mailto:canerozyildirim@akdeniz.edu.tr" class="inline-flex items-center space-x-2 bg-academic-700 hover:bg-academic-800 text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow-sm transition transform hover:-translate-y-0.5">
                        <i class="fa-solid fa-envelope"></i>
                        <span>{ui['contact_btn']}</span>
                    </a>
                </div>

                <!-- Mobile Menu Button -->
                <div class="flex items-center space-x-2 xl:hidden">
                    <a href="{ui['switch_lang_url']}" class="bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-bold px-2.5 py-1.5 rounded-md border border-slate-300">
                        {ui['switch_lang_label']}
                    </a>
                    <button id="mobile-menu-btn" aria-label="Menüyü Aç" class="text-slate-700 text-xl focus:outline-none p-2">
                        <i id="menu-icon" class="fa-solid fa-bars"></i>
                    </button>
                </div>
            </div>
        </div>

        <!-- Mobile Nav Menu -->
        <div id="mobile-menu" class="hidden xl:hidden border-b academic-border bg-white px-4 pt-2 pb-6 space-y-3 text-sm shadow-lg">
            <a href="#about" class="mobile-nav-link block py-2 text-slate-700 hover:text-academic-700 font-medium">{ui['nav_about']}</a>
            <a href="#education" class="mobile-nav-link block py-2 text-slate-700 hover:text-academic-700 font-medium">{ui['nav_education']}</a>
            <a href="#publications" class="mobile-nav-link block py-2 text-slate-700 hover:text-academic-700 font-medium">{ui['nav_publications']}</a>
            <a href="#projects" class="mobile-nav-link block py-2 text-slate-700 hover:text-academic-700 font-medium">{ui['nav_projects']}</a>
            <a href="#teaching" class="mobile-nav-link block py-2 text-slate-700 hover:text-academic-700 font-medium">{ui['nav_teaching']}</a>
            <a href="#articles" class="mobile-nav-link block py-2 text-slate-700 hover:text-academic-700 font-medium">{ui['nav_articles']}</a>
            <a href="#presentations" class="mobile-nav-link block py-2 text-academic-700 font-semibold">{ui['nav_presentations']}</a>
            <a href="#tools" class="mobile-nav-link block py-2 text-purple-700 font-semibold">{ui['nav_tools']}</a>
            <a href="#podcasts" class="mobile-nav-link block py-2 text-slate-700 hover:text-academic-700 font-medium">{ui['nav_podcasts']}</a>
            <a href="mailto:canerozyildirim@akdeniz.edu.tr" class="mobile-nav-link block text-center bg-academic-700 text-white py-2.5 rounded-md font-semibold">{ui['contact_btn']}</a>
        </div>
    </header>

    <!-- 1. HERO / NARRATIVE CV SECTION -->
    <section id="about" class="py-16 md:py-24 border-b academic-border">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
                
                <!-- Profile Image & Badges Column -->
                <div class="lg:col-span-4 flex flex-col items-center text-center">
                    <div class="relative mb-6">
                        <img src="{avatar_img}" 
                             alt="Dr. Caner ÖZYILDIRIM" 
                             width="256" height="256" fetchpriority="high"
                             class="w-56 h-56 md:w-64 md:h-64 object-cover rounded-2xl shadow-xl border-4 border-white ring-1 ring-slate-200">
                        <span class="absolute bottom-3 right-3 bg-emerald-500 text-white p-2 rounded-full text-xs shadow-md" title="Aktif Araştırmacı">
                            <i class="fa-solid fa-check"></i>
                        </span>
                    </div>

                    <h2 class="text-2xl font-serif font-bold text-academic-900">Dr. Caner ÖZYILDIRIM</h2>
                    <p class="text-sm font-semibold text-academic-700 mt-1">{ui['role_subtitle']}</p>
                    <p class="text-xs text-slate-600 mt-1">{ui['institution']}</p>
                    <p class="text-xs text-slate-500">{ui['department']}</p>
                    
                    <!-- ORCID / AVESİS / Scholar / CV -->
                    <div class="flex flex-wrap justify-center gap-2 mt-4 text-xs font-medium">
                        <a href="https://orcid.org/0000-0001-8227-9575" target="_blank" rel="noopener noreferrer" class="bg-slate-100 hover:bg-slate-200 text-slate-700 px-3 py-1.5 rounded-md border border-slate-200 flex items-center space-x-1.5 transition shadow-sm" title="ORCID Profile">
                            <i class="fa-brands fa-orcid text-emerald-600 text-sm"></i>
                            <span>0000-0001-8227-9575</span>
                        </a>
                        <a href="{bio_data.get('avesis_url', 'https://avesis.akdeniz.edu.tr/canerozyildirim')}" target="_blank" rel="noopener noreferrer" class="bg-slate-100 hover:bg-slate-200 text-slate-700 px-3 py-1.5 rounded-md border border-slate-200 flex items-center space-x-1.5 transition shadow-sm" title="Akdeniz AVESİS">
                            <i class="fa-solid fa-building-columns text-academic-700 text-sm"></i>
                            <span>Akdeniz AVESİS</span>
                        </a>
                        <a href="{bio_data.get('scholar_url', 'https://scholar.google.com/citations?user=AEqyhhgAAAAJ&hl=tr')}" target="_blank" rel="noopener noreferrer" class="bg-slate-100 hover:bg-slate-200 text-slate-700 px-3 py-1.5 rounded-md border border-slate-200 flex items-center space-x-1.5 transition shadow-sm" title="Google Scholar">
                            <i class="fa-solid fa-graduation-cap text-blue-600 text-sm"></i>
                            <span>Google Scholar</span>
                        </a>
                        <a href="{ui['asset_prefix']}CV_Ozyildirim.pdf" target="_blank" class="bg-academic-50 hover:bg-academic-100 text-academic-700 px-3 py-1.5 rounded-md border border-academic-200 flex items-center space-x-1.5 transition shadow-sm">
                            <i class="fa-solid fa-file-arrow-down"></i>
                            <span>{ui['cv_btn']}</span>
                        </a>
                    </div>

                    <!-- Social Icons -->
                    <div class="flex flex-wrap justify-center items-center gap-3 mt-6 text-slate-600 text-lg">
                        <a href="mailto:{bio_data.get('email', 'canerozyildirim@akdeniz.edu.tr')}" class="hover:text-academic-700 transition p-1" title="E-posta"><i class="fa-solid fa-envelope"></i></a>
                        <a href="{bio_data.get('instagram', 'https://www.instagram.com/canerozy/')}" target="_blank" rel="noopener noreferrer" class="hover:text-pink-600 transition p-1" title="Instagram"><i class="fa-brands fa-instagram"></i></a>
                        <a href="{bio_data.get('twitter', 'https://x.com/CanerOzy')}" target="_blank" rel="noopener noreferrer" class="hover:text-slate-900 transition p-1" title="X (Twitter)"><i class="fa-brands fa-x-twitter"></i></a>
                        <a href="{bio_data.get('substack', 'https://drcaner.substack.com')}" target="_blank" rel="noopener noreferrer" class="hover:text-amber-600 transition p-1" title="Substack (Yazılar & Blog)"><i class="fa-solid fa-newspaper"></i></a>
                        <a href="{bio_data.get('spotify', 'https://open.spotify.com/show/1iDkEseWWy9Sd75Qkmb1Ab?si=cc2b552b6c984f7f')}" target="_blank" rel="noopener noreferrer" class="hover:text-emerald-500 transition p-1" title="Spotify Podcast (Konsantre Podcast)"><i class="fa-brands fa-spotify"></i></a>
                        <a href="#podcasts" class="hover:text-purple-500 transition p-1" title="Podcastler"><i class="fa-solid fa-podcast"></i></a>
                        <a href="{bio_data.get('linkedin', 'https://www.linkedin.com/in/caner-ozyildirim-35345b228')}" target="_blank" rel="noopener noreferrer" class="hover:text-blue-600 transition p-1" title="LinkedIn"><i class="fa-brands fa-linkedin"></i></a>
                    </div>
                </div>

                <!-- Academic Narrative Bio -->
                <div class="lg:col-span-8 space-y-6">
                    <div class="inline-flex items-center space-x-2 bg-academic-50 text-academic-700 px-3 py-1 rounded-full text-xs font-semibold uppercase tracking-wider">
                        <i class="fa-solid fa-feather-pointed"></i>
                        <span>{bio_data.get('tagline', 'Akademik Profil & Araştırma Vizyonu' if is_tr else 'Academic Profile & Research Vision')}</span>
                    </div>

                    <h1 class="text-3xl md:text-4xl font-serif font-bold text-academic-900 leading-tight">
                        {"Dr. Caner Özyıldırım — Beslenme ve Diyetetik, Obezite ve Metabolik Sağlık" if is_tr else "Dr. Caner Özyıldırım — Nutrition & Dietetics, Obesity and Metabolic Health"}
                    </h1>

                    <h2 class="text-xl md:text-2xl font-serif font-semibold text-slate-800">
                        {bio_data.get('heading', 'Bilimsel Yaşantımın Kısa Bir Özeti' if is_tr else 'A Brief Summary of My Academic Journey')}
                    </h2>

                    <div class="text-slate-700 leading-relaxed text-base space-y-4">
                        {bio_body}
                    </div>
                </div>

            </div>
        </div>
    </section>

    <!-- 2. EDUCATION SECTION -->
    <section id="education" class="py-16 bg-white border-b academic-border">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="max-w-3xl mb-10">
                <span class="text-xs font-semibold text-accent uppercase tracking-widest">{'Akademik Geçmiş & Dereceler' if is_tr else 'Academic Background & Degrees'}</span>
                <h2 class="text-3xl font-serif font-bold text-academic-900 mt-1">{ui['nav_education']} & {'Akademik Görevler' if is_tr else 'Academic Positions'}</h2>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 gap-8">
                <!-- Education Column -->
                <div class="space-y-6">
                    <h3 class="text-xl font-serif font-bold text-academic-900 flex items-center space-x-2">
                        <i class="fa-solid fa-graduation-cap text-academic-700"></i>
                        <span>{'Eğitim Bilgileri' if is_tr else 'Education'}</span>
                    </h3>

                    <!-- PhD -->
                    <div class="p-5 rounded-xl border border-slate-200 bg-warmBg">
                        <div class="flex justify-between items-start">
                            <div>
                                <span class="text-xs font-bold text-academic-700 bg-academic-100 px-2.5 py-0.5 rounded">{'Doktora (PhD)' if is_tr else 'Doctor of Philosophy (PhD)'}</span>
                                <h4 class="font-bold text-slate-900 text-base mt-2">{'Ankara Üniversitesi Sağlık Bilimleri Enstitüsü' if is_tr else 'Ankara University Graduate School of Health Sciences'}</h4>
                                <p class="text-xs text-slate-600 font-medium">{'Beslenme ve Diyetetik Anabilim Dalı • 2019 – 2024' if is_tr else 'Department of Nutrition and Dietetics • 2019 – 2024'}</p>
                            </div>
                            <span class="text-xs font-mono text-slate-400">12 {'Kasım' if is_tr else 'November'} 2024</span>
                        </div>
                        <p class="text-xs text-slate-700 mt-3">
                            <strong>{'Tez:' if is_tr else 'Dissertation:'}</strong> <em>{'Non-Alkolik Yağlı Karaciğer Hastalığı (NAFLD) Şiddetine Göre Diyetle İlişkili Risk Faktörlerinin Değerlendirilmesi' if is_tr else 'Evaluation of Diet-Related Risk Factors According to the Severity of Non-Alcoholic Fatty Liver Disease (NAFLD)'}</em>
                        </p>
                        <p class="text-xs text-slate-500 mt-1">{'Danışman:' if is_tr else 'Advisor:'} Prof. Dr. Nurcan Yabancı Ayhan</p>
                    </div>

                    <!-- MSc -->
                    <div class="p-5 rounded-xl border border-slate-200 bg-warmBg">
                        <div class="flex justify-between items-start">
                            <div>
                                <span class="text-xs font-bold text-academic-700 bg-academic-100 px-2.5 py-0.5 rounded">{'Yüksek Lisans (MSc)' if is_tr else 'Master of Science (MSc)'}</span>
                                <h4 class="font-bold text-slate-900 text-base mt-2">{'Ondokuz Mayıs Üniversitesi Sağlık Bilimleri Enstitüsü' if is_tr else 'Ondokuz Mayis University Graduate School of Health Sciences'}</h4>
                                <p class="text-xs text-slate-600 font-medium">{'Beslenme Bilimleri (Tezli) • 2016 – 2019' if is_tr else 'Nutritional Sciences (With Thesis) • 2016 – 2019'}</p>
                            </div>
                            <span class="text-xs font-mono text-slate-400">{'Ocak' if is_tr else 'January'} 2019</span>
                        </div>
                        <p class="text-xs text-slate-700 mt-3">
                            <strong>{'Tez:' if is_tr else 'Thesis:'}</strong> <em>{'İlk Kez Koroner Arter Hastalığı Tanısı Alan Bireylerde Zonulin, Total Antioksidan Kapasite, Total Oksidatif Seviye ve Beslenme İlişkisinin Değerlendirilmesi' if is_tr else 'Evaluation of the Relationship Between Zonulin, Total Antioxidant Capacity, Total Oxidant Status and Nutrition in Newly Diagnosed Coronary Artery Disease Patients'}</em>
                        </p>
                        <p class="text-xs text-slate-500 mt-1">{'Danışman:' if is_tr else 'Advisor:'} Dr. Öğr. Üyesi Alper Tokay</p>
                    </div>

                    <!-- BSc -->
                    <div class="p-5 rounded-xl border border-slate-200 bg-warmBg">
                        <div class="flex justify-between items-start">
                            <div>
                                <span class="text-xs font-bold text-academic-700 bg-academic-100 px-2.5 py-0.5 rounded">{'Lisans (BSc)' if is_tr else 'Bachelor of Science (BSc)'}</span>
                                <h4 class="font-bold text-slate-900 text-base mt-2">{'Ondokuz Mayıs Üniversitesi Sağlık Bilimleri Fakültesi' if is_tr else 'Ondokuz Mayis University Faculty of Health Sciences'}</h4>
                                <p class="text-xs text-slate-600 font-medium">{'Beslenme ve Diyetetik Bölümü • 2012 – 2016' if is_tr else 'Department of Nutrition and Dietetics • 2012 – 2016'}</p>
                            </div>
                            <span class="text-xs font-mono text-slate-400">{'Haziran' if is_tr else 'June'} 2016</span>
                        </div>
                    </div>
                </div>

                <!-- Academic Appointments -->
                <div class="space-y-6">
                    <h3 class="text-xl font-serif font-bold text-academic-900 flex items-center space-x-2">
                        <i class="fa-solid fa-briefcase text-academic-700"></i>
                        <span>{'Akademik Görevler' if is_tr else 'Academic Positions'}</span>
                    </h3>

                    <!-- Appointment -->
                    <div class="p-5 rounded-xl border border-slate-200 bg-warmBg">
                        <div class="flex justify-between items-start">
                            <div>
                                <span class="text-xs font-bold text-emerald-800 bg-emerald-100 px-2.5 py-0.5 rounded">{'Aktif Görev' if is_tr else 'Current Position'}</span>
                                <h4 class="font-bold text-slate-900 text-base mt-2">{'Araştırma Görevlisi Dr.' if is_tr else 'Research Assistant, PhD'}</h4>
                                <p class="text-xs text-slate-600 font-medium">{'Akdeniz Üniversitesi Sağlık Bilimleri Fakültesi' if is_tr else 'Akdeniz University Faculty of Health Sciences'}</p>
                                <p class="text-xs text-slate-500">{'Beslenme ve Diyetetik Bölümü • 2017 – Günümüz' if is_tr else 'Department of Nutrition and Dietetics • 2017 – Present'}</p>
                            </div>
                        </div>
                        <p class="text-xs text-slate-700 mt-3 leading-relaxed">
                            {'Klinik ve epidemiyolojik araştırmalar yürütme, biyoistatistiksel modelleme, lisans dersleri anlatımı ve lisans bitirme tezleri danışmanlığı.' if is_tr else 'Conducting clinical and epidemiological research, biostatistical modeling, undergraduate teaching, and mentoring bachelor theses.'}
                        </p>
                    </div>
                </div>
            </div>
        </div>
    </section>

    <!-- 3. PUBLICATIONS SECTION -->
    <section id="publications" class="py-16 bg-white border-b academic-border">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="flex flex-col md:flex-row md:items-end justify-between mb-10">
                <div>
                    <span class="text-xs font-semibold text-accent uppercase tracking-widest">{'Bibliyografya & Bilimsel Çıktılar' if is_tr else 'Bibliography & Scientific Outputs'}</span>
                    <h2 class="text-3xl font-serif font-bold text-academic-900 mt-1">{ui['nav_publications']}</h2>
                </div>

                <!-- Filter Tabs -->
                <div class="mt-4 md:mt-0 flex flex-wrap gap-2 text-xs font-medium" id="pub-filters">
                    <button data-filter="all" class="pub-filter-btn active bg-academic-700 text-white px-3.5 py-2 rounded-lg transition shadow-sm">{ui['all_filter']} ({len(publications)})</button>
                    <button data-filter="sci" class="pub-filter-btn bg-slate-100 text-slate-700 hover:bg-slate-200 px-3.5 py-2 rounded-lg transition">{ui['sci_filter']}</button>
                    <button data-filter="national" class="pub-filter-btn bg-slate-100 text-slate-700 hover:bg-slate-200 px-3.5 py-2 rounded-lg transition">{ui['national_filter']}</button>
                    <button data-filter="book" class="pub-filter-btn bg-slate-100 text-slate-700 hover:bg-slate-200 px-3.5 py-2 rounded-lg transition">{ui['book_filter']}</button>
                    <button data-filter="conference" class="pub-filter-btn bg-slate-100 text-slate-700 hover:bg-slate-200 px-3.5 py-2 rounded-lg transition">{ui['conf_filter']}</button>
                </div>
            </div>

            <!-- Publications Container -->
            <div class="space-y-6" id="publications-container">
                {"".join(pubs_html)}
            </div>

            <!-- Expand/Collapse Toggle -->
            <div id="toggle-pubs-container" class="mt-8 flex justify-center">
                <button onclick="toggleShowAllPubs()" class="inline-flex items-center space-x-2 bg-white hover:bg-academic-50 text-academic-700 font-semibold px-6 py-3 rounded-xl border border-academic-200 shadow-sm transition transform hover:-translate-y-0.5">
                    <span id="toggle-pubs-text">{ui['toggle_pubs_more']}</span>
                    <i id="toggle-pubs-icon" class="fa-solid fa-chevron-down text-xs ml-1"></i>
                </button>
            </div>
        </div>
    </section>

    <!-- 4. PROJECTS SECTION -->
    <section id="projects" class="py-16 bg-white border-b academic-border">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="flex flex-col md:flex-row md:items-end justify-between mb-8">
                <div>
                    <span class="text-xs font-semibold text-accent uppercase tracking-widest">{'Bilimsel Araştırma & İşbirlikleri' if is_tr else 'Scientific Research & Collaborations'}</span>
                    <h2 class="text-3xl font-serif font-bold text-academic-900 mt-1">{ui['nav_projects']}</h2>
                </div>
                <div class="mt-3 md:mt-0 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <span class="bg-amber-100 text-amber-900 px-2.5 py-1 rounded-full font-semibold border border-amber-200 flex items-center"><i class="fa-solid fa-diagram-project mr-1.5"></i> COST CA24166 (INFLAMomx)</span>
                    <span class="bg-emerald-100 text-emerald-900 px-2.5 py-1 rounded-full font-semibold border border-emerald-200 flex items-center"><i class="fa-solid fa-diagram-project mr-1.5"></i> COST CA23110 (INFOGUT)</span>
                </div>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 gap-8">
                {"".join(projects_html)}
            </div>
        </div>
    </section>

    <!-- 5. TEACHING SECTION -->
    <section id="teaching" class="py-16 border-b academic-border">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="max-w-3xl mb-10">
                <span class="text-xs font-semibold text-accent uppercase tracking-widest">{'Pedagoji & Eğitim Faaliyetleri' if is_tr else 'Pedagogy & Teaching'}</span>
                <h2 class="text-3xl font-serif font-bold text-academic-900 mt-1">{'Sorumlusu Olduğum Dersler' if is_tr else 'Courses Taught'}</h2>
                <p class="text-sm text-slate-600 mt-1">{'Akdeniz Üniversitesi Sağlık Bilimleri Fakültesi Beslenme ve Diyetetik Bölümü bünyesinde yürütülen dersler:' if is_tr else 'Courses taught at Akdeniz University Faculty of Health Sciences, Department of Nutrition and Dietetics:'}</p>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
{teaching_section_cards}
            </div>
        </div>
    </section>

    <!-- 6. ARTICLES SECTION -->
    <section id="articles" class="py-16 bg-white border-b academic-border">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="flex flex-col md:flex-row md:items-end justify-between mb-8">
                <div>
                    <span class="text-xs font-semibold text-accent uppercase tracking-widest">{'Düşünceler, Denemeler & Analizler' if is_tr else 'Thoughts, Essays & Analysis'}</span>
                    <h2 class="text-3xl font-serif font-bold text-academic-900 mt-1">{ui['nav_articles']}</h2>
                    <p class="text-sm text-slate-600 mt-1">{'Sondan eskiye doğru yayımlanan bilimsel değerlendirmeler ve yazılar:' if is_tr else 'Chronologically ordered scientific articles, op-eds, and reviews:'}</p>
                </div>

                <div class="mt-4 md:mt-0 flex flex-wrap items-center gap-2.5">
                    <a href="{'yazilar/' if is_tr else 'articles/'}" class="inline-flex items-center space-x-2 text-xs font-bold text-academic-700 hover:text-white bg-academic-50 hover:bg-academic-700 px-4 py-2 rounded-xl border border-academic-200 transition shadow-2xs">
                        <i class="fa-solid fa-newspaper text-amber-600"></i>
                        <span>{'Tüm Yazılar Arşivi' if is_tr else 'All Articles Archive'} &rarr;</span>
                    </a>
                    <a href="https://drcaner.substack.com" target="_blank" rel="noopener noreferrer" class="inline-flex items-center space-x-2 text-xs font-semibold text-amber-900 hover:text-amber-950 bg-amber-50 hover:bg-amber-100 px-4 py-2 rounded-xl border border-amber-200 transition">
                        <svg class="w-3.5 h-3.5 fill-current text-[#FF6719]" viewBox="0 0 24 24"><path d="M22.539 8.242H1.46V5.406h21.08v2.836zM1.46 10.812V24L12 18.11 22.54 24V10.812H1.46zM22.54 0H1.46v2.836h21.08V0z"/></svg>
                        <span>{'Substack' if is_tr else 'Substack'} &rarr;</span>
                    </a>
                </div>
            </div>

            <!-- Substack Newsletter Subscribe Box -->
            <div class="mb-10 bg-gradient-to-br from-amber-500/10 via-orange-500/5 to-transparent border border-amber-200/80 rounded-2xl p-6 sm:p-8 flex flex-col md:flex-row items-center justify-between gap-6 shadow-xs">
                <div class="space-y-2 max-w-2xl text-center md:text-left">
                    <div class="inline-flex items-center space-x-2 text-[11px] font-bold uppercase tracking-wider text-amber-900 bg-amber-100/90 px-2.5 py-0.5 rounded-full">
                        <svg class="w-3 h-3 fill-current text-[#FF6719]" viewBox="0 0 24 24"><path d="M22.539 8.242H1.46V5.406h21.08v2.836zM1.46 10.812V24L12 18.11 22.54 24V10.812H1.46zM22.54 0H1.46v2.836h21.08V0z"/></svg>
                        <span>{'Substack Bülteni' if is_tr else 'Substack Newsletter'}</span>
                    </div>
                    <h3 class="text-xl sm:text-2xl font-serif font-bold text-slate-900">
                        {'Yeni Bilimsel Yazıları E-Postanızda Okuyun' if is_tr else 'Get New Scientific Articles in Your Inbox'}
                    </h3>
                    <p class="text-xs sm:text-sm text-slate-600 leading-relaxed">
                        {'Metabolizma, obezite farmakoterapisi, ultra-işlenmiş gıdalar ve kanıta dayalı beslenme üzerine kaleme aldığım derinlemesine derleme ve yazılara ücretsiz abone olun.' if is_tr else 'Subscribe for free to receive in-depth essays on metabolism, incretin therapies, ultra-processed foods, and evidence-based nutrition.'}
                    </p>
                </div>
                <div class="w-full md:w-auto flex-shrink-0">
                    <form action="https://drcaner.substack.com/subscribe" method="get" target="_blank" class="flex flex-col sm:flex-row gap-2.5 w-full md:w-auto">
                        <input type="email" name="email" required placeholder="{'E-posta adresiniz...' if is_tr else 'Your email address...'}" class="px-4 py-2.5 text-xs bg-white border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-amber-500 focus:border-amber-500 shadow-xs w-full sm:w-64">
                        <button type="submit" class="bg-[#FF6719] hover:bg-[#e05912] text-white text-xs font-semibold px-5 py-2.5 rounded-xl shadow-md hover:shadow-lg transition flex items-center justify-center space-x-2 whitespace-nowrap">
                            <span>{'Ücretsiz Abone Ol' if is_tr else 'Subscribe Free'}</span>
                            <i class="fa-solid fa-arrow-right text-[10px]"></i>
                        </button>
                    </form>
                </div>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6" id="articles-grid">
                {"".join(articles_html)}
            </div>

            <!-- Expand/Collapse Toggle for Articles -->
            {f'''<div id="toggle-articles-container" class="mt-10 flex justify-center">
                <button onclick="toggleShowAllArticles()" class="inline-flex items-center space-x-2 bg-white hover:bg-amber-50 text-academic-700 hover:text-amber-900 font-semibold px-6 py-3 rounded-xl border border-slate-200 hover:border-amber-300 shadow-sm transition transform hover:-translate-y-0.5 text-xs sm:text-sm">
                    <span id="toggle-articles-text">{ui['toggle_articles_more']}</span>
                    <i id="toggle-articles-icon" class="fa-solid fa-chevron-down text-xs ml-1 text-amber-600"></i>
                </button>
            </div>''' if len(articles) > 6 else ''}
        </div>
    </section>

    <!-- 7. PRESENTATIONS SECTION -->
    <section id="presentations" class="py-16 bg-warmBg border-b academic-border">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="flex flex-col md:flex-row md:items-end justify-between mb-10">
                <div>
                    <span class="text-xs font-semibold text-accent uppercase tracking-widest">{'Akademik Sunumlar & Eğitim Materyalleri' if is_tr else 'Academic Slides & Teaching Materials'}</span>
                    <h2 class="text-3xl font-serif font-bold text-academic-900 mt-1">{ui['nav_presentations']}</h2>
                </div>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {"".join(pres_html)}
            </div>
        </div>
    </section>

    <!-- 8. TOOLS SECTION -->
    <section id="tools" class="py-16 bg-white border-b academic-border">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="flex flex-col md:flex-row md:items-end justify-between mb-10">
                <div>
                    <span class="text-xs font-semibold text-purple-700 uppercase tracking-widest">{'Hesaplamalı Çözümler & Yazılımlar' if is_tr else 'Computational Solutions & Software'}</span>
                    <h2 class="text-3xl font-serif font-bold text-academic-900 mt-1">{ui['nav_tools']}</h2>
                    <p class="text-sm text-slate-600 mt-1">{'Geliştirdiğim hesaplayıcılar, veri analiz araçları ve simülasyonlar:' if is_tr else 'Interactive calculators, data analysis tools, and computational simulations:'}</p>
                </div>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {"".join(tools_html)}
            </div>
        </div>
    </section>

    <!-- 9. PODCASTS SECTION -->
    <section id="podcasts" class="py-16 bg-white border-b academic-border">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="flex flex-col md:flex-row md:items-end justify-between mb-10">
                <div>
                    <span class="text-xs font-semibold text-accent uppercase tracking-widest">{'Sesli Yayınlar & Söyleşiler' if is_tr else 'Audio Episodes & Podcasts'}</span>
                    <h2 class="text-3xl font-serif font-bold text-academic-900 mt-1">{ui['nav_podcasts']}</h2>
                    <p class="text-sm text-slate-600 mt-1">{'Beslenme bilimi ve klinik kanıtlar üzerine sesli tartışmalar:' if is_tr else 'Audio discussions on nutritional biochemistry and clinical evidence:'}</p>
                </div>

                <div class="mt-6 md:mt-0 flex flex-wrap gap-2.5 text-xs font-medium">
                    <a href="https://open.spotify.com/show/1iDkEseWWy9Sd75Qkmb1Ab?si=cc2b552b6c984f7f" target="_blank" rel="noopener noreferrer" class="bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 px-4 py-2.5 rounded-xl flex items-center space-x-2 transition shadow-sm font-semibold" title="Spotify - Konsantre Podcast">
                        <i class="fa-brands fa-spotify text-base text-emerald-600"></i>
                        <span>Spotify</span>
                    </a>
                    <a href="https://podcasts.apple.com/tr/podcast/konsantre-podcast/id1629598808?l=tr" target="_blank" rel="noopener noreferrer" class="bg-purple-50 hover:bg-purple-100 text-purple-800 border border-purple-200 px-4 py-2.5 rounded-xl flex items-center space-x-2 transition shadow-sm font-semibold" title="Apple Podcasts - Konsantre Podcast">
                        <i class="fa-solid fa-podcast text-base text-purple-600"></i>
                        <span>Apple Podcasts</span>
                    </a>
                </div>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6" id="podcasts-container">
                {"".join(podcasts_html)}
            </div>

            <!-- Expand/Collapse Toggle for Podcasts -->
            <div id="toggle-podcasts-container" class="mt-8 flex justify-center">
                <button onclick="toggleShowAllPodcasts()" class="inline-flex items-center space-x-2 bg-white hover:bg-academic-50 text-academic-700 font-semibold px-6 py-3 rounded-xl border border-academic-200 shadow-sm transition transform hover:-translate-y-0.5 text-xs">
                    <span id="toggle-podcasts-text">{ui['toggle_podcasts_more']}</span>
                    <i id="toggle-podcasts-icon" class="fa-solid fa-chevron-down text-xs ml-1"></i>
                </button>
            </div>
        </div>
    </section>

    <!-- FOOTER -->
    <footer class="bg-academic-900 text-slate-400 py-12 border-t border-slate-800 text-xs">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col md:flex-row justify-between items-center gap-6">
            <div>
                <p class="font-serif text-white font-bold text-base">Dr. Caner ÖZYILDIRIM</p>
                <p class="text-slate-400 mt-1">{ui['footer_rights']}</p>
            </div>
            
            <div class="flex flex-wrap justify-center gap-5">
                <a href="#about" class="hover:text-white transition">{ui['nav_about']}</a>
                <a href="#education" class="hover:text-white transition">{ui['nav_education']}</a>
                <a href="#publications" class="hover:text-white transition">{ui['nav_publications']}</a>
                <a href="#projects" class="hover:text-white transition">{ui['nav_projects']}</a>
                <a href="#teaching" class="hover:text-white transition">{ui['nav_teaching']}</a>
                <a href="#articles" class="hover:text-white transition text-amber-400">{ui['nav_articles']}</a>
                <a href="#presentations" class="hover:text-white transition">{ui['nav_presentations']}</a>
                <a href="#tools" class="hover:text-white transition text-purple-400">{ui['nav_tools']}</a>
                <a href="#podcasts" class="hover:text-white transition text-emerald-400">{ui['nav_podcasts']}</a>
            </div>
        </div>
    </footer>

    <!-- BACK TO TOP FLOATING BUTTON -->
    <button id="back-to-top" onclick="scrollToTop()" class="fixed bottom-20 right-4 md:bottom-8 md:right-8 z-40 hidden bg-academic-900/90 hover:bg-academic-700 text-white w-10 h-10 md:w-11 md:h-11 rounded-full shadow-xl border border-white/20 flex items-center justify-center transition-all duration-300 transform hover:scale-105 active:scale-95" aria-label="Yukarı Çık">
        <i class="fa-solid fa-arrow-up text-sm"></i>
    </button>

    <!-- MOBILE BOTTOM STICKY NAVIGATION BAR (Mobile Only: md:hidden) -->
    <nav class="fixed bottom-0 left-0 right-0 z-50 bg-white/95 backdrop-blur-md border-t border-slate-200 py-1.5 px-2 flex justify-around items-center shadow-[0_-4px_20px_rgba(0,0,0,0.08)] md:hidden transition-all duration-300">
        <a href="#about" class="flex flex-col items-center justify-center text-slate-600 hover:text-academic-700 active:text-academic-700 py-1 px-1.5 text-center transition">
            <i class="fa-solid fa-user text-sm mb-0.5"></i>
            <span class="text-[10px] font-medium leading-none">{ui['nav_about']}</span>
        </a>
        <a href="#publications" class="flex flex-col items-center justify-center text-slate-600 hover:text-academic-700 active:text-academic-700 py-1 px-1.5 text-center transition">
            <i class="fa-solid fa-book-open text-sm mb-0.5"></i>
            <span class="text-[10px] font-medium leading-none">{ui['nav_publications']}</span>
        </a>
        <a href="#projects" class="flex flex-col items-center justify-center text-slate-600 hover:text-academic-700 active:text-academic-700 py-1 px-1.5 text-center transition">
            <i class="fa-solid fa-diagram-project text-sm mb-0.5"></i>
            <span class="text-[10px] font-medium leading-none">{ui['nav_projects']}</span>
        </a>
        <a href="#teaching" class="flex flex-col items-center justify-center text-slate-600 hover:text-academic-700 active:text-academic-700 py-1 px-1.5 text-center transition">
            <i class="fa-solid fa-graduation-cap text-sm mb-0.5"></i>
            <span class="text-[10px] font-medium leading-none">{ui['nav_teaching']}</span>
        </a>
        <a href="#podcasts" class="flex flex-col items-center justify-center text-slate-600 hover:text-academic-700 active:text-academic-700 py-1 px-1.5 text-center transition">
            <i class="fa-solid fa-microphone text-sm mb-0.5 text-emerald-600"></i>
            <span class="text-[10px] font-medium leading-none">{ui['nav_podcasts']}</span>
        </a>
        <button onclick="toggleMobileNavMenu()" class="flex flex-col items-center justify-center text-slate-600 hover:text-academic-700 active:text-academic-700 py-1 px-1.5 text-center transition">
            <i class="fa-solid fa-bars text-sm mb-0.5"></i>
            <span class="text-[10px] font-medium leading-none">{ui['nav_menu']}</span>
        </button>
    </nav>

    <!-- INTERACTIVE JAVASCRIPT LOGIC -->
    <script>
        // --- 1. Mobile Menu Toggle (Header & Bottom Bar) ---
        const mobileBtn = document.getElementById('mobile-menu-btn');
        const mobileMenu = document.getElementById('mobile-menu');
        const menuIcon = document.getElementById('menu-icon');
        const mobileLinks = document.querySelectorAll('.mobile-nav-link');
        
        function toggleMobileNavMenu() {{
            if (!mobileMenu) return;
            const isHidden = mobileMenu.classList.toggle('hidden');
            if (menuIcon) {{
                if (isHidden) {{
                    menuIcon.classList.remove('fa-xmark');
                    menuIcon.classList.add('fa-bars');
                }} else {{
                    menuIcon.classList.remove('fa-bars');
                    menuIcon.classList.add('fa-xmark');
                }}
            }}
            if (!isHidden) {{
                window.scrollTo({{ top: 0, behavior: 'smooth' }});
            }}
        }}

        if (mobileBtn) {{
            mobileBtn.addEventListener('click', toggleMobileNavMenu);
        }}

        mobileLinks.forEach(link => {{
            link.addEventListener('click', () => {{
                if (mobileMenu) {{
                    mobileMenu.classList.add('hidden');
                    if (menuIcon) {{
                        menuIcon.classList.remove('fa-xmark');
                        menuIcon.classList.add('fa-bars');
                    }}
                }}
            }});
        }});

        // --- Back to Top Logic ---
        const backToTopBtn = document.getElementById('back-to-top');
        window.addEventListener('scroll', () => {{
            if (window.scrollY > 400) {{
                if (backToTopBtn) backToTopBtn.classList.remove('hidden');
            }} else {{
                if (backToTopBtn) backToTopBtn.classList.add('hidden');
            }}
        }});

        function scrollToTop() {{
            window.scrollTo({{ top: 0, behavior: 'smooth' }});
        }}

        // --- 2. Publication Filtering & Top 5 Collapse/Expand Logic ---
        let showAllPubs = false;
        let activeFilter = 'all';

        const filterBtns = document.querySelectorAll('.pub-filter-btn');
        const pubItems = document.querySelectorAll('.pub-item');
        const toggleContainer = document.getElementById('toggle-pubs-container');

        function applyPubFilters() {{
            if (activeFilter === 'all') {{
                if (toggleContainer) toggleContainer.style.display = 'flex';
                pubItems.forEach((item, index) => {{
                    if (showAllPubs || index < 5) {{
                        item.style.display = 'block';
                    }} else {{
                        item.style.display = 'none';
                    }}
                }});
            }} else {{
                if (toggleContainer) toggleContainer.style.display = 'none';
                pubItems.forEach(item => {{
                    if (item.classList.contains(activeFilter)) {{
                        item.style.display = 'block';
                    }} else {{
                        item.style.display = 'none';
                    }}
                }});
            }}
        }}

        function toggleShowAllPubs() {{
            showAllPubs = !showAllPubs;
            const btnText = document.getElementById('toggle-pubs-text');
            const btnIcon = document.getElementById('toggle-pubs-icon');
            
            if (showAllPubs) {{
                btnText.innerText = "{ui['toggle_pubs_less']}";
                btnIcon.classList.remove('fa-chevron-down');
                btnIcon.classList.add('fa-chevron-up');
            }} else {{
                btnText.innerText = "{ui['toggle_pubs_more']}";
                btnIcon.classList.remove('fa-chevron-up');
                btnIcon.classList.add('fa-chevron-down');
                document.getElementById('publications').scrollIntoView({{ behavior: 'smooth' }});
            }}
            applyPubFilters();
        }}

        filterBtns.forEach(btn => {{
            btn.addEventListener('click', () => {{
                filterBtns.forEach(b => {{
                    b.classList.remove('active', 'bg-academic-700', 'text-white', 'shadow-sm');
                    b.classList.add('bg-slate-100', 'text-slate-700');
                }});
                
                btn.classList.add('active', 'bg-academic-700', 'text-white', 'shadow-sm');
                btn.classList.remove('bg-slate-100', 'text-slate-700');

                activeFilter = btn.getAttribute('data-filter');
                applyPubFilters();
            }});
        }});

        applyPubFilters();

        // --- 3. Podcast Top 3 Collapse/Expand Logic ---
        let showAllPodcasts = false;
        const podItems = document.querySelectorAll('.pod-item');
        const togglePodContainer = document.getElementById('toggle-podcasts-container');

        function toggleShowAllPodcasts() {{
            showAllPodcasts = !showAllPodcasts;
            const btnText = document.getElementById('toggle-podcasts-text');
            const btnIcon = document.getElementById('toggle-podcasts-icon');
            
            podItems.forEach((item, index) => {{
                if (showAllPodcasts || index < 3) {{
                    item.style.display = 'flex';
                }} else {{
                    item.style.display = 'none';
                }}
            }});

            if (showAllPodcasts) {{
                btnText.innerText = "{ui['toggle_podcasts_less']}";
                btnIcon.classList.remove('fa-chevron-down');
                btnIcon.classList.add('fa-chevron-up');
            }} else {{
                btnText.innerText = "{ui['toggle_podcasts_more']}";
                btnIcon.classList.remove('fa-chevron-up');
                btnIcon.classList.add('fa-chevron-down');
                document.getElementById('podcasts').scrollIntoView({{ behavior: 'smooth' }});
            }}
        }}

        // --- Articles Top 6 Collapse/Expand Logic ---
        let showAllArticles = false;
        const articleItems = document.querySelectorAll('.article-item');

        function toggleShowAllArticles() {{
            showAllArticles = !showAllArticles;
            const btnText = document.getElementById('toggle-articles-text');
            const btnIcon = document.getElementById('toggle-articles-icon');
            
            articleItems.forEach((item, index) => {{
                if (showAllArticles || index < 6) {{
                    item.style.display = 'flex';
                }} else {{
                    item.style.display = 'none';
                }}
            }});

            if (showAllArticles) {{
                btnText.innerText = "{ui['toggle_articles_less']}";
                btnIcon.classList.remove('fa-chevron-down');
                btnIcon.classList.add('fa-chevron-up');
            }} else {{
                btnText.innerText = "{ui['toggle_articles_more']}";
                btnIcon.classList.remove('fa-chevron-up');
                btnIcon.classList.add('fa-chevron-down');
                document.getElementById('articles').scrollIntoView({{ behavior: 'smooth' }});
            }}
        }}

        // --- 4. Toggle Abstract / Lay Summary ---
        function toggleAbstract(id) {{
            const element = document.getElementById(id);
            if (element) {{
                element.classList.toggle('hidden');
            }}
        }}

        // --- 5. Toggle Course Details Accordion ---
        function toggleCourseDetails(detailsId, iconId) {{
            const details = document.getElementById(detailsId);
            const icon = document.getElementById(iconId);
            if (details) {{
                const isHidden = details.classList.toggle('hidden');
                if (icon) {{
                    if (isHidden) {{
                        icon.classList.remove('rotate-180');
                    }} else {{
                        icon.classList.add('rotate-180');
                    }}
                }}
            }}
        }}

        // --- 6. Complete BibTeX Database ---
        const bibtexEntries = {bibtex_js_obj};

        function showToast(message) {{
            const toast = document.getElementById('toast');
            const msgEl = document.getElementById('toast-message');
            msgEl.innerText = message;
            toast.classList.remove('hidden');
            toast.classList.add('toast-active');
            
            setTimeout(() => {{
                toast.classList.remove('toast-active');
                toast.classList.add('hidden');
            }}, 3000);
        }}

        function copyBibtex(id) {{
            const text = bibtexEntries[id] || '';
            if (!text) return;
            
            if (navigator.clipboard && window.isSecureContext) {{
                navigator.clipboard.writeText(text).then(() => {{
                    showToast("{'BibTeX alıntısı panoya kopyalandı!' if is_tr else 'BibTeX citation copied to clipboard!'}");
                }}).catch(() => {{
                    fallbackCopy(text);
                }});
            }} else {{
                fallbackCopy(text);
            }}
        }}

        function fallbackCopy(text) {{
            const tempInput = document.createElement("textarea");
            tempInput.value = text;
            tempInput.style.position = "fixed";
            tempInput.style.left = "-9999px";
            document.body.appendChild(tempInput);
            tempInput.select();
            try {{
                document.execCommand("copy");
                showToast("{'BibTeX alıntısı panoya kopyalandı!' if is_tr else 'BibTeX citation copied to clipboard!'}");
            }} catch (err) {{
                alert("BibTeX:\\n\\n" + text);
            }}
            document.body.removeChild(tempInput);
        }}
    </script>
</body>
</html>"""
    return html


def render_markdown_body(text):
    if not text:
        return ""
    lines = text.strip().splitlines()
    html = []
    in_ul = False
    in_ol = False
    
    for l in lines:
        ls = l.strip()
        if ls.startswith("## "):
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            html.append(f'<h2 class="text-xl font-bold font-serif text-academic-900 mt-8 mb-4 border-b border-slate-200 pb-2">{ls[3:]}</h2>')
        elif ls.startswith("### "):
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            html.append(f'<h3 class="text-lg font-bold text-slate-900 mt-6 mb-2">{ls[4:]}</h3>')
        elif ls.startswith("- "):
            if not in_ul:
                html.append('<ul class="list-disc list-inside space-y-2 text-sm text-slate-700 my-3 leading-relaxed">')
                in_ul = True
            c = ls[2:]
            c = re.sub(r'\*\*(.*?)\*\*', r'<strong class="text-slate-900">\1</strong>', c)
            c = re.sub(r'\*(.*?)\*', r'<em>\1</em>', c)
            c = re.sub(r'\[(.*?)\]\((.*?)\)', r'<a href="\2" target="_blank" rel="noopener noreferrer" class="text-academic-700 font-semibold underline hover:text-academic-900">\1</a>', c)
            html.append(f'  <li>{c}</li>')
        elif re.match(r'^\d+\.\s', ls):
            if not in_ol:
                html.append('<ol class="list-decimal list-inside space-y-2 text-sm text-slate-700 my-3 leading-relaxed">')
                in_ol = True
            c = re.sub(r'^\d+\.\s', '', ls)
            c = re.sub(r'\*(.*?)\*', r'<em>\1</em>', c)
            c = re.sub(r'\*\*(.*?)\*\*', r'<strong class="text-slate-900">\1</strong>', c)
            c = re.sub(r'\[(.*?)\]\((.*?)\)', r'<a href="\2" target="_blank" rel="noopener noreferrer" class="text-academic-700 font-semibold underline hover:text-academic-900">\1</a>', c)
            html.append(f'  <li>{c}</li>')
        elif ls:
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            c = re.sub(r'\*\*(.*?)\*\*', r'<strong class="text-slate-900">\1</strong>', ls)
            c = re.sub(r'\[(.*?)\]\((.*?)\)', r'<a href="\2" target="_blank" rel="noopener noreferrer" class="text-academic-700 font-semibold underline hover:text-academic-900">\1</a>', c)
            html.append(f'<p class="text-sm text-slate-700 my-3 leading-relaxed">{c}</p>')
        else:
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            
    if in_ul: html.append("</ul>")
    if in_ol: html.append("</ol>")
    return "\n".join(html)

def format_page_title(title, suffix="Dr. Caner Özyıldırım", max_len=75):
    full = f"{title} | {suffix}"
    if len(full) <= max_len:
        return full
    sep = f" | {suffix}"
    avail = max_len - len(sep) - 3
    if avail >= 20:
        trimmed = title[:avail].rsplit(" ", 1)[0].rstrip(" ,;:-")
        if not trimmed:
            trimmed = title[:avail].rstrip()
        return f"{trimmed}...{sep}"
    return f"{title[:max_len - 3].rstrip()}..."

def generate_single_course_html(course, lang="tr"):
    is_tr = (lang == "tr")
    title = course.get("title", "Ders")
    badge = course.get("badge", "Lisans Modülü" if is_tr else "Undergraduate")
    semester = course.get("semester", "")
    badge_str = f"{badge} ({semester})" if semester else badge
    icon = course.get("icon", "fa-graduation-cap")
    summary = course.get("summary", "")
    topics = course.get("topics", "")
    notebooklm = course.get("notebooklm_url", "")
    syllabus = course.get("syllabus_url", "")
    body_md = course.get("body", "")
    body_html = render_markdown_body(body_md)
    
    asset_prefix = "../" if is_tr else "../../"
    home_url = "../" if is_tr else "../../en/"
    
    notebook_box = f"""
        <div class="p-5 bg-purple-50 rounded-xl border border-purple-200 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
            <div>
                <h3 class="font-bold text-purple-900 text-sm flex items-center">
                    <i class="fa-solid fa-robot mr-2 text-purple-700"></i> {"Bu dersin bir dijital not defteri var!" if is_tr else "This course has an interactive AI digital notebook!"}
                </h3>
                <p class="text-xs text-purple-800 mt-1 leading-relaxed">
                    {"Google NotebookLM tabanlı bu interaktif not defteri ile ders kaynaklarını ve bilimsel literatürü yapay zeka ile doğrudan sorgulayabilir, soru sorabilir ve sesli özetler dinleyebilirsiniz." if is_tr else "Query course literature interactively, ask questions, and listen to audio overviews powered by Google NotebookLM."}
                </p>
            </div>
            <a href="{notebooklm}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center space-x-2 px-4 py-2.5 bg-purple-600 hover:bg-purple-700 text-white text-xs font-bold rounded-lg transition shadow-sm whitespace-nowrap">
                <span>{"NotebookLM'i Aç" if is_tr else "Open NotebookLM"}</span>
                <i class="fa-solid fa-arrow-up-right-from-square"></i>
            </a>
        </div>""" if notebooklm else ""

    slides_url = course.get("slides_url", "")
    if slides_url and not slides_url.startswith("http"):
        clean_slides = slides_url.lstrip("./")
        slides_url = f"{asset_prefix}{clean_slides}"
    slides_title = course.get("slides_title", "")
    slides_badge = course.get("slides_badge", "")
    slides_box = f"""
        <div class="p-5 bg-amber-50/80 rounded-xl border border-amber-300 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
            <div>
                <h3 class="font-bold text-amber-950 text-sm flex items-center">
                    <i class="fa-solid fa-chalkboard-user mr-2 text-amber-700"></i> {slides_title if slides_title else ("Bu dersin interaktif web sunumu var!" if is_tr else "This course has an interactive web presentation!")}
                </h3>
                <p class="text-xs text-amber-800 mt-1 leading-relaxed">
                    {slides_badge if slides_badge else ("İlk 10 slaytı açık önizleme olarak inceleyebilir; devamındaki kilitli modüllere ders şifrenizle erişebilirsiniz." if is_tr else "Explore the first 10 slides as a public preview; unlock subsequent modules with your course passcode.")}
                </p>
            </div>
            <a href="{slides_url}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center space-x-2 px-4 py-2.5 bg-gradient-to-r from-amber-700 to-amber-800 hover:from-amber-800 hover:to-amber-900 text-white text-xs font-bold rounded-lg transition shadow-sm whitespace-nowrap">
                <span>{"Sunumu Canlı İzle (HTML)" if is_tr else "View Live Slides (HTML)"}</span>
                <i class="fa-solid fa-play text-[10px]"></i>
            </a>
        </div>""" if slides_url else ""
        
    syllabus_btn = f"""
        <a href="{asset_prefix}{syllabus}" target="_blank" class="inline-flex items-center space-x-2 px-4 py-2 bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold rounded-lg transition shadow-sm">
            <i class="fa-solid fa-file-pdf"></i>
            <span>{'Ders İzlencesi (PDF İndir)' if is_tr else 'Download Syllabus (PDF)'}</span>
        </a>""" if syllabus else ""

    COURSE_PAIRS = {
        "01-bilgisayar-ve-yapay-zeka.html": "01-computer-and-ai-applications.html",
        "02-beslenmenin-psikososyal-boyutlari.html": "02-psychosocial-aspects-of-nutrition.html",
        "03-beslenme-ve-medya.html": "03-nutrition-and-media.html",
        "04-diyet-ilkeleri-ve-populer-diyetler.html": "04-dietary-principles-and-popular-diets.html",
        "05-immun-sistem-ve-immunonutrisyon.html": "05-immune-system-and-immunonutrition.html",
        "06-yetiskin-hastaliklarinda-diyet-tedavisi.html": "06-medical-nutrition-therapy.html",
        "07-enteral-ve-parenteral-beslenme.html": "07-enteral-and-parenteral-nutrition.html",
    }
    EN_TO_TR_COURSE = {v: k for k, v in COURSE_PAIRS.items()}

    course_slug = course.get('_filename', 'course.md').replace('.md', '.html')
    if is_tr:
        tr_slug = course_slug
        en_slug = COURSE_PAIRS.get(course_slug, course_slug)
        switch_course_url = f"../en/courses/{en_slug}"
    else:
        en_slug = course_slug
        tr_slug = EN_TO_TR_COURSE.get(course_slug, course_slug)
        switch_course_url = f"../../dersler/{tr_slug}"

    course_url = f"https://canerozy.com/dersler/{tr_slug}" if is_tr else f"https://canerozy.com/en/courses/{en_slug}"
    tr_url = f"https://canerozy.com/dersler/{tr_slug}"
    en_url = f"https://canerozy.com/en/courses/{en_slug}"
    course_desc = summary if summary else f"{title} - Dr. Caner Özyıldırım"
    page_title = format_page_title(title, suffix="Dr. Caner Özyıldırım", max_len=75)

    html = f"""<!DOCTYPE html>
<html lang="{'tr' if is_tr else 'en'}" class="scroll-smooth">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{page_title}</title>
    <meta name="description" content="{course_desc}">
    <link rel="canonical" href="{course_url}">
    <link rel="alternate" hreflang="tr" href="{tr_url}">
    <link rel="alternate" hreflang="en" href="{en_url}">
    <link rel="alternate" hreflang="x-default" href="{tr_url}">
    <link rel="alternate" type="application/rss+xml" title="{'Dr. Caner Özyıldırım — Bilimsel Yazılar' if is_tr else 'Dr. Caner Özyıldırım — Scientific Articles'}" href="{'https://canerozy.com/yazilar/feed.xml' if is_tr else 'https://canerozy.com/en/articles/feed.xml'}">
    <meta property="og:type" content="article">
    <meta property="og:site_name" content="Dr. Caner Özyıldırım">
    <meta property="og:title" content="{page_title}">
    <meta property="og:description" content="{course_desc}">
    <meta property="og:url" content="{course_url}">
    <meta property="og:image" content="https://canerozy.com/assets/images/profil.jpg">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{page_title}">
    <meta name="twitter:description" content="{course_desc}">
    <meta name="twitter:image" content="https://canerozy.com/assets/images/profil.jpg">

    <!-- Course Schema.org JSON-LD & BreadcrumbList -->
    <script type="application/ld+json">
    {{
      "@context": "https://schema.org",
      "@graph": [
        {{
          "@type": "Course",
          "@id": "{course_url}#course",
          "name": "{title}",
          "description": "{course_desc}",
          "inLanguage": "{'tr' if is_tr else 'en'}",
          "provider": {{
            "@type": "EducationalOrganization",
            "name": "Akdeniz Üniversitesi",
            "url": "https://www.akdeniz.edu.tr"
          }},
          "instructor": {{
            "@type": "Person",
            "@id": "https://canerozy.com/#person",
            "name": "Dr. Caner Özyıldırım",
            "honorificPrefix": "Dr.",
            "jobTitle": "{'Beslenme ve Diyetetik Akademisyeni' if is_tr else 'Nutrition & Dietetics Academic'}",
            "url": "https://canerozy.com/"
          }}
        }},
        {{
          "@type": "BreadcrumbList",
          "itemListElement": [
            {{
              "@type": "ListItem",
              "position": 1,
              "name": "{'Ana Sayfa' if is_tr else 'Home'}",
              "item": "{'https://canerozy.com/' if is_tr else 'https://canerozy.com/en/'}"
            }},
            {{
              "@type": "ListItem",
              "position": 2,
              "name": "{'Dersler' if is_tr else 'Courses'}",
              "item": "{'https://canerozy.com/#teaching' if is_tr else 'https://canerozy.com/en/#teaching'}"
            }},
            {{
              "@type": "ListItem",
              "position": 3,
              "name": "{title}",
              "item": "{course_url}"
            }}
          ]
        }}
      ]
    }}
    </script>
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@500;700&family=Inter:wght@300;400;500;600;700&family=Merriweather:ital,wght@0,300;0,400;0,700;1,300&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
    <script>
        tailwind.config = {{
            theme: {{
                extend: {{
                    colors: {{
                        academic: {{ 50: '#f4f6f8', 100: '#e5eaf0', 700: '#1b365d', 800: '#132744', 900: '#0b172a' }},
                        accent: '#8b263e',
                        warmBg: '#fcfbf9'
                    }},
                    fontFamily: {{
                        sans: ['Inter', 'sans-serif'],
                        serif: ['Merriweather', 'serif'],
                        display: ['Cinzel', 'serif'],
                        mono: ['JetBrains Mono', 'monospace']
                    }}
                }}
            }}
        }}
    </script>
</head>
<body class="bg-warmBg text-slate-800 font-sans antialiased min-h-screen flex flex-col justify-between">
    
    <!-- Top Navigation Bar -->
    <header class="bg-white/90 backdrop-blur border-b border-slate-200 sticky top-0 z-40">
        <div class="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
            <a href="{home_url}#teaching" class="inline-flex items-center space-x-2 text-academic-700 hover:text-academic-900 font-semibold text-sm transition">
                <i class="fa-solid fa-arrow-left"></i>
                <span>{'← Dersler Listesine Dön' if is_tr else '← Back to Courses'}</span>
            </a>
            <div class="flex items-center space-x-3">
                <a href="{home_url}" class="hidden sm:inline text-xs font-semibold text-slate-600 hover:text-academic-700 transition">{'Ana Sayfa' if is_tr else 'Home'}</a>
                <a href="{switch_course_url}" class="bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-bold px-2.5 py-1 rounded-md border border-slate-300 transition" title="{'Switch to English' if is_tr else 'Türkçe versiyona geç'}">
                    <i class="fa-solid fa-globe mr-1 text-slate-500"></i>
                    <span>{'EN' if is_tr else 'TR'}</span>
                </a>
                <span class="text-xs font-bold text-academic-700 bg-academic-50 px-2.5 py-1 rounded">{badge_str}</span>
            </div>
        </div>
    </header>

    <!-- Main Course Content -->
    <main class="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-10 flex-grow">
        
        <!-- Visible Breadcrumb -->
        <nav class="flex items-center space-x-2 text-xs text-slate-500 mb-6" aria-label="Breadcrumb">
            <a href="{home_url}" class="hover:text-academic-700 transition">{'Ana Sayfa' if is_tr else 'Home'}</a>
            <span>/</span>
            <a href="{home_url}#teaching" class="hover:text-academic-700 transition">{'Dersler' if is_tr else 'Courses'}</a>
            <span>/</span>
            <span class="text-slate-800 font-medium truncate max-w-[200px] sm:max-w-md">{title}</span>
        </nav>
        
        <!-- Header / Title -->
        <div class="mb-8">
            <div class="flex items-center space-x-3 mb-3">
                <span class="text-xs font-bold text-academic-700 bg-academic-100 px-3 py-1 rounded-full">{badge_str}</span>
                <i class="fa-solid {icon} text-academic-700 text-xl"></i>
            </div>
            <h1 class="text-3xl sm:text-4xl font-serif font-bold text-academic-900 leading-tight">{title}</h1>
            <p class="text-xs text-slate-500 mt-2">{'Akdeniz Üniversitesi Sağlık Bilimleri Fakültesi • Beslenme ve Diyetetik Bölümü' if is_tr else 'Akdeniz University Faculty of Health Sciences • Department of Nutrition and Dietetics'}</p>
        </div>

        <!-- Unified Single Card Container -->
        <div class="bg-white rounded-2xl border border-slate-200 p-6 md:p-8 shadow-sm space-y-6">
            
            <!-- 1. Dersin Amacı, Vizyonu & Temel Konular -->
            <div>
                <h2 class="text-xs font-bold text-accent uppercase tracking-widest mb-3 flex items-center">
                    <i class="fa-solid fa-compass mr-2 text-accent"></i> {'Dersin Amacı ve Vizyonu' if is_tr else 'Course Purpose & Vision'}
                </h2>
                <p class="text-base text-slate-800 leading-relaxed font-serif mb-4">{summary}</p>
                {f'<div class="bg-slate-50 border border-slate-200 rounded-xl p-4 text-xs text-slate-700 leading-relaxed"><strong class="text-slate-900">🎯 {"İşlenen Temel Konular:" if is_tr else "Core Topics Covered:"}</strong> {topics}</div>' if topics else ''}
            </div>

            <!-- 2. Mor Renkli Dijital Not Defteri Kutusu (Varsa) -->
            {notebook_box}

            <!-- 2.1 İnteraktif Web Sunumu Kutusu (Varsa) -->
            {slides_box}

            <!-- 3. Bu Dersi Nasıl İşliyoruz? & Sınıf İçi Deneyim -->
            {f'<div class="pt-6 border-t border-slate-100">' + body_html + '</div>' if body_html else ''}

            <!-- 4. Alt Kısım: Ders İzlencesi (PDF) Butonu (Varsa) -->
            {f'<div class="pt-4 border-t border-slate-100 flex items-center justify-between">{syllabus_btn}</div>' if syllabus else ''}
            
        </div>

        <!-- Bottom Back Button -->
        <div class="mt-8 flex justify-between items-center text-xs">
            <a href="{home_url}#teaching" class="inline-flex items-center space-x-2 text-academic-700 hover:text-academic-900 font-semibold transition">
                <i class="fa-solid fa-arrow-left"></i>
                <span>{'← Tüm Derslerime Göz At' if is_tr else '← View All Courses'}</span>
            </a>
            <span class="text-slate-400">Dr. Caner ÖZYILDIRIM</span>
        </div>
    </main>

    <!-- Footer -->
    <footer class="bg-academic-900 text-slate-400 py-8 border-t border-academic-800 text-center text-xs mt-12">
        <div class="max-w-4xl mx-auto px-4">
            <p>© 2026 Dr. Caner ÖZYILDIRIM. {'Bütün Hakları Saklıdır.' if is_tr else 'All Rights Reserved.'}</p>
        </div>
    </footer>

</body>
</html>"""
    return html

def render_article_markdown_body(text, asset_prefix="../"):
    if not text:
        return ""
    lines = text.strip().splitlines()
    html = []
    in_ul = False
    in_ol = False
    in_table = False
    table_rows = []
    in_callout = False
    callout_type = "note"
    callout_title = ""
    callout_lines = []

    def format_inline(s):
        s = re.sub(r"\*\*(.*?)\*\*", r'<strong class="text-slate-900 font-semibold">\1</strong>', s)
        s = re.sub(r"(?<!\*)\*(?!\*)([^*]+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", s)
        s = re.sub(r"_(.*?)_", r"<em>\1</em>", s)
        s = re.sub(r"\[(.*?)\]\((.*?)\)", r'<a href="\2" class="text-academic-700 font-medium underline hover:text-academic-900">\1</a>', s)
        return s

    def flush_table():
        nonlocal in_table, table_rows
        if not in_table or not table_rows:
            in_table = False
            table_rows = []
            return ""
        parsed = []
        for row in table_rows:
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            parsed.append(cells)
        header = parsed[0]
        body_start = 1
        if len(parsed) > 1 and all(re.match(r"^:?-{2,}:?$", c) for c in parsed[1]):
            body_start = 2
        th_html = "".join(f'<th class="px-4 py-3 text-left text-xs font-bold uppercase tracking-wider text-academic-900 bg-slate-100 border-b border-slate-200">{format_inline(c)}</th>' for c in header)
        tr_html = []
        for idx, r in enumerate(parsed[body_start:]):
            bg = "bg-white" if idx % 2 == 0 else "bg-slate-50/70"
            tds = "".join(f'<td class="px-4 py-3 text-sm text-slate-700 border-b border-slate-100 align-top leading-relaxed">{format_inline(c)}</td>' for c in r)
            tr_html.append(f'<tr class="{bg} hover:bg-amber-50/40 transition">{tds}</tr>')
        in_table = False
        table_rows = []
        return f'<div class="my-6 overflow-x-auto rounded-xl border border-slate-200 shadow-xs"><table class="w-full border-collapse text-left font-sans"><thead><tr>{th_html}</tr></thead><tbody>{"".join(tr_html)}</tbody></table></div>'

    def flush_callout():
        nonlocal in_callout, callout_lines, callout_type, callout_title
        if not in_callout:
            return ""
        content = "<br>".join(format_inline(cl) for cl in callout_lines)
        
        border_color = "border-amber-500 bg-amber-50/70 text-amber-950"
        icon = "fa-triangle-exclamation text-amber-600"
        if callout_type in ["tip", "success"]:
            border_color = "border-emerald-500 bg-emerald-50/70 text-emerald-950"
            icon = "fa-lightbulb text-emerald-600"
        elif callout_type in ["note", "info"]:
            border_color = "border-academic-700 bg-academic-50/70 text-academic-950"
            icon = "fa-circle-info text-academic-700"

        res = f"""<div class="my-6 p-4 rounded-xl border-l-4 {border_color} text-sm leading-relaxed shadow-xs">
            <div class="font-bold mb-1.5 flex items-center space-x-2">
                <i class="fa-solid {icon}"></i>
                <span>{callout_title}</span>
            </div>
            <div class="opacity-95">{content}</div>
        </div>"""
        in_callout = False
        callout_lines = []
        return res

    for l in lines:
        ls = l.strip()

        # Markdown Tables: | col1 | col2 |
        if ls.startswith("|") and ls.endswith("|") and ls.count("|") >= 2:
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            if in_callout: html.append(flush_callout())
            in_table = True
            table_rows.append(ls)
            continue
        elif in_table:
            html.append(flush_table())

        # Obsidian Callouts: > [!warning] Title
        if ls.startswith("> [!"):
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            m = re.match(r"> \[!([a-zA-Z0-9_-]+)\]\s*(.*)", ls)
            if m:
                if in_callout: html.append(flush_callout())
                in_callout = True
                callout_type = m.group(1).lower()
                callout_title = m.group(2).strip() or callout_type.capitalize()
                continue
        elif in_callout:
            if ls.startswith(">"):
                callout_lines.append(ls.lstrip(">").strip())
                continue
            else:
                html.append(flush_callout())

        if ls.startswith("# "):
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            html.append(f'<h1 class="text-2xl sm:text-3xl font-bold font-serif text-academic-900 mt-10 mb-4 pb-2 border-b border-slate-200">{ls[2:]}</h1>')
        elif ls.startswith("## "):
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            html.append(f'<h2 class="text-xl sm:text-2xl font-bold font-serif text-academic-900 mt-10 mb-4 pb-2 border-b border-slate-200">{ls[3:]}</h2>')
        elif ls.startswith("### "):
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            html.append(f'<h3 class="text-lg sm:text-xl font-bold font-serif text-slate-900 mt-8 mb-3">{ls[4:]}</h3>')
        elif ls == "---":
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            html.append('<hr class="my-8 border-slate-200">')
        elif ls.startswith("> "):
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            c = format_inline(ls[2:])
            html.append(f'<blockquote class="border-l-4 border-slate-300 pl-4 py-1.5 my-4 italic text-slate-700 font-serif">{c}</blockquote>')
        elif ls.startswith("- ") or ls.startswith("* "):
            if in_ol: html.append("</ol>"); in_ol = False
            if not in_ul:
                html.append('<ul class="list-disc list-inside space-y-2 text-base text-slate-700 my-4 leading-relaxed font-sans pl-2">')
                in_ul = True
            c = format_inline(ls[2:])
            html.append(f"  <li>{c}</li>")
        elif re.match(r"^\d+\.\s+[A-ZÇĞİÖŞÜ]", ls) and len(ls) < 130 and not in_ol:
            if in_ul: html.append("</ul>"); in_ul = False
            html.append(f'<h2 class="text-xl sm:text-2xl font-bold font-serif text-academic-900 mt-10 mb-4 pb-2 border-b border-slate-200">{ls}</h2>')
        elif re.match(r"^\d+\.\s", ls):
            if in_ul: html.append("</ul>"); in_ul = False
            if not in_ol:
                html.append('<ol class="list-decimal list-inside space-y-2 text-base text-slate-700 my-4 leading-relaxed font-sans pl-2">')
                in_ol = True
            c = format_inline(re.sub(r"^\d+\.\s", "", ls))
            html.append(f"  <li>{c}</li>")
        elif re.match(r"^!\[(.*?)\]\((.*?)\)$", ls):
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            m = re.match(r"^!\[(.*?)\]\((.*?)\)$", ls)
            alt = m.group(1)
            src = m.group(2)
            clean_src = src.lstrip("/")
            final_src = f"{asset_prefix}{clean_src}" if not src.startswith("http") else src
            caption_html = f'<figcaption class="text-center text-xs text-slate-500 mt-2.5 italic font-sans">{alt}</figcaption>' if alt else ''
            html.append(f'<figure class="my-8 rounded-2xl overflow-hidden border border-slate-200 shadow-sm bg-white p-2 sm:p-4 text-center"><img src="{final_src}" alt="{alt}" width="800" height="450" loading="lazy" class="w-full max-w-2xl h-auto rounded-xl mx-auto shadow-xs">{caption_html}</figure>')
        elif ls:
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False
            c = format_inline(ls)
            html.append(f'<p class="text-base sm:text-lg text-slate-800 my-4 leading-relaxed font-sans">{c}</p>')
        else:
            if in_ul: html.append("</ul>"); in_ul = False
            if in_ol: html.append("</ol>"); in_ol = False

    if in_ul: html.append("</ul>")
    if in_ol: html.append("</ol>")
    if in_table: html.append(flush_table())
    if in_callout: html.append(flush_callout())
    return "\n".join(html)

def generate_rss_feed(articles, lang="tr"):
    import email.utils
    from datetime import datetime
    
    is_tr = (lang == "tr")
    feed_title = "Dr. Caner Özyıldırım — Bilimsel Yazılar" if is_tr else "Dr. Caner Özyıldırım — Scientific Articles"
    site_url = "https://canerozy.com/yazilar/" if is_tr else "https://canerozy.com/en/articles/"
    feed_url = "https://canerozy.com/yazilar/feed.xml" if is_tr else "https://canerozy.com/en/articles/feed.xml"
    desc = "Beslenme örüntüleri, obezite etiyolojisi ve klinik metabolizma üzerine kanıta dayalı bilimsel analizler." if is_tr else "Evidence-based scientific essays and clinical reviews on metabolism, obesity etiology, and nutrition."
    
    now_rfc = email.utils.format_datetime(datetime.now())
    
    items_xml = []
    for art in articles:
        if not art.get("is_local"):
            continue
        slug = art.get("slug")
        art_title = art.get("title", "")
        art_desc = art.get("summary", "")
        date_str = art.get("date", "")
        if date_str:
            try:
                dt = datetime.strptime(date_str, "%Y-%m-%d")
                pub_date = email.utils.format_datetime(dt)
            except Exception:
                pub_date = now_rfc
        else:
            pub_date = now_rfc
            
        link = f"https://canerozy.com/yazilar/{slug}.html" if is_tr else f"https://canerozy.com/en/articles/{slug}.html"
        
        safe_title = art_title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        safe_desc = art_desc.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        
        items_xml.append(f"""    <item>
      <title>{safe_title}</title>
      <link>{link}</link>
      <guid isPermaLink="true">{link}</guid>
      <pubDate>{pub_date}</pubDate>
      <description>{safe_desc}</description>
    </item>""")
    
    items_str = "\n".join(items_xml)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{feed_title}</title>
    <link>{site_url}</link>
    <description>{desc}</description>
    <language>{'tr-TR' if is_tr else 'en-US'}</language>
    <lastBuildDate>{now_rfc}</lastBuildDate>
    <atom:link href="{feed_url}" rel="self" type="application/rss+xml"/>
{items_str}
  </channel>
</rss>
"""

def generate_articles_list_html(articles, lang="tr"):
    is_tr = (lang == "tr")
    page_title = "Bilimsel Yazılar ve Analizler | Dr. Caner Özyıldırım" if is_tr else "Scientific Articles & Essays | Dr. Caner Özyıldırım"
    meta_desc = "Beslenme örüntüleri, obezite farmakoterapisi, GLP-1 inkretinleri ve klinik metabolizma üzerine kanıta dayalı bilimsel makaleler ve analizler." if is_tr else "Evidence-based scientific reviews on metabolism, incretin pharmacotherapy (GLP-1), obesity etiology, and clinical nutrition by Dr. Caner Özyıldırım."
    
    canonical_url = "https://canerozy.com/yazilar/" if is_tr else "https://canerozy.com/en/articles/"
    tr_url = "https://canerozy.com/yazilar/"
    en_url = "https://canerozy.com/en/articles/"
    rss_url = "https://canerozy.com/yazilar/feed.xml" if is_tr else "https://canerozy.com/en/articles/feed.xml"
    rss_title = "Dr. Caner Özyıldırım — Bilimsel Yazılar (RSS)" if is_tr else "Dr. Caner Özyıldırım — Scientific Articles (RSS)"
    
    home_url = "../" if is_tr else "../../en/"
    asset_prefix = "../" if is_tr else "../../"
    switch_lang_url = "../en/articles/" if is_tr else "../../yazilar/"
    switch_lang_label = "EN" if is_tr else "TR"
    
    local_articles = [a for a in articles if a.get("is_local")]
    
    # Generate JSON-LD ItemList
    item_list_elements = []
    for idx, a in enumerate(local_articles, 1):
        slug = a.get("slug")
        art_url = f"https://canerozy.com/yazilar/{slug}.html" if is_tr else f"https://canerozy.com/en/articles/{slug}.html"
        item_list_elements.append({
            "@type": "ListItem",
            "position": idx,
            "url": art_url,
            "name": a.get("title", "")
        })
        
    schema_graph = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "@id": f"{canonical_url}#collection",
                "url": canonical_url,
                "name": page_title,
                "description": meta_desc,
                "isPartOf": { "@id": "https://canerozy.com/#website" },
                "about": { "@id": "https://canerozy.com/#person" }
            },
            {
                "@type": "ItemList",
                "itemListElement": item_list_elements
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": "Ana Sayfa" if is_tr else "Home",
                        "item": "https://canerozy.com/" if is_tr else "https://canerozy.com/en/"
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": "Yazılar" if is_tr else "Articles",
                        "item": canonical_url
                    }
                ]
            }
        ]
    }
    schema_json = json.dumps(schema_graph, ensure_ascii=False, indent=2)

    # Article cards HTML
    cards_html = []
    for a in local_articles:
        slug = a.get("slug")
        title = a.get("title", "")
        date_str = a.get("date", "")
        summary = a.get("summary", "")
        read_time = a.get("read_time", "6 dk" if is_tr else "6 min")
        badge = a.get("badge", "Bilimsel Analiz" if is_tr else "Scientific Review")
        cover_image = a.get("cover_image", a.get("image_url", ""))
        
        # Category assignment for interactive filtering
        tags = a.get("tags", [])
        if isinstance(tags, str):
            try: tags = json.loads(tags)
            except Exception: tags = [tags]
        tags_str = " ".join([str(t).lower() for t in tags])
        slug_lower = slug.lower()
        
        category = "general"
        if "glp-1" in slug_lower or "glp-1" in tags_str or "retatrutide" in tags_str:
            category = "glp1"
        elif "aclik" in slug_lower or "fasting" in slug_lower or "aralıklı" in tags_str:
            category = "fasting"
        elif "karaciger" in slug_lower or "cancer" in slug_lower or "liver" in tags_str:
            category = "liver"
        elif "uyku" in slug_lower or "sleep" in slug_lower:
            category = "sleep"
            
        art_href = f"{slug}.html"
        
        if cover_image:
            if cover_image.startswith("http"):
                cover_src = cover_image
                webp_source = ""
            else:
                clean_path = cover_image.lstrip("/")
                cover_src = f"{asset_prefix}{clean_path}"
                webp_source = f'<source srcset="{asset_prefix}{os.path.splitext(clean_path)[0]}.webp" type="image/webp">'
            img_html = f"""
                <a href="{art_href}" class="block h-48 w-full overflow-hidden bg-slate-100 relative">
                    <picture>
                        {webp_source}
                        <img src="{cover_src}" alt="{title}" loading="lazy" decoding="async" width="600" height="340" class="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500">
                    </picture>
                    <span class="absolute top-3 left-3 text-[11px] font-bold bg-white/95 backdrop-blur-md text-amber-900 border border-amber-200/80 px-2.5 py-0.5 rounded-full shadow-sm">{badge}</span>
                </a>"""
        else:
            img_html = f"""
                <div class="h-28 w-full bg-gradient-to-r from-academic-700 to-academic-900 flex items-center px-6">
                    <span class="text-xs font-bold text-amber-300 uppercase tracking-wider">{badge}</span>
                </div>"""

        tags_pills = " ".join([f'<span class="text-[11px] font-medium bg-slate-100 text-slate-600 px-2 py-0.5 rounded">#{t}</span>' for t in tags[:3]])

        card = f"""
            <article class="article-card bg-white rounded-2xl border border-slate-200 overflow-hidden flex flex-col justify-between hover:shadow-xl hover:border-amber-400/80 transition-all duration-300 group" data-category="{category}">
                <div>
                    {img_html}
                    <div class="p-6">
                        <div class="text-xs text-slate-400 font-mono mb-2.5 flex items-center justify-between">
                            <span class="flex items-center"><i class="fa-regular fa-calendar mr-1.5 text-slate-400"></i>{date_str}</span>
                            <span class="flex items-center text-amber-700 font-medium"><i class="fa-regular fa-clock mr-1 text-amber-600"></i>{read_time}</span>
                        </div>
                        <h2 class="font-serif font-bold text-lg text-academic-900 group-hover:text-amber-700 transition leading-snug">
                            <a href="{art_href}" class="block">
                                {title}
                            </a>
                        </h2>
                        <p class="text-xs text-slate-600 mt-2.5 leading-relaxed line-clamp-3">
                            {summary}
                        </p>
                    </div>
                </div>
                <div class="px-6 pb-5 pt-3 border-t border-slate-100 flex flex-col gap-3">
                    <div class="flex flex-wrap gap-1.5">
                        {tags_pills}
                    </div>
                    <div class="flex items-center justify-between pt-1">
                        <a href="{art_href}" class="inline-flex items-center space-x-1.5 text-academic-700 hover:text-amber-700 font-bold text-xs transition">
                            <span>{"Devamını Oku" if is_tr else "Read Article"}</span>
                            <i class="fa-solid fa-arrow-right text-[10px]"></i>
                        </a>
                        <span class="text-[11px] text-slate-400">Dr. Caner ÖZYILDIRIM</span>
                    </div>
                </div>
            </article>"""
        cards_html.append(card)

    all_cards_str = "\n".join(cards_html)
    
    ui_texts = {
        "home": "Ana Sayfa" if is_tr else "Home",
        "articles": "Yazılar" if is_tr else "Articles",
        "hero_title": "Bilimsel Analizler & Yazılar" if is_tr else "Scientific Reviews & Essays",
        "hero_desc": "Metabolizma, GLP-1 inkretinleri, obezite farmakoterapisi, aralıklı açlık ve kanıta dayalı klinik beslenme üzerine bağımsız değerlendirmeler." if is_tr else "In-depth, evidence-based reviews on incretin therapies (GLP-1), intermittent fasting, obesity pharmacotherapy, and clinical metabolism.",
        "filter_all": "Tümü" if is_tr else "All",
        "filter_glp1": "GLP-1 & İnkretinler" if is_tr else "GLP-1 & Incretins",
        "filter_fasting": "Aralıklı Açlık" if is_tr else "Intermittent Fasting",
        "filter_liver": "Karaciğer & Kanser" if is_tr else "Liver & Oncology",
        "filter_sleep": "Uyku & Metabolizma" if is_tr else "Sleep & Metabolism",
        "rss_btn": "RSS Akışı" if is_tr else "RSS Feed",
        "substack_btn": "Substack Bülteni" if is_tr else "Substack Newsletter",
        "footer_rights": "Bütün Hakları Saklıdır." if is_tr else "All Rights Reserved."
    }

    html = f"""<!DOCTYPE html>
<html lang="{'tr' if is_tr else 'en'}" class="scroll-smooth">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{page_title}</title>
    <meta name="description" content="{meta_desc}">
    <link rel="canonical" href="{canonical_url}">
    <link rel="alternate" hreflang="tr" href="{tr_url}">
    <link rel="alternate" hreflang="en" href="{en_url}">
    <link rel="alternate" hreflang="x-default" href="{tr_url}">
    <link rel="alternate" type="application/rss+xml" title="{'Dr. Caner Özyıldırım — Bilimsel Yazılar' if is_tr else 'Dr. Caner Özyıldırım — Scientific Articles'}" href="{'https://canerozy.com/yazilar/feed.xml' if is_tr else 'https://canerozy.com/en/articles/feed.xml'}">
    <link rel="alternate" type="application/rss+xml" title="{rss_title}" href="{rss_url}">

    <!-- Open Graph -->
    <meta property="og:type" content="website">
    <meta property="og:site_name" content="Dr. Caner Özyıldırım">
    <meta property="og:title" content="{page_title}">
    <meta property="og:description" content="{meta_desc}">
    <meta property="og:url" content="{canonical_url}">
    <meta property="og:image" content="https://canerozy.com/assets/images/profil.jpg">

    <!-- Twitter -->
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{page_title}">
    <meta name="twitter:description" content="{meta_desc}">
    <meta name="twitter:image" content="https://canerozy.com/assets/images/profil.jpg">
    <meta name="twitter:site" content="@CanerOzy">

    <!-- Schema.org JSON-LD -->
    <script type="application/ld+json">
{schema_json}
    </script>

    <!-- Tailwind & Fonts -->
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@500;700&family=Inter:wght@300;400;500;600;700&family=Playfair+Display:ital,wght@0,600;0,700;1,400&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">

    <script>
        tailwind.config = {{
            theme: {{
                extend: {{
                    colors: {{
                        academic: {{ 50: '#f4f6f8', 100: '#e5eaf0', 700: '#1b365d', 800: '#132744', 900: '#0b172a' }},
                        accent: '#c5a059',
                        warmBg: '#fcfbf9'
                    }},
                    fontFamily: {{
                        sans: ['Inter', 'sans-serif'],
                        serif: ['Playfair Display', 'Merriweather', 'serif'],
                        mono: ['JetBrains Mono', 'monospace']
                    }}
                }}
            }}
        }}
    </script>
</head>
<body class="bg-warmBg text-slate-800 font-sans antialiased min-h-screen flex flex-col justify-between selection:bg-academic-700 selection:text-white">

    <!-- Header Navigation -->
    <header class="bg-white/95 backdrop-blur-md border-b border-slate-200 sticky top-0 z-50">
        <div class="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
            <a href="{home_url}" class="font-serif font-bold text-academic-900 text-sm sm:text-base hover:text-amber-700 transition flex items-center space-x-2">
                <i class="fa-solid fa-graduation-cap text-amber-600"></i>
                <span>Dr. Caner ÖZYILDIRIM</span>
            </a>
            
            <div class="flex items-center space-x-3">
                <a href="{home_url}" class="hidden sm:inline text-xs font-semibold text-slate-600 hover:text-academic-700 transition">{ui_texts['home']}</a>
                <a href="{rss_url}" target="_blank" class="text-xs font-semibold text-amber-800 hover:text-amber-900 bg-amber-50 px-2.5 py-1 rounded-md border border-amber-200 transition flex items-center space-x-1" title="{ui_texts['rss_btn']}">
                    <i class="fa-solid fa-rss text-orange-500"></i>
                    <span class="hidden sm:inline">RSS</span>
                </a>
                <a href="{switch_lang_url}" class="bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-bold px-2.5 py-1 rounded-md border border-slate-300 transition" title="{'Switch to English' if is_tr else 'Türkçe versiyona geç'}">
                    <i class="fa-solid fa-globe mr-1 text-slate-500"></i>
                    <span>{switch_lang_label}</span>
                </a>
                <a href="https://drcaner.substack.com" target="_blank" rel="noopener noreferrer" class="inline-flex items-center space-x-1.5 px-3 py-1.5 bg-[#FF6719] hover:bg-[#e05912] text-white text-xs font-bold rounded-lg transition shadow-xs">
                    <svg class="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24"><path d="M22.539 8.242H1.46V5.406h21.08v2.836zM1.46 10.812V24L12 18.11 22.54 24V10.812H1.46zM22.54 0H1.46v2.836h21.08V0z"/></svg>
                    <span class="hidden sm:inline">{ui_texts['substack_btn']}</span>
                </a>
            </div>
        </div>
    </header>

    <!-- Main Content -->
    <main class="max-w-6xl mx-auto px-4 sm:px-6 py-10 sm:py-14 flex-grow w-full">
        
        <!-- Breadcrumb -->
        <nav class="flex items-center space-x-2 text-xs text-slate-500 mb-6" aria-label="Breadcrumb">
            <a href="{home_url}" class="hover:text-academic-700 transition">{ui_texts['home']}</a>
            <span>/</span>
            <span class="text-slate-800 font-semibold">{ui_texts['articles']}</span>
        </nav>

        <!-- Hero Header -->
        <div class="mb-10 text-center max-w-3xl mx-auto space-y-3">
            <div class="inline-flex items-center space-x-2 bg-academic-100 text-academic-700 px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider">
                <i class="fa-solid fa-newspaper text-amber-600"></i>
                <span>{f"{len(local_articles)} Bilimsel Makale" if is_tr else f"{len(local_articles)} Scientific Essays"}</span>
            </div>
            <h1 class="text-3xl sm:text-4xl lg:text-5xl font-serif font-bold text-academic-900 leading-tight">
                {ui_texts['hero_title']}
            </h1>
            <p class="text-sm sm:text-base text-slate-600 leading-relaxed max-w-2xl mx-auto">
                {ui_texts['hero_desc']}
            </p>
        </div>

        <!-- Filter Chips -->
        <div class="flex flex-wrap items-center justify-center gap-2 mb-10 text-xs">
            <button onclick="filterCategory('all')" class="cat-btn active px-3.5 py-1.5 rounded-full font-semibold transition bg-academic-700 text-white shadow-xs" data-cat="all">
                {ui_texts['filter_all']} ({len(local_articles)})
            </button>
            <button onclick="filterCategory('glp1')" class="cat-btn px-3.5 py-1.5 rounded-full font-semibold transition bg-white text-slate-700 hover:bg-slate-100 border border-slate-200" data-cat="glp1">
                {ui_texts['filter_glp1']}
            </button>
            <button onclick="filterCategory('fasting')" class="cat-btn px-3.5 py-1.5 rounded-full font-semibold transition bg-white text-slate-700 hover:bg-slate-100 border border-slate-200" data-cat="fasting">
                {ui_texts['filter_fasting']}
            </button>
            <button onclick="filterCategory('liver')" class="cat-btn px-3.5 py-1.5 rounded-full font-semibold transition bg-white text-slate-700 hover:bg-slate-100 border border-slate-200" data-cat="liver">
                {ui_texts['filter_liver']}
            </button>
            <button onclick="filterCategory('sleep')" class="cat-btn px-3.5 py-1.5 rounded-full font-semibold transition bg-white text-slate-700 hover:bg-slate-100 border border-slate-200" data-cat="sleep">
                {ui_texts['filter_sleep']}
            </button>
        </div>

        <!-- Articles Grid -->
        <div id="articlesGrid" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {all_cards_str}
        </div>

        <!-- Bottom Newsletter CTA -->
        <div class="mt-16 bg-gradient-to-br from-amber-500/10 via-orange-500/5 to-transparent border border-amber-300 rounded-3xl p-8 sm:p-10 text-center max-w-2xl mx-auto space-y-4">
            <div class="w-12 h-12 rounded-2xl bg-amber-100 text-[#FF6719] flex items-center justify-center mx-auto shadow-xs">
                <svg class="w-6 h-6 fill-current" viewBox="0 0 24 24"><path d="M22.539 8.242H1.46V5.406h21.08v2.836zM1.46 10.812V24L12 18.11 22.54 24V10.812H1.46zM22.54 0H1.46v2.836h21.08V0z"/></svg>
            </div>
            <h3 class="text-2xl font-serif font-bold text-slate-900">
                {"Yeni Analizleri Kaçırmayın" if is_tr else "Never Miss a New Essay"}
            </h3>
            <p class="text-xs sm:text-sm text-slate-600 leading-relaxed max-w-md mx-auto">
                {"Yeni bilimsel analizler yayımlandığında e-postanıza gelsin isterseniz Substack bültenime ücretsiz katılabilirsiniz." if is_tr else "Subscribe to my independent Substack newsletter to receive in-depth clinical analyses on metabolism directly in your inbox."}
            </p>
            <a href="https://drcaner.substack.com/subscribe" target="_blank" rel="noopener noreferrer" class="inline-flex items-center space-x-2 px-6 py-3 bg-[#FF6719] hover:bg-[#e05912] text-white text-xs font-bold rounded-xl transition shadow-md hover:shadow-lg">
                <span>{"Substack'ten Ücretsiz Abone Ol" if is_tr else "Subscribe Free on Substack"}</span>
                <i class="fa-solid fa-arrow-right text-[10px]"></i>
            </a>
        </div>
    </main>

    <!-- Footer -->
    <footer class="bg-academic-900 text-slate-400 py-8 border-t border-academic-800 text-center text-xs mt-16">
        <div class="max-w-4xl mx-auto px-4 space-y-2">
            <p>© 2026 Dr. Caner ÖZYILDIRIM. {ui_texts['footer_rights']}</p>
            <p class="text-slate-500">
                <a href="{home_url}" class="hover:text-slate-300 transition">{ui_texts['home']}</a> •
                <a href="{rss_url}" class="hover:text-slate-300 transition">RSS</a> •
                <a href="https://scholar.google.com/citations?user=AEqyhhgAAAAJ&hl=tr" target="_blank" class="hover:text-slate-300 transition">Google Scholar</a> •
                <a href="https://orcid.org/0000-0001-8227-9575" target="_blank" class="hover:text-slate-300 transition">ORCID</a>
            </p>
        </div>
    </footer>

    <!-- Filter Script -->
    <script>
        function filterCategory(cat) {{
            const cards = document.querySelectorAll('.article-card');
            const btns = document.querySelectorAll('.cat-btn');
            
            btns.forEach(b => {{
                if (b.dataset.cat === cat) {{
                    b.classList.remove('bg-white', 'text-slate-700', 'border', 'border-slate-200');
                    b.classList.add('bg-academic-700', 'text-white', 'shadow-xs');
                }} else {{
                    b.classList.remove('bg-academic-700', 'text-white', 'shadow-xs');
                    b.classList.add('bg-white', 'text-slate-700', 'border', 'border-slate-200');
                }}
            }});

            cards.forEach(c => {{
                if (cat === 'all' || c.dataset.category === cat) {{
                    c.style.display = 'flex';
                }} else {{
                    c.style.display = 'none';
                }}
            }});
        }}
    </script>
</body>
</html>"""
    return html

def get_related_articles(current_article, all_articles, count=3):
    if not all_articles:
        return []
    curr_slug = current_article.get("slug", "")
    curr_tags = set(t.lower() for t in current_article.get("tags", []))
    curr_words = set(re.findall(r'\w+', current_article.get("title", "").lower()))
    stopwords = {"ve", "ile", "bir", "ama", "icin", "için", "ne", "nasil", "nasıl", "mi", "mu", "the", "and", "or", "to", "in", "of", "a", "an", "is"}
    
    scored = []
    for cand in all_articles:
        if cand.get("slug") == curr_slug:
            continue
        cand_tags = set(t.lower() for t in cand.get("tags", []))
        shared_tags = curr_tags.intersection(cand_tags)
        
        cand_words = set(re.findall(r'\w+', cand.get("title", "").lower()))
        shared_words = curr_words.intersection(cand_words) - stopwords
        
        score = len(shared_tags) * 3 + len(shared_words) * 1
        scored.append((score, cand.get("date", ""), cand))
    
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [item[2] for item in scored[:count]]

def generate_single_article_html(article, lang="tr", all_articles=None):
    is_tr = (lang == "tr")
    slug = article.get("slug", "")
    title = article.get("title", "Makale" if is_tr else "Article")
    date_str = article.get("date", "")
    summary = article.get("summary", "")
    cover_image = article.get("cover_image", "")
    read_time = article.get("read_time", "7 dk" if is_tr else "7 min")
    badge = article.get("badge", "Bilimsel Analiz" if is_tr else "Scientific Review")
    tags = article.get("tags", [])
    if isinstance(tags, str):
        try:
            tags = json.loads(tags)
        except Exception:
            tags = [tags]
    substack_url = article.get("substack_url", "https://drcaner.substack.com")
    body_md = article.get("body", "")
    home_url = "../" if is_tr else "../../en/"
    asset_prefix = "../" if is_tr else "../../"
    body_html = render_article_markdown_body(body_md, asset_prefix=asset_prefix)
    
    if is_tr:
        tr_slug = slug
        en_slug = article.get("en_slug", slug)
    else:
        en_slug = slug
        tr_slug = article.get("tr_slug", slug)

    canonical_url = f"https://canerozy.com/yazilar/{tr_slug}.html" if is_tr else f"https://canerozy.com/en/articles/{en_slug}.html"
    tr_url = f"https://canerozy.com/yazilar/{tr_slug}.html"
    en_url = f"https://canerozy.com/en/articles/{en_slug}.html"
    list_url = "./"
    switch_lang_url = f"../en/articles/{en_slug}.html" if is_tr else f"../../yazilar/{tr_slug}.html"
    switch_lang_label = "EN" if is_tr else "TR"

    if cover_image:
        if cover_image.startswith("http"):
            full_cover_url = cover_image
            cover_img_src = cover_image
            cover_webp_src = ""
        else:
            clean_path = cover_image.lstrip("/")
            full_cover_url = f"https://canerozy.com/{clean_path}"
            cover_img_src = f"{asset_prefix}{clean_path}"
            cover_webp_src = f'<source srcset="{asset_prefix}{os.path.splitext(clean_path)[0]}.webp" type="image/webp">'
        cover_html = f"""
        <div class="my-8 rounded-2xl overflow-hidden border border-slate-200 shadow-md bg-slate-100">
            <picture>
                {cover_webp_src}
                <img src="{cover_img_src}" alt="{title}" width="1200" height="630" decoding="async" fetchpriority="high" class="w-full h-auto max-h-[500px] object-cover">
            </picture>
        </div>"""
    else:
        full_cover_url = "https://canerozy.com/assets/images/profil.jpg"
        cover_html = ""

    author_img_src = f"{asset_prefix}assets/images/profil.jpg"
    tags_html = " ".join([f'<span class="text-xs font-medium bg-slate-100 text-slate-700 px-2.5 py-1 rounded-md">#{t}</span>' for t in tags])

    safe_title_json = json.dumps(title)
    safe_desc_json = json.dumps(summary)
    
    word_count = len(body_md.split())
    date_modified = article.get("date_modified", date_str if date_str else "2026-10-23")
    article_section = tags[0] if tags else ("Obezite & Metabolizma" if is_tr else "Obesity & Metabolism")
    headline = title if len(title) <= 110 else title[:107] + "..."
    safe_headline_json = json.dumps(headline)
    safe_keywords_json = json.dumps(tags)
    
    if is_tr:
        translation_prop = f'"workTranslation": {{ "@id": "https://canerozy.com/en/articles/{en_slug}.html#article" }},'
    else:
        translation_prop = f'"translationOfWork": {{ "@id": "https://canerozy.com/yazilar/{tr_slug}.html#article" }},'

    ui_text = {
        "back_to_list": "Tüm Yazılara Dön" if is_tr else "Back to All Articles",
        "home": "Ana Sayfa" if is_tr else "Home",
        "author_name": "Dr. Caner ÖZYILDIRIM",
        "author_role": "Akdeniz Üniversitesi Beslenme ve Diyetetik Bölümü" if is_tr else "Department of Nutrition & Dietetics • Akdeniz University",
        "author_bio": "Beslenme örüntüleri, obezite etiyolojisi, biyoistatistik, veri görselleştirme ve sağlıkta yapay zeka uygulamaları üzerine çalışan araştırmacı ve akademisyen." if is_tr else "Academic and clinical researcher specializing in dietary patterns, obesity etiology, biostatistics, data visualization, and artificial intelligence in healthcare.",
        "top_cta_title": "Yeni Yazıları E-Postanızda Okuyun" if is_tr else "Get New Scientific Essays in Your Inbox",
        "top_cta_desc": "Yeni bilimsel analizler yayımlandığında e-postanıza gelsin isterseniz Substack'ten bültenime abone olabilirsiniz." if is_tr else "Subscribe to my Substack newsletter to receive future essays on metabolism and incretins directly in your inbox.",
        "top_cta_btn": "Ücretsiz Abone Ol" if is_tr else "Subscribe Free",
        "bottom_cta_badge": "Dr. Caner Özyıldırım Substack Bülteni" if is_tr else "Dr. Caner Özyıldırım Substack Newsletter",
        "bottom_cta_title": "Yeni Bilimsel Değerlendirmeleri Kaçırmayın" if is_tr else "Stay Updated on New Scientific Insights",
        "bottom_cta_desc": "Metabolizma, GLP-1 ve obezite farmakoterapisi, ultra-işlenmiş gıdalar ve kanıta dayalı klinik beslenme üzerine hazırladığım bağımsız analizlere ücretsiz abone olun." if is_tr else "Subscribe for free to receive in-depth, evidence-based reviews on metabolism, incretin pharmacotherapy, ultra-processed foods, and clinical nutrition.",
        "bottom_input_ph": "E-posta adresinizi girin..." if is_tr else "Enter your email address...",
        "bottom_submit_btn": "Abone Ol" if is_tr else "Subscribe",
        "bottom_spam_note": "Spam yok, dilediğiniz an tek tıkla ayrılabilirsiniz." if is_tr else "No spam. Unsubscribe anytime with one click.",
        "bottom_discuss": "Bu yazıyı Substack üzerinde tartışın / yorum bırakın" if is_tr else "Discuss this article / leave a comment on Substack",
        "bottom_view_all": "Tüm Yazılarıma Göz At" if is_tr else "View All Articles",
        "footer_rights": "Bütün Hakları Saklıdır." if is_tr else "All Rights Reserved.",
        "header_substack_btn": "Substack'te Abone Ol" if is_tr else "Subscribe on Substack",
        "in_article_cta_title": "Yazıyı Faydalı Buldunuz mu?" if is_tr else "Enjoyed this Article?",
        "in_article_cta_desc": "Yeni bilimsel bültenleri ve analizleri kaçırmamak için Substack bültenime ücretsiz abone olabilirsiniz." if is_tr else "Subscribe to my Substack newsletter to receive future scientific essays directly in your inbox.",
        "in_article_cta_btn": "Ücretsiz Abone Ol" if is_tr else "Subscribe Free"
    }

    page_title = format_page_title(title, suffix="Dr. Caner Özyıldırım", max_len=75)

    # Compute 3 related articles for internal linking cluster
    related_list = get_related_articles(article, all_articles, count=3)
    related_cards = []
    for rel in related_list:
        rel_slug = rel.get("slug", "")
        rel_title = rel.get("title", "")
        rel_date = rel.get("date", "")
        rel_badge = rel.get("badge", "")
        if not rel_badge:
            rel_tags = rel.get("tags", [])
            rel_badge = rel_tags[0] if rel_tags else ("Bilimsel Analiz" if is_tr else "Scientific Review")
        rel_read = rel.get("read_time", "7 dk" if is_tr else "7 min")
        rel_summary = rel.get("summary", "")
        rel_url = f"{rel_slug}.html"
        
        card = f"""
                <a href="{rel_url}" class="group flex flex-col justify-between bg-white border border-slate-200 hover:border-academic-700 rounded-xl p-4 transition-all duration-200 hover:shadow-md">
                    <div>
                        <div class="flex items-center justify-between text-[11px] mb-2 text-slate-500">
                            <span class="font-semibold text-academic-700 bg-academic-50 px-2 py-0.5 rounded">{rel_badge}</span>
                            <span>{rel_read}</span>
                        </div>
                        <h4 class="font-serif font-bold text-sm text-slate-900 group-hover:text-academic-700 transition line-clamp-2 leading-snug">
                            {rel_title}
                        </h4>
                        <p class="text-xs text-slate-600 mt-2 line-clamp-2 leading-relaxed">
                            {rel_summary}
                        </p>
                    </div>
                    <div class="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-500">
                        <span>{rel_date}</span>
                        <span class="text-academic-700 font-semibold group-hover:translate-x-1 transition-transform inline-flex items-center space-x-1">
                            <span>{'Oku' if is_tr else 'Read'}</span>
                            <i class="fa-solid fa-arrow-right text-[9px]"></i>
                        </span>
                    </div>
                </a>"""
        related_cards.append(card)
    
    related_cards_html = "\n".join(related_cards)

    html = f"""<!DOCTYPE html>
<html lang="{'tr' if is_tr else 'en'}" class="scroll-smooth">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{page_title}</title>
    <meta name="description" content="{summary}">
    <link rel="canonical" href="{canonical_url}">
    <link rel="alternate" hreflang="tr" href="{tr_url}">
    <link rel="alternate" hreflang="en" href="{en_url}">
    <link rel="alternate" hreflang="x-default" href="{tr_url}">
    <link rel="alternate" type="application/rss+xml" title="{'Dr. Caner Özyıldırım — Bilimsel Yazılar' if is_tr else 'Dr. Caner Özyıldırım — Scientific Articles'}" href="{'https://canerozy.com/yazilar/feed.xml' if is_tr else 'https://canerozy.com/en/articles/feed.xml'}">

    <!-- Open Graph / Social Sharing -->
    <meta property="og:type" content="article">
    <meta property="og:site_name" content="Dr. Caner Özyıldırım">
    <meta property="og:title" content="{page_title}">
    <meta property="og:description" content="{summary}">
    <meta property="og:url" content="{canonical_url}">
    <meta property="og:image" content="{full_cover_url}">
    <meta property="article:published_time" content="{date_str}">
    <meta property="article:author" content="Dr. Caner Özyıldırım">

    <!-- Twitter Card -->
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{page_title}">
    <meta name="twitter:description" content="{summary}">
    <meta name="twitter:image" content="{full_cover_url}">
    <meta name="twitter:site" content="@CanerOzy">

    <!-- Schema.org BlogPosting & BreadcrumbList JSON-LD -->
    <script type="application/ld+json">
    {{
      "@context": "https://schema.org",
      "@graph": [
        {{
          "@type": "BlogPosting",
          "@id": "{canonical_url}#article",
          "mainEntityOfPage": "{canonical_url}",
          "headline": {safe_headline_json},
          "description": {safe_desc_json},
          "inLanguage": "{'tr' if is_tr else 'en'}",
          "datePublished": "{date_str}",
          "dateModified": "{date_modified}",
          "image": {{
            "@type": "ImageObject",
            "url": "{full_cover_url}",
            "width": 1200,
            "height": 630
          }},
          "author": {{
            "@type": "Person",
            "@id": "https://canerozy.com/#person",
            "name": "Dr. Caner Özyıldırım",
            "honorificPrefix": "Dr.",
            "jobTitle": "{'Beslenme ve Diyetetik Akademisyeni' if is_tr else 'Nutrition & Dietetics Academic'}",
            "url": "https://canerozy.com/",
            "worksFor": {{
              "@type": "EducationalOrganization",
              "name": "{'Akdeniz Üniversitesi' if is_tr else 'Akdeniz University'}",
              "url": "https://www.akdeniz.edu.tr"
            }},
            "sameAs": [
              "https://scholar.google.com/citations?user=AEqyhhgAAAAJ&hl=tr",
              "https://orcid.org/0000-0001-8227-9575",
              "https://avesis.akdeniz.edu.tr/canerozyildirim"
            ]
          }},
          "publisher": {{
            "@type": "Person",
            "@id": "https://canerozy.com/#person",
            "name": "Dr. Caner Özyıldırım",
            "logo": {{ "@type": "ImageObject", "url": "https://canerozy.com/assets/images/profil.jpg" }}
          }},
          "isPartOf": {{ "@id": "https://canerozy.com/#website" }},
          "articleSection": "{article_section}",
          "keywords": {safe_keywords_json},
          "wordCount": {word_count},
          {translation_prop}
          "url": "{canonical_url}"
        }},
        {{
          "@type": "BreadcrumbList",
          "itemListElement": [
            {{
              "@type": "ListItem",
              "position": 1,
              "name": "{'Ana Sayfa' if is_tr else 'Home'}",
              "item": "{'https://canerozy.com/' if is_tr else 'https://canerozy.com/en/'}"
            }},
            {{
              "@type": "ListItem",
              "position": 2,
              "name": "{'Yazılar' if is_tr else 'Articles'}",
              "item": "{'https://canerozy.com/yazilar/' if is_tr else 'https://canerozy.com/en/articles/'}"
            }},
            {{
              "@type": "ListItem",
              "position": 3,
              "name": {safe_title_json},
              "item": "{canonical_url}"
            }}
          ]
        }}
      ]
    }}
    </script>

    <!-- Tailwind CSS -->
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@500;700&family=Inter:wght@300;400;500;600;700&family=Merriweather:ital,wght@0,300;0,400;0,700;1,300&family=Playfair+Display:ital,wght@0,600;0,700;1,400&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
    
    <script>
        tailwind.config = {{
            theme: {{
                extend: {{
                    colors: {{
                        academic: {{ 50: '#f4f6f8', 100: '#e5eaf0', 700: '#1b365d', 800: '#132744', 900: '#0b172a' }},
                        accent: '#c5a059',
                        warmBg: '#fcfbf9'
                    }},
                    fontFamily: {{
                        sans: ['Inter', 'sans-serif'],
                        serif: ['Playfair Display', 'Merriweather', 'serif'],
                        mono: ['JetBrains Mono', 'monospace']
                    }}
                }}
            }}
        }}
    </script>
    <style>
        #reading-progress {{
            position: fixed;
            top: 0;
            left: 0;
            height: 3px;
            background: linear-gradient(to right, #c5a059, #FF6719);
            width: 0%;
            z-index: 60;
            transition: width 0.1s ease;
        }}
    </style>
</head>
<body class="bg-warmBg text-slate-800 font-sans antialiased min-h-screen flex flex-col justify-between selection:bg-academic-700 selection:text-white">
    
    <!-- Reading Progress Bar -->
    <div id="reading-progress"></div>

    <!-- Top Navigation Bar -->
    <header class="bg-white/95 backdrop-blur-md border-b border-slate-200 sticky top-0 z-50">
        <div class="max-w-4xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
            <a href="{list_url}" class="inline-flex items-center space-x-2 text-academic-700 hover:text-academic-900 font-semibold text-xs sm:text-sm transition">
                <i class="fa-solid fa-arrow-left"></i>
                <span>{ui_text['back_to_list']}</span>
            </a>
            <div class="flex items-center space-x-3">
                <a href="{home_url}" class="hidden sm:inline text-xs font-semibold text-slate-600 hover:text-academic-700 transition">{ui_text['home']}</a>
                <a href="{switch_lang_url}" class="bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-bold px-2.5 py-1 rounded-md border border-slate-300 transition" title="{'Switch to English' if is_tr else 'Türkçe versiyona geç'}">
                    <i class="fa-solid fa-globe mr-1 text-slate-500"></i>
                    <span>{switch_lang_label}</span>
                </a>
                <a href="{substack_url}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center space-x-1.5 px-3 py-1.5 bg-[#FF6719] hover:bg-[#e05912] text-white text-xs font-bold rounded-lg transition shadow-xs">
                    <svg class="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24"><path d="M22.539 8.242H1.46V5.406h21.08v2.836zM1.46 10.812V24L12 18.11 22.54 24V10.812H1.46zM22.54 0H1.46v2.836h21.08V0z"/></svg>
                    <span>{ui_text['header_substack_btn']}</span>
                </a>
            </div>
        </div>
    </header>

    <!-- Main Article Container -->
    <main class="max-w-3xl mx-auto px-4 sm:px-6 py-10 sm:py-14 flex-grow">
        
        <!-- Visible Breadcrumb -->
        <nav class="flex items-center space-x-2 text-xs text-slate-500 mb-6" aria-label="Breadcrumb">
            <a href="{home_url}" class="hover:text-academic-700 transition">{'Ana Sayfa' if is_tr else 'Home'}</a>
            <span>/</span>
            <a href="{list_url}" class="hover:text-academic-700 transition">{'Yazılar' if is_tr else 'Articles'}</a>
            <span>/</span>
            <span class="text-slate-800 font-medium truncate max-w-[200px] sm:max-w-md">{title}</span>
        </nav>
        
        <!-- Article Header -->
        <header class="mb-8">
            <div class="flex flex-wrap items-center gap-2 mb-4">
                <span class="text-xs font-bold text-academic-700 bg-academic-100 px-3 py-1 rounded-full">{badge}</span>
                {tags_html}
            </div>

            <h1 class="text-2xl sm:text-3xl lg:text-4xl font-serif font-bold text-academic-900 leading-tight">
                {title}
            </h1>

            <div class="flex flex-wrap items-center gap-y-2 gap-x-4 text-xs text-slate-500 font-medium mt-4 pb-6 border-b border-slate-200">
                <span class="flex items-center"><i class="fa-regular fa-calendar mr-1.5 text-slate-400"></i> {'Yayın:' if is_tr else 'Published:'} {date_str}</span>
                <span class="text-slate-300">•</span>
                <span class="flex items-center"><i class="fa-solid fa-arrows-rotate mr-1.5 text-slate-400"></i> {'Son Güncelleme:' if is_tr else 'Updated:'} {date_modified}</span>
                <span class="text-slate-300">•</span>
                <span class="flex items-center"><i class="fa-regular fa-clock mr-1.5 text-amber-600"></i> {read_time}</span>
                <span class="text-slate-300">•</span>
                <span class="flex items-center"><i class="fa-solid fa-user-pen mr-1.5 text-academic-700"></i> {ui_text['author_name']}</span>
            </div>

            <!-- Top Substack Notification Banner -->
            <div class="my-6 p-4 sm:p-5 bg-gradient-to-r from-amber-500/10 via-orange-500/5 to-transparent border border-amber-300/80 rounded-2xl flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 shadow-xs">
                <div class="flex items-center space-x-3 text-xs text-slate-800">
                    <div class="w-9 h-9 rounded-xl bg-amber-100 flex items-center justify-center flex-shrink-0 text-[#FF6719]">
                        <svg class="w-5 h-5 fill-current" viewBox="0 0 24 24"><path d="M22.539 8.242H1.46V5.406h21.08v2.836zM1.46 10.812V24L12 18.11 22.54 24V10.812H1.46zM22.54 0H1.46v2.836h21.08V0z"/></svg>
                    </div>
                    <div>
                        <p class="font-bold text-slate-900 font-serif">{ui_text['top_cta_title']}</p>
                        <p class="text-xs text-slate-600 mt-0.5">{ui_text['top_cta_desc']}</p>
                    </div>
                </div>
                <a href="https://drcaner.substack.com/subscribe" target="_blank" rel="noopener noreferrer" class="inline-flex items-center space-x-1.5 px-4 py-2 bg-[#FF6719] hover:bg-[#e05912] text-white text-xs font-bold rounded-xl transition shadow-xs whitespace-nowrap flex-shrink-0">
                    <span>{ui_text['top_cta_btn']}</span>
                    <i class="fa-solid fa-arrow-right text-[10px]"></i>
                </a>
            </div>

            <!-- Lead Abstract / Summary -->
            {f'<div class="text-base sm:text-lg font-serif italic text-slate-700 leading-relaxed border-l-4 border-accent pl-4 py-1 my-6 bg-amber-50/30 rounded-r-xl">{summary}</div>' if summary else ''}

            <!-- Cover Image -->
            {cover_html}
        </header>

        <!-- Article Body Content -->
        <article class="article-body">
            {body_html}
        </article>

        <!-- In-Article Substack Subscription Banner -->
        <div class="my-10 p-6 bg-gradient-to-r from-orange-500/10 via-amber-500/5 to-transparent border border-amber-300/80 rounded-2xl flex flex-col sm:flex-row items-start sm:items-center justify-between gap-5 shadow-xs">
            <div class="flex items-center space-x-3.5">
                <div class="w-11 h-11 rounded-xl bg-amber-100 text-[#FF6719] flex items-center justify-center flex-shrink-0 shadow-2xs">
                    <svg class="w-6 h-6 fill-current" viewBox="0 0 24 24"><path d="M22.539 8.242H1.46V5.406h21.08v2.836zM1.46 10.812V24L12 18.11 22.54 24V10.812H1.46zM22.54 0H1.46v2.836h21.08V0z"/></svg>
                </div>
                <div>
                    <h4 class="font-serif font-bold text-slate-900 text-base">{ui_text['in_article_cta_title']}</h4>
                    <p class="text-xs text-slate-600 mt-0.5">{ui_text['in_article_cta_desc']}</p>
                </div>
            </div>
            <a href="https://drcaner.substack.com/subscribe" target="_blank" rel="noopener noreferrer" class="inline-flex items-center space-x-2 px-5 py-2.5 bg-[#FF6719] hover:bg-[#e05912] text-white text-xs font-bold rounded-xl transition shadow-sm hover:shadow whitespace-nowrap flex-shrink-0">
                <svg class="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24"><path d="M22.539 8.242H1.46V5.406h21.08v2.836zM1.46 10.812V24L12 18.11 22.54 24V10.812H1.46zM22.54 0H1.46v2.836h21.08V0z"/></svg>
                <span>{ui_text['in_article_cta_btn']}</span>
                <i class="fa-solid fa-arrow-right text-[10px]"></i>
            </a>
        </div>

        <!-- Bottom Substack Subscription Card -->
        <section class="my-14 bg-gradient-to-br from-amber-500/15 via-orange-500/5 to-amber-100/30 border-2 border-amber-300/90 rounded-3xl p-6 sm:p-10 shadow-sm">
            <div class="max-w-2xl mx-auto text-center space-y-4">
                <div class="inline-flex items-center space-x-2 text-[11px] font-bold uppercase tracking-wider text-amber-900 bg-amber-200/80 px-3 py-1 rounded-full">
                    <svg class="w-3.5 h-3.5 fill-current text-[#FF6719]" viewBox="0 0 24 24"><path d="M22.539 8.242H1.46V5.406h21.08v2.836zM1.46 10.812V24L12 18.11 22.54 24V10.812H1.46zM22.54 0H1.46v2.836h21.08V0z"/></svg>
                    <span>{ui_text['bottom_cta_badge']}</span>
                </div>
                <h3 class="text-2xl sm:text-3xl font-serif font-bold text-slate-900">
                    {ui_text['bottom_cta_title']}
                </h3>
                <p class="text-sm text-slate-700 leading-relaxed max-w-lg mx-auto">
                    {ui_text['bottom_cta_desc']}
                </p>
                
                <form action="https://drcaner.substack.com/subscribe" method="get" target="_blank" class="flex flex-col sm:flex-row gap-2.5 justify-center max-w-md mx-auto pt-2">
                    <input type="email" name="email" required placeholder="{ui_text['bottom_input_ph']}" class="px-4 py-3 text-sm bg-white border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-amber-500 focus:border-amber-500 shadow-xs flex-grow">
                    <button type="submit" class="bg-[#FF6719] hover:bg-[#e05912] text-white text-sm font-semibold px-6 py-3 rounded-xl shadow-md hover:shadow-lg transition flex items-center justify-center space-x-2 whitespace-nowrap">
                        <span>{ui_text['bottom_submit_btn']}</span>
                        <i class="fa-solid fa-arrow-right text-xs"></i>
                    </button>
                </form>
                
                <div class="pt-4 border-t border-amber-200/80 mt-6 flex flex-wrap items-center justify-center gap-4 text-xs text-slate-600">
                    <span class="flex items-center"><i class="fa-solid fa-shield-halved text-emerald-600 mr-1.5"></i> {ui_text['bottom_spam_note']}</span>
                    <span class="text-slate-300">•</span>
                    <a href="{substack_url}" target="_blank" rel="noopener noreferrer" class="text-amber-900 hover:text-amber-950 font-semibold underline flex items-center">
                        <span>{ui_text['bottom_discuss']}</span>
                        <i class="fa-solid fa-arrow-up-right-from-square text-[10px] ml-1.5"></i>
                    </a>
                </div>
            </div>
        </section>

        <!-- Medical Disclaimer -->
        <div class="my-8 p-4 bg-amber-50/60 border border-amber-200/80 rounded-xl text-xs text-slate-600 flex items-start space-x-3">
            <i class="fa-solid fa-triangle-exclamation text-amber-600 mt-0.5 flex-shrink-0 text-sm"></i>
            <div>
                <strong class="font-semibold text-slate-800">{'Tıbbi Sorumluluk Reddi:' if is_tr else 'Medical Disclaimer:'}</strong>
                <span>{'Bu sayfada yer alan analizler ve bilimsel değerlendirmeler yalnızca bilgilendirme ve akademik tartışma amaçlıdır; tıbbi teşhis, tedavi veya bireysel beslenme danışmanlığı yerine geçmez. Sağlık durumunuz, ilaç kullanımınız veya diyet tedavinizle ilgili tüm kararları hekiminize ve yetkili sağlık profesyonellerine danışarak alınız.' if is_tr else 'The analyses and literature reviews published on this website are for informational and academic purposes only and do not constitute medical diagnosis, treatment, or personalized clinical nutrition advice. Always consult your physician or licensed healthcare provider for health and medication decisions.'}</span>
            </div>
        </div>

        <!-- Author Card -->
        <div class="mt-12 p-6 sm:p-8 bg-white border border-slate-200 rounded-2xl flex flex-col sm:flex-row items-center sm:items-start gap-6 shadow-xs">
            <img src="{author_img_src}" alt="Dr. Caner ÖZYILDIRIM" width="80" height="80" loading="lazy" class="w-20 h-20 rounded-full object-cover border-2 border-academic-700 shadow-sm flex-shrink-0">
            <div class="text-center sm:text-left space-y-2">
                <div class="flex flex-col sm:flex-row sm:items-center gap-1 sm:gap-3">
                    <h4 class="font-serif font-bold text-lg text-academic-900">{ui_text['author_name']}</h4>
                    <span class="text-xs text-academic-700 font-medium">{ui_text['author_role']}</span>
                </div>
                <p class="text-xs text-slate-600 leading-relaxed">
                    {ui_text['author_bio']}
                </p>
                <div class="flex flex-wrap justify-center sm:justify-start gap-3 pt-2 text-xs text-slate-500">
                    <a href="https://scholar.google.com/citations?user=AEqyhhgAAAAJ&hl=tr" target="_blank" class="hover:text-academic-700 transition flex items-center space-x-1"><i class="fa-solid fa-graduation-cap"></i> <span>Google Scholar</span></a>
                    <a href="https://orcid.org/0000-0001-8227-9575" target="_blank" class="hover:text-academic-700 transition flex items-center space-x-1"><i class="fa-brands fa-orcid text-emerald-600"></i> <span>ORCID</span></a>
                    <a href="https://drcaner.substack.com" target="_blank" class="hover:text-amber-700 transition flex items-center space-x-1"><i class="fa-solid fa-envelope-open-text text-[#FF6719]"></i> <span>Substack</span></a>
                    <a href="https://x.com/CanerOzy" target="_blank" class="hover:text-slate-900 transition flex items-center space-x-1"><i class="fa-brands fa-x-twitter"></i> <span>@CanerOzy</span></a>
                </div>
            </div>
        </div>

        <!-- Related Articles Section -->
        <section class="mt-12 pt-10 border-t border-slate-200">
            <div class="flex items-center justify-between mb-6">
                <div>
                    <h3 class="font-serif font-bold text-xl text-academic-900">{'İlgili Bilimsel Yazılar' if is_tr else 'Related Scientific Articles'}</h3>
                    <p class="text-xs text-slate-500 mt-1">{'Benzer metabolik mekanizmalar ve klinik kanıtlar üzerine diğer incelemeler' if is_tr else 'Further reviews exploring related metabolic mechanisms and clinical evidence'}</p>
                </div>
                <a href="{list_url}" class="hidden sm:inline-flex text-xs font-semibold text-academic-700 hover:text-academic-900 transition items-center space-x-1">
                    <span>{ui_text['bottom_view_all']}</span>
                </a>
            </div>
            
            <div class="grid grid-cols-1 md:grid-cols-3 gap-5">
                {related_cards_html}
            </div>
        </section>

        <!-- Bottom Back Button -->
        <div class="mt-8 flex justify-between items-center text-xs">
            <a href="{list_url}" class="inline-flex items-center space-x-2 text-academic-700 hover:text-academic-900 font-semibold transition">
                <i class="fa-solid fa-arrow-left"></i>
                <span>{ui_text['bottom_view_all']}</span>
            </a>
            <span class="text-slate-400">Dr. Caner ÖZYILDIRIM</span>
        </div>
    </main>

    <!-- Footer -->
    <footer class="bg-academic-900 text-slate-400 py-8 border-t border-academic-800 text-center text-xs mt-12">
        <div class="max-w-4xl mx-auto px-4">
            <p>© 2026 Dr. Caner ÖZYILDIRIM. {ui_text['footer_rights']}</p>
        </div>
    </footer>

    <!-- Reading Progress Script -->
    <script>
        window.addEventListener('scroll', () => {{
            const winScroll = document.body.scrollTop || document.documentElement.scrollTop;
            const height = document.documentElement.scrollHeight - document.documentElement.clientHeight;
            const scrolled = (winScroll / height) * 100;
            const bar = document.getElementById('reading-progress');
            if (bar) bar.style.width = scrolled + '%';
        }});
    </script>
</body>
</html>"""
    return html

def generate_sitemap_and_robots(tr_teaching, en_teaching, tr_articles=None, en_articles=None):
    from scripts.build_sitemap import build_sitemap
    build_sitemap(tr_articles, en_articles)
    print("  ✅ Generated: robots.txt")

def generate_redirect_files():
    redirects_file = BASE_DIR / "redirects.csv"
    if not redirects_file.exists():
        return
    with open(redirects_file, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    count = 0
    for line in lines[1:]:
        if not line.strip():
            continue
        parts = line.split(",")
        old_url, new_url = parts[0].strip(), parts[1].strip()
        is_tr = not old_url.startswith("/en/")
        lang = "tr" if is_tr else "en"
        title = "Yönlendiriliyor…" if is_tr else "Redirecting…"
        link_text = "Yazıya git" if is_tr else "Go to article"
        dest_url = f"https://canerozy.com{new_url}"
        
        rel_path = old_url.lstrip("/")
        target_file = BASE_DIR / rel_path
        target_file.parent.mkdir(parents=True, exist_ok=True)
        
        content = f"""<!doctype html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <title>{title}</title>
  <link rel="canonical" href="{dest_url}">
  <meta name="robots" content="noindex,follow">
  <meta http-equiv="refresh" content="0; url={dest_url}">
  <script>location.replace("{dest_url}");</script>
</head>
<body><a href="{dest_url}">{link_text}</a></body>
</html>
"""
        with open(target_file, "w", encoding="utf-8") as out_f:
            out_f.write(content)
        count += 1
    print(f"  ✅ {count} 301-equivalent redirect files generated")

def generate_404_html():
    return """<!DOCTYPE html>
<html lang="tr" class="scroll-smooth">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>404 — Sayfa Bulunamadı | Page Not Found | Dr. Caner Özyıldırım</title>
    <meta name="description" content="Aradığınız sayfa taşınmış, güncellenmiş veya silinmiş olabilir. The page you are looking for might have been moved or updated.">
    <meta name="robots" content="noindex, follow">

    <!-- Tailwind CSS -->
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@600;700&family=Inter:wght@300;400;500;600;700&family=Playfair+Display:ital,wght@0,600;0,700;1,400&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
    
    <script>
        tailwind.config = {
            theme: {
                extend: {
                    colors: {
                        academic: { 50: '#f4f6f8', 100: '#e5eaf0', 700: '#1b365d', 800: '#132744', 900: '#0b172a' },
                        accent: '#c5a059',
                        warmBg: '#fcfbf9'
                    },
                    fontFamily: {
                        sans: ['Inter', 'sans-serif'],
                        serif: ['Playfair Display', 'Merriweather', 'serif'],
                        mono: ['JetBrains Mono', 'monospace']
                    }
                }
            }
        }
    </script>
</head>
<body class="bg-warmBg text-slate-800 font-sans antialiased min-h-screen flex flex-col justify-between selection:bg-academic-700 selection:text-white">

    <!-- Header Navigation -->
    <header class="bg-white/95 backdrop-blur-md border-b border-slate-200 sticky top-0 z-50">
        <div class="max-w-4xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
            <a href="/" class="flex items-center space-x-2 text-academic-900 font-serif font-bold text-base hover:text-academic-700 transition">
                <i class="fa-solid fa-graduation-cap text-academic-700"></i>
                <span>Dr. Caner ÖZYILDIRIM</span>
            </a>
            <div class="flex items-center space-x-3">
                <a href="/" class="text-xs font-semibold text-slate-600 hover:text-academic-700 transition">Ana Sayfa</a>
                <span class="text-slate-300">/</span>
                <a href="/en/" class="text-xs font-semibold text-slate-600 hover:text-academic-700 transition">Home (EN)</a>
            </div>
        </div>
    </header>

    <!-- Main Content -->
    <main class="max-w-2xl mx-auto px-4 sm:px-6 py-16 sm:py-24 flex-grow flex flex-col items-center text-center">
        <div class="w-20 h-20 rounded-2xl bg-amber-100/80 text-amber-700 flex items-center justify-center text-3xl font-mono font-bold mb-6 shadow-sm border border-amber-200">
            404
        </div>

        <h1 class="text-2xl sm:text-3xl font-serif font-bold text-academic-900 mb-3">
            Sayfa Bulunamadı <span class="text-slate-400 font-light text-xl">/ Page Not Found</span>
        </h1>

        <p class="text-sm sm:text-base text-slate-600 max-w-lg mb-8 leading-relaxed">
            Aradığınız sayfa taşınmış, güncellenmiş veya bağlantısı değişmiş olabilir. Aşağıdaki hızlı bağlantıları kullanarak dilediğiniz içeriğe kolayca ulaşabilirsiniz.
        </p>

        <!-- Quick Links Cards -->
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 w-full text-left mb-10">
            <a href="/yazilar/" class="group p-5 bg-white rounded-xl border border-slate-200 hover:border-academic-700 shadow-xs hover:shadow transition">
                <div class="flex items-center space-x-3 mb-2">
                    <div class="w-8 h-8 rounded-lg bg-academic-50 text-academic-700 flex items-center justify-center text-sm group-hover:bg-academic-700 group-hover:text-white transition">
                        <i class="fa-solid fa-newspaper"></i>
                    </div>
                    <div>
                        <h2 class="font-serif font-bold text-sm text-slate-900 group-hover:text-academic-700 transition">Bilimsel Yazılar</h2>
                        <span class="text-[11px] text-slate-400">Scientific Articles</span>
                    </div>
                </div>
                <p class="text-xs text-slate-600">GLP-1, aralıklı açlık, obezite ve metabolizma incelemeleri.</p>
            </a>

            <a href="/en/articles/" class="group p-5 bg-white rounded-xl border border-slate-200 hover:border-academic-700 shadow-xs hover:shadow transition">
                <div class="flex items-center space-x-3 mb-2">
                    <div class="w-8 h-8 rounded-lg bg-academic-50 text-academic-700 flex items-center justify-center text-sm group-hover:bg-academic-700 group-hover:text-white transition">
                        <i class="fa-solid fa-globe"></i>
                    </div>
                    <div>
                        <h2 class="font-serif font-bold text-sm text-slate-900 group-hover:text-academic-700 transition">English Articles</h2>
                        <span class="text-[11px] text-slate-400">Translations & Essays</span>
                    </div>
                </div>
                <p class="text-xs text-slate-600">English scientific reviews and metabolic literature analyses.</p>
            </a>

            <a href="/#teaching" class="group p-5 bg-white rounded-xl border border-slate-200 hover:border-academic-700 shadow-xs hover:shadow transition">
                <div class="flex items-center space-x-3 mb-2">
                    <div class="w-8 h-8 rounded-lg bg-academic-50 text-academic-700 flex items-center justify-center text-sm group-hover:bg-academic-700 group-hover:text-white transition">
                        <i class="fa-solid fa-book-open"></i>
                    </div>
                    <div>
                        <h2 class="font-serif font-bold text-sm text-slate-900 group-hover:text-academic-700 transition">Dersler & Sunumlar</h2>
                        <span class="text-[11px] text-slate-400">University Courses</span>
                    </div>
                </div>
                <p class="text-xs text-slate-600">Akdeniz Üniversitesi ders notları ve interaktif slaytlar.</p>
            </a>

            <a href="/" class="group p-5 bg-white rounded-xl border border-slate-200 hover:border-academic-700 shadow-xs hover:shadow transition">
                <div class="flex items-center space-x-3 mb-2">
                    <div class="w-8 h-8 rounded-lg bg-academic-50 text-academic-700 flex items-center justify-center text-sm group-hover:bg-academic-700 group-hover:text-white transition">
                        <i class="fa-solid fa-house"></i>
                    </div>
                    <div>
                        <h2 class="font-serif font-bold text-sm text-slate-900 group-hover:text-academic-700 transition">Ana Sayfa</h2>
                        <span class="text-[11px] text-slate-400">Academic Homepage</span>
                    </div>
                </div>
                <p class="text-xs text-slate-600">Akademik biyografi, yayınlar ve araştırma projeleri.</p>
            </a>
        </div>

        <div class="pt-4 border-t border-slate-200 w-full flex flex-col sm:flex-row items-center justify-between text-xs text-slate-500 gap-3">
            <span>Sorularınız veya kırık bir bağlantıyı bildirmek için:</span>
            <a href="mailto:canerozyildirim@akdeniz.edu.tr" class="font-medium text-academic-700 hover:text-academic-900 underline flex items-center space-x-1">
                <i class="fa-regular fa-envelope"></i>
                <span>canerozyildirim@akdeniz.edu.tr</span>
            </a>
        </div>
    </main>

    <!-- Footer -->
    <footer class="bg-academic-900 text-slate-400 py-6 border-t border-academic-800 text-center text-xs">
        <div class="max-w-4xl mx-auto px-4">
            <p>© 2026 Dr. Caner ÖZYILDIRIM. Bütün Hakları Saklıdır.</p>
        </div>
    </footer>
</body>
</html>"""

def main():
    print("🚀 Building Academic Website...")
    generate_redirect_files()
    
    # 1. Build TR site -> index.html
    tr_html = generate_html("tr")
    with open(BASE_DIR / "index.html", "w", encoding="utf-8") as f:
        f.write(tr_html)
    print("  ✅ Turkish site compiled: index.html")
    
    # 2. Build TR course pages -> dersler/*.html
    tr_teaching = load_section_items(CONTENT_DIR / "tr", "teaching")
    dersler_dir = BASE_DIR / "dersler"
    dersler_dir.mkdir(exist_ok=True)
    for c in tr_teaching:
        fname = c.get("_filename", "course.md").replace(".md", ".html")
        chtml = generate_single_course_html(c, "tr")
        with open(dersler_dir / fname, "w", encoding="utf-8") as f:
            f.write(chtml)
    print(f"  ✅ {len(tr_teaching)} Turkish course detail pages generated in dersler/")

    # 2.5 Build TR article pages -> yazilar/*.html
    tr_articles = load_section_items(CONTENT_DIR / "tr", "articles")
    yazilar_dir = BASE_DIR / "yazilar"
    yazilar_dir.mkdir(exist_ok=True)
    local_tr_articles = [a for a in tr_articles if a.get("is_local")]
    for a in local_tr_articles:
        fname = f"{a['slug']}.html"
        ahtml = generate_single_article_html(a, "tr", all_articles=local_tr_articles)
        with open(yazilar_dir / fname, "w", encoding="utf-8") as f:
            f.write(ahtml)
    print(f"  ✅ {len(local_tr_articles)} Turkish article detail pages generated in yazilar/")
    
    # 2.6 Build TR articles list page & RSS feed -> yazilar/index.html, yazilar/feed.xml
    tr_list_html = generate_articles_list_html(tr_articles, "tr")
    with open(yazilar_dir / "index.html", "w", encoding="utf-8") as f:
        f.write(tr_list_html)
    tr_feed_xml = generate_rss_feed(tr_articles, "tr")
    with open(yazilar_dir / "feed.xml", "w", encoding="utf-8") as f:
        f.write(tr_feed_xml)
    print("  ✅ Turkish articles list & RSS feed generated: yazilar/index.html, yazilar/feed.xml")
    
    # 3. Build EN site -> en/index.html
    en_dir = BASE_DIR / "en"
    en_dir.mkdir(exist_ok=True)
    en_html = generate_html("en")
    with open(en_dir / "index.html", "w", encoding="utf-8") as f:
        f.write(en_html)
    print("  ✅ English site compiled: en/index.html")
    
    # 4. Build EN course pages -> en/courses/*.html
    en_teaching = load_section_items(CONTENT_DIR / "en", "teaching")
    en_courses_dir = en_dir / "courses"
    en_courses_dir.mkdir(exist_ok=True)
    for c in en_teaching:
        fname = c.get("_filename", "course.md").replace(".md", ".html")
        chtml = generate_single_course_html(c, "en")
        with open(en_courses_dir / fname, "w", encoding="utf-8") as f:
            f.write(chtml)
    print(f"  ✅ {len(en_teaching)} English course detail pages generated in en/courses/")

    # 4.5 Build EN article pages -> en/articles/*.html
    en_articles = load_section_items(CONTENT_DIR / "en", "articles")
    en_articles_dir = en_dir / "articles"
    en_articles_dir.mkdir(exist_ok=True)
    local_en_articles = [a for a in en_articles if a.get("is_local")]
    for a in local_en_articles:
        fname = f"{a['slug']}.html"
        ahtml = generate_single_article_html(a, "en", all_articles=local_en_articles)
        with open(en_articles_dir / fname, "w", encoding="utf-8") as f:
            f.write(ahtml)
    print(f"  ✅ {len(local_en_articles)} English article detail pages generated in en/articles/")
    
    # 4.6 Build EN articles list page & RSS feed -> en/articles/index.html, en/articles/feed.xml
    en_list_html = generate_articles_list_html(en_articles, "en")
    with open(en_articles_dir / "index.html", "w", encoding="utf-8") as f:
        f.write(en_list_html)
    en_feed_xml = generate_rss_feed(en_articles, "en")
    with open(en_articles_dir / "feed.xml", "w", encoding="utf-8") as f:
        f.write(en_feed_xml)
    print("  ✅ English articles list & RSS feed generated: en/articles/index.html, en/articles/feed.xml")
    
    # 4.7 Build 404 page -> 404.html
    with open(BASE_DIR / "404.html", "w", encoding="utf-8") as f:
        f.write(generate_404_html())
    print("  ✅ Bilingual 404 page generated: 404.html")
    
    # 5. Generate XML Sitemap & robots.txt for Google Search Console
    generate_sitemap_and_robots(tr_teaching, en_teaching, local_tr_articles, local_en_articles)
    
    print("🎉 All bilingual sites compiled successfully from Obsidian markdown!")

if __name__ == "__main__":
    main()
