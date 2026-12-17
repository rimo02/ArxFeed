"""Bounded subprocess. Prefer embedded figures with a nearby numbered caption."""

import sys, json, io, re, base64, unicodedata


def terms(text):
    return set(re.findall(r"[a-z][a-z0-9-]{2,}",text.casefold())) - {
        "with","for","and","from","the","this","that","are","our","using","figure",
        "paper","model","models","proposed","approach","method","based","data","results"
    }


def relevance(cap,title,abstract):
    words=terms(cap)
    return (5*min(5,len(words & terms(title)))+
            min(7,len(words & terms(abstract)))+
            6*bool(re.search(r"architecture|overview|framework|pipeline|diagram|schematic",cap,re.I))-
            5*bool(re.search(r"ablation|hyperparameter|supplementary",cap,re.I)))


def extract(raw,title="",abstract=""):
    import pdfplumber

    pages = {}
    options = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for n, page in enumerate(pdf.pages[:32], 1):
            if max(page.width, page.height) > 1800 or min(page.width, page.height) < 90:
                continue
            lines = page.extract_text_lines(x_tolerance=1, return_chars=False)
            text = " ".join(
                unicodedata.normalize(
                    "NFKC", " ".join(l["text"] for l in lines)
                ).split()
            )
            if text:
                pages[str(n)] = text[:6500]
            for idx, line in enumerate(lines):
                if not re.match(r"^(Figure|Fig\.?)\s*\d+[.:\s]", line["text"], re.I):
                    continue
                cap = line["text"]
                if idx + 1 < len(lines) and lines[idx + 1]["top"] - line["bottom"] < 7:
                    cap += " " + lines[idx + 1]["text"]
                imgs = [
                    im
                    for im in page.images
                    if 0 <= line["top"] - im["bottom"] < 42
                    and im["width"] >= 100
                    and im["height"] >= 52
                    and im["x0"] - 55 <= line["x0"] <= im["x1"]
                ]
                if imgs:
                    im = max(imgs, key=lambda i: i["width"] * i["height"])
                    box = [im[k] for k in ("x0", "top", "x1", "bottom")]
                else:
                    # Vector diagrams bounded by the caption and preceding page body.
                    prior = [l for l in lines[:idx] if len(l["text"]) > 55]
                    top = prior[-1]["bottom"] + 3 if prior else 32
                    objs = [
                        o
                        for o in page.curves + page.rects + page.lines
                        if o["top"] >= top
                        and o["bottom"] <= line["top"]
                        and o["x1"] > 35
                    ]
                    if len(objs) < 8:
                        continue
                    box = [
                        min(o["x0"] for o in objs) - 10,
                        min(o["top"] for o in objs) - 14,
                        max(o["x1"] for o in objs) + 10,
                        line["top"] - 2,
                    ]
                    if box[3] - box[1] < 70 or box[2] - box[0] < 120:
                        continue
                box = [
                    max(0, box[0]),
                    max(0, box[1]),
                    min(page.width, box[2]),
                    min(page.height, box[3]),
                ]
                if box[2] <= box[0] or box[3] <= box[1]:
                    continue
                width,height=box[2]-box[0],box[3]-box[1]
                score = (relevance(cap,title,abstract) + min(3,width*height/22000)
                         - 5*(width/height>5 or height/width>3) - n/40)
                options.append((score, n, box, cap[:320]))
            page.close()
        result = dict(pages=pages)
        if options:
            _, n, box, cap = max(options)
            crop = pdf.pages[n - 1].crop(tuple(box)).to_image(resolution=165).original
            crop.thumbnail((1550, 1050))
            b = io.BytesIO()
            crop.save(b, format="PNG")
            result.update(
                figure=dict(page=n, caption=cap, box=box),
                image=base64.b64encode(b.getvalue()).decode(),
            )
        return result


if __name__ == "__main__":
    print(json.dumps(extract(sys.stdin.buffer.read(),*sys.argv[1:3])))
