#!/usr/bin/env python3
# generate_site_catalog.py — generates standalone HTML report for merged_sites.tsv

import csv
import sys
import html
import json
import base64
import subprocess
from datetime import datetime
from pathlib import Path
import re
from typing import Dict, List, Tuple

from load_tablet_sites import day_of  # reads the date formats in Site_Date
from story_pages import STORY_SCRIPT, render_template, story_link

# village interview stories, keyed by site id (Record_No); see export_stories.py
STORIES: Dict[str, list] = {}


def has_story(row: dict) -> bool:
    return (row.get("id") or "") in STORIES


def toc_story_link(row: dict) -> str:
    return f' {story_link(row["id"], "story")}' if has_story(row) else ""


# --- Front/back matter

def read_snippet(path: str) -> str:
    """
    Read an HTML snippet from disk.
    If it contains <body>...</body>, extract body contents.
    """
    txt = Path(path).read_text(encoding="utf-8")
    m = re.search(r"<body[^>]*>(.*)</body>", txt, flags=re.IGNORECASE | re.DOTALL)
    if m:
        txt = m.group(1)
    return txt.strip()


def make_site_anchor(row: dict) -> str:
    raw = (row.get("id") or row.get("site_name_s") or "site").strip().lower()
    raw = re.sub(r"\s+", "-", raw)
    raw = re.sub(r"[^a-z0-9_-]+", "", raw)
    return "site-" + (raw or "site")


def render_front_matter() -> str:
    # title page, then intro, each separated by an explicit page break
    title_html = read_snippet("pipeline/title_page.html")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    title_html = title_html.replace("{DATE}", timestamp)
    intro_html = read_snippet("pipeline/introduction.html")
    return "\n".join([
        '<div class="front-matter">', title_html, '</div>',
        '<div class="page-break"></div>',
        '<div class="front-matter">', intro_html, '</div>',
        '<div class="page-break"></div>',
    ])


def render_index_by_year(rows: List[dict]) -> str:
    """
    Sites listed under the year they were recorded, in date order. Those whose
    date cannot be read come last.
    """
    years = {}
    for row in rows:
        site = (row.get("site_name_s") or "").strip() or "(Unnamed site)"
        day = day_of((row.get("site_date_s") or "").strip())
        key = (str(day.year), day.isoformat()) if day else ("Date unknown", "")
        years.setdefault(key[0], []).append((key[1], site.lower(), site, make_site_anchor(row), day))

    parts = ['<div class="index-section">',
             '<h1 class="sec-heading">Sites Surveyed by Year, in chronological order</h1>',
             '<dl class="index-dl">']
    for year in sorted(years):
        links = []
        for _, _, site, anchor, day in sorted(years[year], key=lambda x: x[:2]):
            when = f' <span class="alpha-date">({day.day} {day:%b})</span>' if day else ""
            links.append(f'<span class="year-entry"><a href="#{escape(anchor)}">{escape(site)}</a>{when}</span>')
        parts.append(f'<dt>{year} <span class="year-count">({len(links)} site{"s" if len(links) != 1 else ""})</span></dt>')
        parts.append(f'<dd>{" • ".join(links)}</dd>')
    parts += ['</dl>', '</div>']
    return "\n".join(parts)


def render_index(rows: List[dict]) -> str:
    """
    Index keyed by Closest River (nrprimrv_s), placed after the introduction.
    """
    idx = {}
    for row in rows:
        key = (row.get("nrprimrv_s") or "").strip() or "Unknown"
        site = (row.get("site_name_s") or "").strip() or "(Unnamed site)"
        anchor = make_site_anchor(row)
        idx.setdefault(key, []).append((site, anchor))

    for k in idx:
        idx[k].sort(key=lambda x: x[0].lower())
    keys = sorted(idx.keys(), key=lambda s: s.lower())

    parts = []
    parts.append('<div class="index-section">')
    parts.append('<h1 class="sec-heading">Sites by Closest River, in alphabetical order</h1>')
    parts.append('<dl class="index-dl">')
    for k in keys:
        parts.append(f'<dt>{escape(k)}</dt>')
        links = [f'<a href="#{escape(a)}">{escape(s)}</a>' for (s, a) in idx[k]]
        parts.append(f'<dd>{" • ".join(links)}</dd>')
    parts.append('</dl>')
    parts.append('</div>')
    return "\n".join(parts)


# --- Image popout overlay

