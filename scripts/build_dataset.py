"""Build the 50-resume dataset, balanced over 3 input types x 3 layouts.

Usage: python scripts/build_dataset.py <data_dir>
Reads  <data_dir>/external/{reactive-resume-samples,resume-parsing-vision}
Writes <data_dir>/resumes/<input type>/<layout> (ready files; folders for scans and photos are
created empty), <data_dir>/to_print/{SCAN,CHUP_ANH} (originals to print)
and prints the manifest as JSON.
Needs: pillow img2pdf weasyprint pypdf, plus pdftoppm.
"""
import json
import re
import subprocess
import sys
from datetime import date
from html import escape
from pathlib import Path

import img2pdf
from pypdf import PdfReader
from weasyprint import HTML

# (input type, how the file is made, layout, source, pages)
#   source "rr:<template>"        Reactive-Resume sample PDF, used as is
#   source "rpv:<id>"             resume-parsing-vision page images, used as is
#   source "<style>:<id>"         resume-parsing-vision content in one of our templates
SPEC = [
    # text PDF: 6 single-column, 6 multi-column, 5 designed
    *[("text", "file", "single-column", f"rr:{t}", 1) for t in ("bronzor", "scizor", "persian", "meowth")],
    ("text", "file", "single-column", "plain:r00002", 2),
    ("text", "file", "single-column", "plain:r00004", 2),
    ("text", "file", "multi-column", "rr:azurill", 1),
    ("text", "file", "multi-column", "rr:leafish", 1),
    *[("text", "file", "multi-column", f"rail:{k}", 2) for k in ("r00005", "r00008", "r00006", "r00015")],
    *[("text", "file", "designed", f"rr:{t}", 1) for t in ("chikorita", "lapras", "porygon")],
    ("text", "file", "designed", "banner:r00014", 2),
    ("text", "file", "designed", "dark:r00044", 2),
    # scanned PDF: 6 single-column, 5 multi-column, 6 designed
    ("scan", "scan", "single-column", "rr:onyx", 1),
    ("scan", "scan", "single-column", "rr:rhyhorn", 1),
    ("scan", "scan", "single-column", "rpv:r00054", 1),
    ("scan", "scan", "single-column", "rpv:r00113", 1),
    ("scan", "scan", "single-column", "rpv:r00060", 2),
    ("scan", "scan", "single-column", "rpv:r00177", 2),
    ("scan", "scan", "multi-column", "rpv:r00385", 1),
    ("scan", "scan", "multi-column", "rpv:r00127", 1),
    *[("scan", "scan", "multi-column", f"rpv:{k}", 2) for k in ("r00067", "r00106", "r00165")],
    *[("scan", "scan", "designed", f"rr:{t}", 1) for t in ("gengar", "glalie", "ditgar")],
    ("scan", "scan", "designed", "banner:r00045", 1),
    ("scan", "scan", "designed", "banner:r00026", 2),
    ("scan", "scan", "designed", "dark:r00086", 2),
    # image: 5 single-column, 6 multi-column, 5 designed; 6 digital PNG and 10 phone photos
    ("image", "png", "single-column", "rr:smeargle", 1),
    ("image", "png", "single-column", "rpv:r00163", 1),
    ("image", "png", "multi-column", "rpv:r00520", 1),
    ("image", "png", "multi-column", "rpv:r00540", 1),
    ("image", "png", "designed", "rr:ditto", 1),
    ("image", "png", "designed", "dark:r00046", 1),
    ("image", "photo", "single-column", "rr:kakuna", 1),
    ("image", "photo", "single-column", "rpv:r00307", 1),
    ("image", "photo", "single-column", "rpv:r00503", 1),
    *[("image", "photo", "multi-column", f"rpv:{k}", 1) for k in ("r00146", "r00192", "r00228", "r00039")],
    ("image", "photo", "designed", "rr:pikachu", 1),
    ("image", "photo", "designed", "banner:r00073", 1),
    ("image", "photo", "designed", "dark:r00093", 1),
]

