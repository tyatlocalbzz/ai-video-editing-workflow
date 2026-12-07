"""Source-anchored teaching inserts for the portrait renderer (30 fps)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from timeline import map_cues

FONT = Path(__file__).resolve().parents[1] / "hook/fonts/Inter.ttf"
ROW_WIDTH, ROW_HEIGHT = 820, 110  # virtual pixels on a 1080-wide canvas


def progress_row(label, value, active, accent):
    if not label.strip() or not 0 <= value <= 100:
        raise ValueError("Progress rows need a label and a percentage between zero and 100")
    scale = 2
    row = Image.new("RGBA", (ROW_WIDTH*scale, ROW_HEIGHT*scale))
    bounds = (8*scale, 4*scale, (ROW_WIDTH-8)*scale, (ROW_HEIGHT-12)*scale)
    shadow = ImageDraw.Draw(row)
    shadow.rounded_rectangle(bounds, radius=22*scale, fill=(0,0,0,90))
    row = row.filter(ImageFilter.GaussianBlur(5*scale))
    draw = ImageDraw.Draw(row)
    draw.rounded_rectangle(bounds, radius=22*scale, fill=(255,254,252,255))
    font = ImageFont.truetype(str(FONT),32*scale)
    font.set_variation_by_axes([32,600])
    number = ImageFont.truetype(str(FONT),38*scale)
    number.set_variation_by_axes([32,800])
    if draw.textlength(label,font=font) > 262*scale:
        raise ValueError("Shorten the row label to keep the meter and value legible")
    cy = 51*scale
    draw.text((39*scale,cy),label,anchor="lm",font=font,fill="#181818")
    left, length = 315*scale, 313*scale
    radius = 8*scale
    draw.rounded_rectangle((left,cy-radius,left+length,cy+radius),radius=radius,fill="#E3E2DE")
    if value:
        right = left+round(length*value/100)
        draw.rounded_rectangle((left,cy-radius,right,cy+radius),radius=min(radius,(right-left)/2),
                               fill=accent if active else "#55565B")
    draw.text(((ROW_WIDTH-40)*scale,cy),f"{value:g}%",anchor="rm",font=number,fill="#181818")
    return row


def attach_visuals(cmd, graph, base, plan, folder, temp, first_input):
    """Add independent PNG layers below captions. Positions use 1080-reference units."""
    width = plan["width"]
    ratio = width / 1080
    spans = plan["ranges"]
    layers = []
    for cue in plan.get("visuals", []):
        start, end = cue["source_frames"]
        # Validate the whole cue before its individually delayed layers are mapped.
        if not map_cues(spans, [[start, end, True]]):
            continue
        kind = cue["kind"]
        if kind == "progress-comparison":
            rows = cue["rows"]
            if len(rows) != 2 or not start == rows[0]["at"] < rows[1]["at"] < end:
                raise ValueError("A progress comparison needs two ordered, source-timed updates")
            for index, row in enumerate(rows):
                art = progress_row(row["label"], row["percent"], index == 1, plan.get("accent", "#386859"))
                layers.append((art, ROW_WIDTH, cue["top"] + index*(ROW_HEIGHT-6), row["at"], end))
        elif kind == "artwork":
            with Image.open(folder / cue["png"]) as png:
                layers.append((png.convert("RGBA"), cue["width"], cue["top"], start, end))
        else:
            raise ValueError(f"Unsupported teaching visual: {kind}")

    next_input = first_input
    for index, (art, desired_width, top, start, end) in enumerate(layers):
        w = round(desired_width*ratio)
        if not 0 < w <= width:
            raise ValueError("Teaching visual outside output width")
        h = round(art.height*w/art.width)
        y = round(top*ratio)
        if y < 0 or y+h+8 > width*16//9:
            raise ValueError("Teaching visual outside output height")
        asset = temp / f"visual-{index}.png"
        art.resize((w,h), Image.Resampling.LANCZOS).save(asset)
        for first, last, _ in map_cues(spans, [[start,end,True]]):
            duration = last-first
            ease = min(6, duration//2)
            if ease < 1:
                raise ValueError("Visual needs at least two frames")
            cmd.extend(["-loop","1","-framerate","30","-i",str(asset)])
            plate, output = f"insert{next_input}", f"visual{next_input}"
            graph.append(f"[{next_input}:v]trim=end_frame={duration},format=rgba,"
                         f"fade=in:s=0:n={ease}:alpha=1,fade=out:s={duration-ease}:n={ease}:alpha=1,"
                         f"settb=1/30,setpts=PTS+{first}[{plate}]")
            # Keep the value stationary. Only the paper moves a few pixels on entry.
            shift = round(8*ratio)
            position = f"{y}+{shift}*pow(max(0,1-(n-{first})/{ease}),3)"
            graph.append(f"{base}[{plate}]overlay=x=(W-w)/2:y='{position}':"
                         f"enable='gte(n,{first})*lt(n,{last})':eof_action=pass:repeatlast=0[{output}]")
            base = f"[{output}]"
            next_input += 1
    return base