IMG_POPUP_OVERLAY = """
<div id="imgPopup">
  <div class="img-popup-panel">
    <div class="img-popup-topbar">
      <div id="imgPopupTitle" style="font-weight:700;"></div>
      <div class="img-popup-close" onclick="hideImgPopup()">Close</div>
    </div>
    <div id="imgPopupGrid" class="img-popup-grid"></div>
  </div>
</div>
<script>
function hideImgPopup(){
  const o=document.getElementById("imgPopup");
  o.classList.remove("open");
  o.style.display="none";
  o.setAttribute("aria-hidden","true");
  document.getElementById("imgPopupGrid").innerHTML="";
}
function showImgPopupB64(title, itemsB64){
  const itemsJson = atob(itemsB64);
  const items = JSON.parse(itemsJson);

  const w = window.open("about:blank", "_blank");
  try { if(w) { w.opener = null; } } catch(e) {}
  if(!w){ return true; }

  const esc = (s)=>String(s||"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");

  let h = "";
  h += "<!DOCTYPE html><html><head><meta charset='utf-8'><title>"+esc(title)+"</title>";
  h += "<style>";
  h += "body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;margin:16px;}";
  h += "h1{font-size:18px;margin:0 0 12px 0;}";
  h += ".grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;}";
  h += "a{display:block;text-decoration:none;color:inherit;}";
  h += "img{width:100%;height:auto;border:1px solid #ccc;border-radius:2px;padding:2px;}";
  h += ".bar{display:flex;gap:16px;align-items:baseline;} button{font:inherit;cursor:pointer;}";
  h += "table{display:none;width:100%;border-collapse:collapse;font-size:11px;margin-top:4px;table-layout:fixed;}";
  h += "th,td{border:1px solid #ddd;padding:1px 4px;text-align:left;vertical-align:top;overflow-wrap:anywhere;}";
  h += "th{width:6.5em;background:#f4f4f4;} body.show-meta table{display:table;}";
  h += "</style></head><body>";
  h += "<div class='bar'><h1>"+esc(title)+"</h1>";
  h += "<button onclick='this.textContent=document.body.classList.toggle(`show-meta`)?`Hide metadata`:`Show metadata`'>Show metadata</button></div>";
  h += "<div class='grid'>";
  for(const it of items){
    const full = esc(it.full);
    const thumb = esc(it.thumb);
    const t = esc(it.title||"");
    const rows = [["Image Name", it.title]].concat(it.meta||[]);
    const hover = rows.map((r,i)=> i ? esc(r[0]+": "+r[1]) : t).join("&#10;").replace(/'/g,"&#39;");
    h += "<div><a href='"+full+"' target='_blank'><img src='"+thumb+"' title='"+hover+"'></a><table>";
    for(const r of rows){ h += "<tr><th>"+esc(r[0])+"</th><td>"+esc(r[1])+"</td></tr>"; }
    h += "</table></div>";
  }
  h += "</div></body></html>";

  w.document.open();
  w.document.write(h);
  w.document.close();
  return false;
}
document.addEventListener("keydown", function(e){ if(e.key==="Escape") hideImgPopup(); });
/* Ensure overlay is attached directly to <body> so it truly overlays */
document.addEventListener("DOMContentLoaded", function(){
  const o = document.getElementById("imgPopup");
  if(o && o.parentElement && o.parentElement !== document.body){
    document.body.appendChild(o);
  }
});
document.getElementById("imgPopup").addEventListener("click", function(e){
  if(e.target && e.target.id==="imgPopup"){ hideImgPopup(); }
});
</script>
"""

LEAFLET = """<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
 integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
 integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>"""

# === LABEL → FIELD MAPPING
label_to_field: Dict[str, str] = {
    # --- Site Info ---
    "Site Info": "heading",
    "Site:": "site_name_s",
    "Site shorthand:": "site_short_s",
    "Alternative name:": "alternative_s",
    "Description:": "sitedesc_s",
    "Date Recorded:": "year_recorded_s",
    "Visit date:": "site_date_s",
    "Access:": "acces_ss",
    "Nearest Village:": "vill_name_s",
    "District:": "district_s",
    "Province:": "province_s",
    "Country:": "country_s",
    "Ethnicity:": "ethnicity_s",
    "Revisited:": "revisited_s",
    "Closest River:": "nrprimrv_s",
    "Closest Stream:": "nrsecrv_s",
    "River proximity:": "env_contxt_s",
    "Survey team:": "river_team_s",
    "Visit Comments:": "visit_comm_s",
    "Excavation Priority:": "exc_pri_s",

    # --- Geographic Info ---
    "Geographic Info": "heading",
    "Latitude:": "point_y_s",
    "Longitude:": "point_x_s",
    "Length:": "dimena_s",
    "Length bearing:": "dimaorient_s",
    "Width:": "dimenb_s",
    "Width bearing:": "dimborient_s",
    "Depth:": "estdepth_s",
    "Time Spent:": "time_spent_s",
}