# Our templates differ in layout, section titles, section order and date format.
STYLES = {
    "plain": dict(date="%m/%Y", titles=dict(about="Profile", exp="Work History", proj="Selected Projects", edu="Academic Background", skills="Technical Skills", cert="Licenses & Certifications", lang="Languages")),
    "rail": dict(date="%b %Y", titles=dict(about="About Me", exp="Employment", proj="Projects", edu="Education", skills="Core Skills", cert="Credentials", lang="Languages")),
    "banner": dict(date="%Y-%m", titles=dict(about="Summary", exp="Professional Experience", proj="Key Projects", edu="Education & Training", skills="Tools & Technologies", cert="Certifications", lang="Languages")),
    "dark": dict(date="%B %Y", titles=dict(about="Hello!", exp="Where I've Worked", proj="Things I've Built", edu="Studies", skills="Toolbox", cert="Certificates", lang="I Speak")),
}
CSS = {
    "plain": "body{font-family:serif} h1{text-align:center;margin:0} .sub,.contact{text-align:center} h2{font-size:1.15em;font-variant:small-caps;border-bottom:1px solid #000}",
    "rail": "body{font-family:sans-serif} h1,h2{color:#1d5c4d} h1{margin:0} h2{font-size:1.1em;text-transform:uppercase} aside{float:right;width:30%;background:#e3efe9;padding:8px} main{margin-right:36%}",
    "banner": "body{font-family:sans-serif} header{background:#27364f;color:#fff;padding:14px 18px} h1{margin:0} h2{font-size:1.1em;color:#b3471d} .e{border-left:3px solid #b3471d;padding-left:10px} .skills{column-count:3}",
    "dark": "@page{margin:14mm 0;background:linear-gradient(to right,#3b2a4d 33%,#fff 33%)} body{font-family:sans-serif} "
            "aside{float:left;width:27%;padding:0 3% 0 5%;color:#fff} aside h2{color:#f2b84b} main{margin:0 6% 0 38%} h1{margin:0;line-height:1.15} "
            "h2{font-size:1.15em;color:#3b2a4d} .contact div{font-size:.68em;overflow-wrap:anywhere} .skills div{display:inline-block;border:1px solid #f2b84b;border-radius:8px;padding:1px 6px;margin:2px}",
}


def render(g, style, size):
    st = STYLES[style]

    def e(s):
        return escape(str(s or ""))

    def d(s):
        return date.fromisoformat(s).strftime(st["date"]) if s else "Present"

    def sec(k, body):
        return f"<section><h2>{e(st['titles'][k])}</h2>{body}</section>" if body else ""

    exp = "".join(f"<div class=e><b>{e(x['job'])}</b>, {e(x['company_name'])} <i>({d(x['date_from'])} – {d(x['date_to'])})</i><p>{e(x['description'])}</p></div>" for x in g["experiences"] or [])
    edu = "".join(f"<div class=e><b>{e(x['degree'])}, {e(x['programme'])}</b><br>{e(x['name'])}, {e(x['location'])} ({x['date_from'][:4]} – {x['date_to'][:4] if x['date_to'] else 'Present'})</div>" for x in g["educations"] or [])
    proj = "".join(f"<div class=e><b>{e(x['title'])}</b><p>{e(x['summary'])}</p></div>" for x in g["projects"] or [])
    cert = "".join(f"<div class=e>{e(x['certificate_name'])}</div>" for x in g["certificates"] or [])
    names = [e(x["skill_name"]) for x in g["skills"] or []]
    skills = f"<p>{', '.join(names)}</p>" if style == "plain" else "<div class=skills>" + " ".join(f"<div>{n}</div>" for n in names) + "</div>"
    lang = "".join(f"<div>{e(x['language_name'])}</div>" for x in g["languages"] or [])
    a = g["address"] or {}
    country = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", a.get("country_name") or "")
    contact = [e(g["email"]), e(g["phone"]), ", ".join(filter(None, [e(a.get("region_name")), e(country)]))]
    title = f"<h1>{e(g['first_name'])} {e(g['last_name'])}</h1><div class=sub>{e(g['desired_position'])}</div>"
    s = {"about": sec("about", f"<p>{e(g['about'])}</p>" if g["about"] else ""), "exp": sec("exp", exp),
         "edu": sec("edu", edu), "proj": sec("proj", proj), "cert": sec("cert", cert),
         "skills": sec("skills", skills if names else ""), "lang": sec("lang", lang)}
    head = f"<header>{title}<div class=contact>{' | '.join(contact)}</div></header>"
    if style == "rail":
        body = f"{head}<aside>{s['skills']}{s['cert']}{s['lang']}</aside><main>{s['about']}{s['exp']}{s['proj']}{s['edu']}</main>"
    elif style == "dark":
        side = "".join(f"<div>{c}</div>" for c in contact)
        body = f"<aside>{title}<h2>Contact</h2><div class=contact>{side}</div>{s['skills']}{s['lang']}{s['cert']}</aside><main>{s['about']}{s['exp']}{s['edu']}{s['proj']}</main>"
    elif style == "banner":
        body = head + "".join(s[k] for k in ("about", "skills", "exp", "proj", "edu", "cert", "lang"))
    else:
        body = head + "".join(s[k] for k in ("about", "edu", "exp", "proj", "skills", "cert", "lang"))
    css = (f"@page{{size:A4;margin:17mm}} body{{margin:0;font-size:{size}pt;line-height:1.45}} p{{margin:3px 0 8px}} "
           ".e{margin-bottom:7px;break-inside:avoid} h2{break-after:avoid} ") + CSS[style]
    return HTML(string=f"<html><head><title>Resume</title><style>{css}</style></head><body>{body}</body></html>").render()