# One row per category: (category, [(label, field), ...], comments field). A field
# with no label is that category's ticked boxes.
SUMMARY: List[Tuple[str, List[Tuple[str, str]], str]] = [
    ("Site characteristics", [("", "site_characteristics_ss")], "site_comm_s"),
    ("Caves", [("", "caves_ss"),
               ("Floor", "cave_fl_s"),
               ("Mouth height", "cvmthht_s"),
               ("Mouth width", "cvmthwd_s"),
               ("Mouth direction", "cvmthdir_s"),
               ("Height above terrace (m)", "cvhtterr_s"),
               ("Moisture", "cavemoist_s"),
               ("Pictographs", "pictograph_s")], ""),
    ("Other conditions", [("", "other_conditions_ss")], "condcomm_s"),
    ("Disturbances", [("", "recent_disturbance_ss")], "distcomm_s"),
    ("Past site functions", [("", "past_site_functions_ss"),
                             ("Kiln type", "kiln_func_s"),
                             ("Rock art age", "rockartage_s")], "pastfcomm_s"),
    ("Environment", [("", "environment_ss"),
                     ("Vegetation", "natveg_s"),
                     ("Crops", "crops_s"),
                     ("Wild edible plants", "wldedpl_s"),
                     ("Industrial plants", "indplant_s"),
                     ("Fauna", "fauna_s")], "envcomm_s"),
    ("Artifacts", [("", "artifacts_present_ss"),
                   ("Other", "oth_art_s"),
                   ("Bag ID", "bag_id_s")], "artcomm_s"),
    ("Images", [("", "image_info_ss")], "imagecomm_s"),
]

# measurements where 0 means nothing was entered
BLANK_IF_ZERO = {"cvmthht_s", "cvmthwd_s", "cvhtterr_s", "dimaorient_s", "dimborient_s"}

# Image types (Map handled separately)
IMAGE_TYPES: List[Tuple[str, str]] = [
    ("General view", "General_view_THUMBNAILS_ss"),
    ("Environment", "Environment_THUMBNAILS_ss"),
    ("Feature", "Feature_THUMBNAILS_ss"),
    ("Artifacts on site", "Artifacts_on_site_THUMBNAILS_ss"),
    ("Action-process", "Action_process_THUMBNAILS_ss"),
    ("Studio bag shot", "Studio_bag_shot_THUMBNAILS_ss"),
    ("Studio artifact shot", "Studio_artifact_shot_THUMBNAILS_ss"),
    ("Miscellaneous", "Miscellaneous_THUMBNAILS_ss"),
    ("Speleothem", "Speleothem_THUMBNAILS_ss"),
    ("Documents", "Documents_THUMBNAILS_ss"),
    ("Misc", "Misc_THUMBNAILS_ss"),
    ("Artifacts", "Artifacts_THUMBNAILS_ss"),
    ("People", "People_THUMBNAILS_ss"),
]


def escape(s: str) -> str:
    return html.escape(s or "", quote=True)


def meta_value(value: str) -> str:
    """Escape a metadata value, showing the "dubious site" flag in red."""
    return escape(value).replace("dubious site", '<span class="dubious">dubious site</span>')


PHOTO_METADATA: Dict[str, list] = {}   # {image path: [[label, value], ...]}
# what photo-tagger and the cameras write; the first tag with a value wins
PHOTO_TAGS = (
    # shown in this order, after the file name and before the rating, camera and GPS
    ("Title", ("IFD0:XPTitle", "XMP-dc:Title")),
    ("Subject", ("IFD0:XPSubject",)),
    ("Author", ("IFD0:XPAuthor", "IFD0:Artist", "XMP-dc:Creator")),
    ("Comment", ("IFD0:XPComment", "ExifIFD:UserComment", "XMP-dc:Description")),
    ("Date taken", ("ExifIFD:DateTimeOriginal", "XMP-exif:DateTimeOriginal")),
)


RATING_TAGS = ("XMP-xmp:Rating", "IFD0:Rating")


def photo_fields(tags: dict) -> list:
    """[[label, value]] to show for one photo, from ExifTool's tags."""
    def text(tag):
        v = tags.get(tag, "")
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        return " ".join(str(v).split())

    fields = [[label, value] for label, names in PHOTO_TAGS
              if (value := next((text(t) for t in names if text(t)), ""))]
    for pair in fields:
        if pair[0] == "Date taken":     # 2026:12:03 09:16:17 -> 2026-12-03 09:16
            pair[1] = re.sub(r"^(\d{4}):(\d\d):(\d\d) (\d\d:\d\d).*", r"\1-\2-\3 \4", pair[1])
    # photo-tagger's 1 to 5 stars, out of five; unrated (or -1, rejected) is all
    # empty. A tooltip is plain text, and the emoji star is gold by itself.
    rating = next((text(t) for t in RATING_TAGS if text(t)), "")
    stars = int(rating) if rating in ("1", "2", "3", "4", "5") else 0
    fields.append(["Rating", "\u2b50" * stars + "\u2606" * (5 - stars)])
    make, model = text("IFD0:Make"), text("IFD0:Model")
    if make or model:
        fields.append(["Camera", model if model.lower().startswith(make.lower()) else f"{make} {model}".strip()])
    try:
        lat, lon = float(tags["Composite:GPSLatitude"]), float(tags["Composite:GPSLongitude"])
        if lat or lon:
            fields.append(["GPS", f"{lat:.5f}, {lon:.5f}"])
    except (KeyError, TypeError, ValueError):
        pass
    return fields