def fit(g, style, pages):
    """Largest font that gives exactly `pages` pages, so the last page is not near-empty."""
    for half_pt in range(25, 15, -1):
        doc = render(g, style, half_pt / 2)
        if len(doc.pages) == pages:
            return doc.write_pdf()
    raise SystemExit(f"{g['last_name']} ({style}): cannot fit {pages} page(s)")


def main(data):
    data = Path(data)
    rr, rpv = data / "external/reactive-resume-samples", data / "external/resume-parsing-vision"
    recs = {}
    for split in ("train", "validation", "test"):
        for line in open(rpv / f"labels/{split}.jsonl"):
            r = json.loads(line)
            recs[r["sample_id"]] = r | {"dir": rpv / "png" / split}
    rr_people = {x["template"]: x["basics"] for x in json.load(open(rr / "labels/shipped-import.json"))}
    folder = {"text": "text_pdf", "scan": "scanned_pdf", "image": "image"}
    printed = {"scan": data / "to_print/SCAN", "photo": data / "to_print/CHUP_ANH"}
    # Source page 2 starts at the paper edge; a border keeps printers from cutting it off.
    a4 = img2pdf.get_layout_fun((img2pdf.mm_to_pt(210), img2pdf.mm_to_pt(297)), border=(img2pdf.mm_to_pt(10), img2pdf.mm_to_pt(10)), fit=img2pdf.FitMode.into)

    manifest = []
    for i, (kind, how, layout, source, pages) in enumerate(SPEC, 1):
        style, key = source.split(":")
        rid = f"resume_{i:03d}"
        if style == "rr":
            pdf, who, role = (rr / f"pdf/{key}.pdf").read_bytes(), rr_people[key]["name"], rr_people[key]["headline"]
        else:
            g = recs[key]["ground_truth"]
            who, role = f"{g['first_name']} {g['last_name']}", g["desired_position"]
            images = [(recs[key]["dir"] / f).read_bytes() for f in recs[key]["image_files"]]
            assert style != "rpv" or len(images) == pages, source
            pdf = img2pdf.convert(images, layout_fun=a4) if style == "rpv" else fit(g, style, pages)
        final = Path("resumes", folder[kind], layout, f"{rid}.{dict(png='png', photo='jpg').get(how, 'pdf')}")
        path = printed[how] / f"{rid}.pdf" if how in printed else data / final
        for p in (path, data / final):
            p.parent.mkdir(parents=True, exist_ok=True)
        if how == "png" and style == "rpv":
            path.write_bytes(images[0])
        elif how == "png":
            subprocess.run(["pdftoppm", "-r", "150", "-png", "-singlefile", "-", str(path.with_suffix(""))], input=pdf, check=True)
        else:
            path.write_bytes(pdf)
            assert len(PdfReader(path).pages) == pages, source
        manifest.append(dict(id=rid, file=str(final), type=kind, how=how, layout=layout, source=source, pages=pages, name=who, role=role))
    assert len({m["name"] for m in manifest}) == len(manifest) == 50
    json.dump(manifest, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