def read_photo_metadata(folder: str) -> dict:
    """{path below folder: fields}. Without ExifTool the catalog shows file names only."""
    wanted = [t for _, names in PHOTO_TAGS for t in names]
    wanted += [*RATING_TAGS, "IFD0:Make", "IFD0:Model", "Composite:GPSLatitude", "Composite:GPSLongitude"]
    try:
        run = subprocess.run(["exiftool", "-q", "-r", "-j", "-G1", "-n", *[f"-{t}" for t in wanted], "."],
                             cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace")
        found = json.loads(run.stdout or "[]")
    except (OSError, ValueError) as e:
        print(f"no photo metadata: {e}", file=sys.stderr)
        return {}
    return {tags["SourceFile"].removeprefix("./"): photo_fields(tags) for tags in found}


def hover_text(path: str) -> str:
    """The tooltip for a thumbnail: its name, then what is known about it."""
    lines = [get_filename(path)] + [f"{label}: {value}" for label, value in PHOTO_METADATA.get(path, [])]
    return "&#10;".join(escape(line) for line in lines)


def photo_order(path: str) -> tuple:
    """Best rated first, then by file name. An unrated photo counts as no stars."""
    stars = next((value.count("\u2b50") for label, value in PHOTO_METADATA.get(path, []) if label == "Rating"), 0)
    return -stars, get_filename(path).lower(), path


def build_image_url(path: str) -> str:
    if not path:
        return ""
    return f"{URL_PREFIX}{path}"


def get_thumb_list(raw: str) -> List[str]:
    if not raw:
        return []
    return [p.strip() for p in raw.split("|") if p.strip()]


def get_filename(path: str) -> str:
    if not path:
        return ""
    return path.replace("\\", "/").split("/")[-1]


def field_value(row: dict, field: str) -> str:
    v = (row.get(field) or "").strip()
    if field.endswith("_ss"):
        return ", ".join(part for part in v.split("|") if part)
    blank_zero = field in BLANK_IF_ZERO
    if field == "cvmthdir_s":   # 0 can mean north, if the mouth was measured at all
        blank_zero = not (field_value(row, "cvmthht_s") or field_value(row, "cvmthwd_s"))
    if blank_zero:
        try:
            return v if float(v) else ""
        except ValueError:
            return v
    return v


def render_summary(row: dict) -> str:
    """The ticked boxes, details and comments for each category, as one table."""
    body = []
    for category, fields, comment_field in SUMMARY:
        lines = []
        for label, field in fields:
            v = field_value(row, field)
            if v and label:
                lines.append(f"<div><span class='detail'>{escape(label)}:</span> {meta_value(v)}</div>")
            elif v:
                lines.append(f"<div>{meta_value(v)}</div>")
        comment = field_value(row, comment_field) if comment_field else ""
        if lines or comment:
            body.append(f"<tr><th class='meta-label'>{escape(category)}</th>"
                        f"<td class='meta-value'>{''.join(lines)}</td>"
                        f"<td class='meta-value'>{meta_value(comment)}</td></tr>")
    if not body:
        return ""
    return ('<table class="summary-table"><thead><tr><th></th><th>Characteristics</th>'
            f'<th>Comments</th></tr></thead><tbody>{"".join(body)}</tbody></table>')


def render_metadata_column(row: dict) -> str:
    sections = []
    current_heading = None
    current_rows: List[Tuple[str, str]] = []

    def flush():
        nonlocal current_heading, current_rows, sections
        if current_heading and current_rows:
            sections.append({"heading": current_heading, "rows": current_rows})
        current_heading = None
        current_rows = []

    for label, field in label_to_field.items():
        if field == "heading":
            flush()
            current_heading = label
            current_rows = []
            continue
        if not field:
            continue
        v = field_value(row, field)
        if not v and not (field == "vill_name_s" and has_story(row)):
            continue
        current_rows.append((label, v))

    flush()

    html_parts: List[str] = []

    for sec in sections:
        heading = sec["heading"]
        rows = sec["rows"]
        html_parts.append(f'<h3 class="sec-heading">{escape(heading)}</h3>')

        if heading == "Geographic Info":
            map_raw = (row.get("Map_THUMBNAILS_ss") or "").strip()
            thumbs = get_thumb_list(map_raw)
            map_thumb = thumbs[0] if thumbs else ""
            map_url = build_image_url(map_thumb)
            map_title = get_filename(map_thumb)

            lat = (row.get("point_y_s") or "").strip()
            lon = (row.get("point_x_s") or "").strip()
            have_coords = bool(lat and lon)
            have_3rdcol = bool(map_thumb or have_coords)

            meta_rows_html = []
            for label, value in rows:
                meta_rows_html.append(
                    "<tr>"
                    f"<th class='meta-label'>{escape(label)}</th>"
                    f"<td class='meta-value'>{meta_value(value)}</td>"
                    "</tr>"
                )
            meta_rows_str = "".join(meta_rows_html)

            html_parts.append('<table class="meta-table"><tbody><tr>')
            html_parts.append(
                "<td class='geo-meta-cell' colspan='2'>"
                "<table class='meta-table-inner'><tbody>"
                f"{meta_rows_str}"
                "</tbody></table>"
                "</td>"
            )

            if have_3rdcol:
                html_parts.append("<td class='geo-extra'>")
                if map_thumb:
                    html_parts.append(
                        f'<img src="{escape(map_url)}" '
                        f'title="{escape(map_title)}" '
                        'class="geo-map-thumb" />'
                    )
                if have_coords:
                    emb = (
                        f"https://www.google.com/maps?q={escape(lat)},"
                        f"{escape(lon)}&z=14&output=embed"
                    )
                    link = (
                        f"https://www.google.com/maps?q={escape(lat)},"
                        f"{escape(lon)}&z=14"
                    )
                    html_parts.append(
                        f'<iframe src="{emb}" class="geo-iframe" '
                        'loading="lazy"></iframe>'
                    )
                    html_parts.append(
                        f'<div><a href="{link}" target="_blank" '
                        'class="geo-link">Open in Google Maps</a></div>'
                    )
                html_parts.append("</td>")

            html_parts.append("</tr></tbody></table>")
        else:
            html_parts.append('<table class="meta-table"><tbody>')
            for label, value in rows:
                cell = meta_value(value)
                if label == "Nearest Village:" and has_story(row):
                    cell += " " + story_link(row["id"], "open story")
                html_parts.append(
                    "<tr>"
                    f"<th class='meta-label'>{escape(label)}</th>"
                    f"<td class='meta-value'>{cell}</td>"
                    "</tr>"
                )
            html_parts.append("</tbody></table>")

    html_parts.append(render_summary(row))
    return "\n".join(html_parts)


def render_images_column(row: dict) -> str:
    parts: List[str] = []

    for type_label, field_name in IMAGE_TYPES:
        raw = (row.get(field_name) or "").strip()
        thumbs = sorted(get_thumb_list(raw), key=photo_order)    # the first four are shown
        if not thumbs:
            continue

        # Build per-image thumb/full pairs for popup and linking
        items = []
        for t in thumbs:
            items.append({
                "thumb": build_image_url(t),
                "full": build_image_url(t),
                "title": get_filename(t),
                "meta": PHOTO_METADATA.get(t, [])
            })
        items_b64 = base64.b64encode(json.dumps(items).encode("utf-8")).decode("ascii")
        n_images = len(items)

        main = thumbs[0]
        extras = thumbs[1:4]  # up to 3 more
        main_url = build_image_url(main)
        main_title = hover_text(main)
        main_full = main_url

        parts.append('<div class="img-type-block">')
        site_name = (row.get("site_name_s") or "").strip()
        popup_title = f"{site_name}, {n_images} {type_label} images"

        parts.append(
            f'<div class="img-type-heading">{escape(type_label)}</div>'
            f'<div class="img-all-wrap">'
            f'<a href="#" class="img-all-link" '
            f'onclick="showImgPopupB64(\'{escape(popup_title)}\', \'{escape(items_b64)}\'); return false;">'
            f'all {n_images} images</a>'
        )

        # Main image (wrapped in a link to the full image)
        parts.append(
            f'<a href="{escape(main_full)}" target="_blank">'
            f'<img src="{escape(main_url)}" title="{main_title}" class="img-main" />'
            f'</a></div>'
        )

        # Extra thumbnails (also wrapped links)
        if extras:
            parts.append('<div class="img-small-row">')
            for i, t in enumerate(extras, start=1):
                url = build_image_url(t)
                title = hover_text(t)
                full_u = url
                parts.append(
                    f'<a href="{escape(full_u)}" target="_blank">'
                    f'<img src="{escape(url)}" title="{title}" class="img-small" />'
                    f'</a>'
                )
            parts.append("</div>")

        parts.append("</div>")  # end type block

    return "\n".join(parts)


def render_site_div(row: dict) -> str:
    site_name = escape(row.get("site_name_s", ""))
    anchor = make_site_anchor(row)
    meta_html = render_metadata_column(row)
    img_html = render_images_column(row)
    return f'''
<div class="site-card" id="{anchor}">
  <h2 class="site-title">{site_name}</h2>
  <div class="row-flex">
    <div class="col-left">{meta_html}</div>
    <div class="col-right">{img_html}</div>
  </div>
</div>
'''.strip()


def render_index_alpha(rows: List[dict]) -> str:
    """
    Index of sites in alphabetical order, rendered in as many columns as needed,
    with a maximum of 60 rows per column.
    Each entry: Site Name (link to article) + date the site was recorded (if any).
    """
    items = []
    for row in rows:
        site = (row.get("site_name_s") or "").strip() or "(Unnamed site)"
        anchor = make_site_anchor(row)

        raw = (row.get("site_date_s") or "").strip()
        day = day_of(raw)
        # show a date we cannot read as it is, rather than dropping it
        items.append((site, anchor, day.isoformat() if day else raw, toc_story_link(row)))

    items.sort(key=lambda x: x[0].lower())

    max_rows = 60
    ncols = max(1, (len(items) + max_rows - 1) // max_rows)

    cols = []
    for c in range(ncols):
        cols.append(items[c * max_rows:(c + 1) * max_rows])

    parts = []
    parts.append('<div class="index-section">')
    parts.append('<h1 class="sec-heading">Sites in alphabetical order</h1>')
    parts.append('<table class="alpha-index-table"><tr>')

    for col in cols:
        parts.append('<td class="alpha-index-col"><ul class="alpha-index-ul">')
        for site, anchor, recorded, story in col:
            site_link = f'<a href="#{escape(anchor)}">{escape(site)}</a>'
            date = f' <span class="alpha-date">({escape(recorded)})</span>' if recorded else ''
            tail = f' <span class="alpha-tail">{date.lstrip()}{story}</span>' if story else date
            parts.append(f'<li>{site_link}{tail}</li>')
        parts.append('</ul></td>')
    parts.append('</tr></table>')
    parts.append('</div>')
    return "\n".join(parts)


def render_all_sites_map(rows: List[dict]) -> str:
    """
    Full-page interactive map of ALL sites with coordinates (Leaflet + OSM tiles).
    Uses a <script type="application/json"> block to safely embed data (no quoting issues).
    """
    pts = []
    for row in rows:
        lat_raw = (row.get("point_y_s") or "").strip()
        lon_raw = (row.get("point_x_s") or "").strip()
        if not lat_raw or not lon_raw:
            continue
        try:
            lat = float(lat_raw)
            lon = float(lon_raw)
        except ValueError:
            continue

        site = (row.get("site_name_s") or "").strip() or "(Unnamed site)"
        anchor = make_site_anchor(row)
        pts.append({"site": site, "anchor": anchor, "lat": lat, "lon": lon})

    if not pts:
        return '<div class="index-section"><h1 class="sec-heading">All Sites Map</h1><p>No coordinates found.</p></div>'

    pts_json = json.dumps(pts)

    parts = []
    parts.append('<div class="index-section">')
    parts.append('<h1 class="sec-heading">All Sites Map</h1>')
    parts.append('<div class="map-note">Interactive map (pan/zoom). Markers link to the site entry and to Google Maps.</div>')
    parts.append('<div id="allSitesMap" class="all-sites-map"></div>')
    parts.append('<script id="all-sites-data" type="application/json">')
    parts.append(pts_json)
    parts.append('</script>')
    parts.append('<script>')
    parts.append("""
(function(){
  function init(){
    if(typeof L === "undefined"){ return; }
    var dataEl = document.getElementById("all-sites-data");
    if(!dataEl){ return; }
    var ALL_SITES = JSON.parse(dataEl.textContent);

    var map = L.map("allSitesMap", { zoomControl: true });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: '&copy; OpenStreetMap contributors'
    }).addTo(map);

    var bounds = [];
    for(var i=0;i<ALL_SITES.length;i++){
      var p = ALL_SITES[i];
      var ll = [p.lat, p.lon];
      bounds.push(ll);

      var g = "https://www.google.com/maps?q=" + p.lat + "," + p.lon + "&z=14";
      var html = ''
        + '<div style="font-weight:700; margin-bottom:4px;">' + p.site + '</div>'
        + '<div><a href="#' + p.anchor + '">Open in report</a></div>'
        + '<div><a href="' + g + '" target="_blank">Open in Google Maps</a></div>';

      L.marker(ll).addTo(map).bindPopup(html);
    }
    if(bounds.length){
      map.fitBounds(bounds, { padding: [20,20] });
    } else {
      map.setView([0,0], 2);
    }
  }
  if(document.readyState === "loading"){
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
""")
    parts.append('</script>')
    parts.append('</div>')
    return "\n".join(parts)


# the catalog covers Lao PDR; these sites stay in the database and the search index
NOT_IN_CATALOG = {"Thailand"}


def catalog_rows(rows):
    return [r for r in rows if (r.get("country_s") or "").strip() not in NOT_IN_CATALOG]


def main():
    if len(sys.argv) not in (3, 4, 5):
        print("Usage: python generate_site_catalog.py merged_sites.tsv <local|aws> [stories.json [derivatives]] > report.html",
              file=sys.stderr)
        sys.exit(1)

    global URL_PREFIX

    if 'local' in sys.argv[2].lower():
        URL_PREFIX = "http://mmap-sites.localhost:8000/mmap-images/"  # for local image server
    elif 'aws' in sys.argv[2].lower():
        URL_PREFIX = "https://mmap-sites.johnblowe.com/mmap-images/"  # for jbs aws instance
    else:
        print('second argument required: local or aws', file=sys.stderr)

    path = sys.argv[1]
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        rows = catalog_rows(reader)

    if len(sys.argv) >= 4:
        try:
            with open(sys.argv[3], encoding="utf-8") as f:
                STORIES.update(json.load(f))
        except (OSError, ValueError) as e:
            print(f"no story links: cannot read {sys.argv[3]}: {e}", file=sys.stderr)

    if len(sys.argv) == 5:
        PHOTO_METADATA.update(read_photo_metadata(sys.argv[4]))

    print("<!DOCTYPE html><html><head><meta charset='utf-8'>")
    print("<title>Site Report</title>")
    print(LEAFLET)
    print(r'''
<style>
body { font-family: -apple-system, Roboto, Arial, sans-serif; background: #f8f9fa; padding: 16px; font-size: 14px; }
.site-card { background: #fff; border: none; border-radius: 4px; padding: 12px; margin-bottom: 20px; box-shadow: 0 1px 2px rgba(0,0,0,0.03); }
.site-title { margin: 0 0 12px 0; font-size: 1.4rem; }
.row-flex { display: flex; gap: 16px; }
.col-left, .col-right { width: 50%; }
/* ----- Section Headings ----- */
.sec-heading { margin: 10px 0 4px 0; padding-bottom: 3px; border-bottom: 1px solid #ddd; font-size: 1.1rem; }
/* ----- Metadata tables ----- */
.meta-table { width: 100%; border-collapse: collapse; margin-bottom: 8px; }
.meta-table-inner { width: 100%; border-collapse: collapse; }
.meta-label { text-align: left; vertical-align: top; width: 40%; padding: 3px 4px; font-weight: 600; }
.meta-value { vertical-align: top; padding: 3px 4px; }
.summary-table { width: 100%; border-collapse: collapse; table-layout: fixed; margin: 10px 0 8px; font-size: 0.92em; }
.summary-table th, .summary-table td { border: 1px solid #ddd; padding: 3px 4px; text-align: left; vertical-align: top; overflow-wrap: anywhere; }
.summary-table thead th { background: #f4f4f4; font-weight: 600; }
.summary-table thead th:first-child, .summary-table .meta-label { width: 22%; }
.summary-table .detail { font-weight: 600; }
.dubious { color: #c00; font-weight: 600; }
/* ----- Geo section extras ----- */
.geo-meta-cell { vertical-align: top; padding-right: 6px; }
.geo-extra { vertical-align: top; width: 30%; padding-left: 6px; }
.geo-map-thumb { max-width: 130px; border: 1px solid #ccc; border-radius: 2px; padding: 2px; margin-bottom: 6px; }
.geo-iframe { width: 130px; height: 130px; border: 0; margin-bottom: 4px; }
.geo-link { font-size: 0.85rem; }
/* ----- Image column ----- */
.img-type-block { margin-bottom: 20px; }
.img-type-heading { font-weight: bold; margin-bottom: 4px; float: left; }
.img-main { width: 100%; height: auto; max-height: 500px; border: 1px solid #ccc; padding: 2px; border-radius: 2px; object-fit: contain; }
.img-small-row { margin-top: 6px; display: flex; gap: 6px; }
.img-small-row a { flex: 0 0 calc((100% - 12px)/3); max-width: calc((100% - 12px)/3); display: block; }
.img-small { width: 100%; max-width: 100%; border: 1px solid #ccc; border-radius: 2px; height: auto; padding: 2px; }
.img-all-wrap { text-align: right; margin-bottom: 4px; }
.story-link, .alpha-tail { white-space: nowrap; }
.year-entry { white-space: nowrap; }
.year-count { font-weight: 400; font-size: 0.85em; }
.all-sites-map { width: 100%; height: 75vh; min-height: 500px; border: 1px solid #ccc; }
.meta-value .story-link { margin-left: 2em; }
/* ----- Print / PDF optimization ----- */
@media print {
    .page-break { break-after: page; page-break-after: always; }
    .site-card { break-before: page; page-break-before: always; }
    .site-card:first-of-type { break-before: auto; page-break-before: auto; }
    @page { size: letter; margin: 0.5in; }
    body { background: #ffffff; padding: 0; font-size: 11px; }
    .site-card { box-shadow: none; border: none; margin-bottom: 10px; page-break-inside: avoid; }
    .row-flex { flex-direction: row; gap: 6px; }
    .col-left, .col-right { width: 50%; }
    .site-title { font-size: 1.0rem; margin-bottom: 6px; }
    .sec-heading { font-size: 0.9rem; margin: 4px 0 2px 0; padding-bottom: 1px; }
    .meta-label, .meta-value { padding: 1px 2px; font-size: 0.85em; }
    .meta-table { margin-bottom: 3px; }
    .summary-table { margin: 4px 0 3px; font-size: 0.82em; }
    .summary-table th, .summary-table td { padding: 1px 2px; }
    .geo-map-thumb { max-width: 90px; }
    .geo-iframe { display: none !important; }
    .story-link { display: none; }
    .all-sites-iframe { width: 1000px; max-width: 100%; height: 75vh; border: 0; display: block; margin: 0 auto; }
    .all-sites-map { width: 1000px; max-width: 100%; height: calc(100vh - 180px); min-height: 700px; border: 1px solid #ccc; margin: 0 auto; }
    .map-note { font-size: 0.95em; margin: 8px 0 10px 0; }
    .geo-link { display: block; font-size: 0.8rem; margin-top: 3px; text-decoration: underline; }
    .img-main { max-width: 100%; max-height: 5in; object-fit: contain; }
    .img-small-row { margin-top: 6px; display: flex; gap: 6px; }
    .img-small-row a { flex: 0 0 calc((100% - 12px)/3); max-width: calc((100% - 12px)/3); display: block; }
    .img-small { width: 100%; max-width: 100%; border: 1px solid #ccc; border-radius: 2px; height: auto; padding: 2px; }
    .img-type-block:nth-of-type(n+3) { display: none !important; }
    a { color: #000; text-decoration: underline; }
    }
</style>
''')
    print("</head><body>")
    print("<div style='max-width:1200px; margin:0 auto;'>")
    print(render_front_matter())
    print(render_index_by_year(rows))
    print(render_index(rows))
    print('<div class="page-break"></div>')
    print(render_all_sites_map(rows))
    print('<div class="page-break"></div>')
    print(render_index_alpha(rows))
    print('<div class="page-break"></div>')
    for row in rows:
        print(render_site_div(row))
        if has_story(row):
            print(render_template(row["id"], row.get("site_name_s", ""), STORIES[row["id"]]))
    print(IMG_POPUP_OVERLAY)
    print(STORY_SCRIPT)
    print("</div></body></html>")


if __name__ == "__main__":
    main()
