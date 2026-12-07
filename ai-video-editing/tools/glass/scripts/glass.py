"""Live-footage black glass with semantic text rows."""
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

def smoothstep(value):
    value = min(1, max(0, value))
    return value * value * (3 - 2 * value)


def wrap(copy, face, width):
    words = copy.split()
    if not words:
        raise ValueError("Soft Frost text needs at least one word")
    lines = [words[0]]
    for word in words[1:]:
        joined = f"{lines[-1]} {word}"
        if face.getlength(joined) <= width:
            lines[-1] = joined
        else:
            lines.append(word)
    if any(face.getlength(line) > width for line in lines):
        raise ValueError("Soft Frost contains a word wider than the bubble")
    return lines


@lru_cache(maxsize=32)
def face(path, size, weight):
    font = ImageFont.truetype(str(path), size)
    font.set_variation_by_axes([weight])
    return font


def layout(content, settings):
    identity = content["kind"] == "lower_third"
    inset = settings["identity_pad_x"] if identity else settings["pad_x"]
    fields = [("name", content["text"].upper())] if identity else [("prompt", content["text"])]
    if identity and content.get("role"):
        fields.append(("role", content["role"]))
    lines = []
    path = Path(__file__).resolve().parents[1] / "assets/Montserrat.ttf"
    for role, text in fields:
        font = face(path, settings[role + "_size"], settings[role + "_weight"])
        for line in wrap(text, font, settings["max_width"] - 2*inset):
            lines.append((line, font, role))
    width = max(round(font.getlength(line)) for line, font, _ in lines) + 2*inset
    height = 2*settings["pad_y"] + settings["line_gap"]*(len(lines)-1)
    height += sum(font.getbbox(line, anchor="lt")[3] for line, font, _ in lines)
    x, y = settings["x"], settings["bottom"] - height
    if x < 0 or y < 0 or x+width > settings["frame_width"] or y+height > settings["frame_height"]:
        raise ValueError("Black glass text exceeds the frame")
    return (x,y,x+width,y+height), lines, inset, identity


def mix(a,b,f):
    return a+(b-a)*f[...,None]

def composite(im, panel, settings, elapsed, remaining):
    p = np.clip(elapsed/settings["entrance_seconds"],0,1)
    opacity = smoothstep(p*4)*smoothstep(remaining/settings["exit_seconds"])
    if not opacity:
        return
    box, lines, inset, identity = panel
    w,h = box[2]-box[0],box[3]-box[1]
    # A bead spreads from a fixed optical anchor. Its leading edge
    # relaxes once, while the type stays locked to its final coordinates.
    spread = 1-(1-p)**3.4
    recoil = np.sin(np.pi*np.clip((p-.42)/.58,0,1))**2
    width = round(h*.70+(w-h*.70)*spread+w*.014*recoil)
    height = round(h*(.70+.30*spread-.07*np.sin(np.pi*p)**2+.022*recoil))
    scale = settings["scale"]
    pad = max(1, round(29 * scale))
    x0 = box[0]+round((w-width)*.12)-pad
    y0 = box[1]+round((h-height)/2+5*scale*(1-p)**2)-pad
    tile = im.crop((x0,y0,x0+width+2*pad,y0+height+2*pad))
    src = np.array(tile,dtype='float32')
    y,x = np.indices(src.shape[:2],dtype='float32')
    cx,cy = x-pad-(width-1)/2,y-pad-(height-1)/2
    radius = min((23 if identity else 18)*scale, height*.24, width*.24)
    # Distance to a rounded rectangle and its outward surface normal.
    qx = abs(cx)-(width/2-radius)
    qy = abs(cy)-(height/2-radius)
    ox, oy = np.maximum(qx,0), np.maximum(qy,0)
    length = np.hypot(ox,oy)
    depth = radius-length-np.minimum(np.maximum(qx,qy),0)
    nx = np.sign(cx)*np.where(length>0,ox/np.maximum(length,.001),qx>qy)
    ny = np.sign(cy)*np.where(length>0,oy/np.maximum(length,.001),qy>=qx)
    bevel = min(13*scale,height*.16)
    u = np.clip(depth/bevel,0,1)
    # Rounded cross section bends rays strongest near the grazing edge.
    slope = (1-u)**1.6
    shift = scale*((17+11*np.sin(np.pi*p)**2)*slope + 2.1*np.exp(-np.maximum(depth,0)/(21*scale)))
    sx = np.clip(x-nx*shift-cx*.016,0,src.shape[1]-1.001)
    sy = np.clip(y-ny*shift-cy*.035,0,src.shape[0]-1.001)
    ix,iy = sx.astype(int),sy.astype(int)
    sampling = np.asarray(tile.filter(ImageFilter.GaussianBlur(1.6*scale)),dtype='float32')
    sampled = mix(mix(sampling[iy,ix],sampling[iy,ix+1],sx-ix),
                  mix(sampling[iy+1,ix],sampling[iy+1,ix+1],sx-ix),sy-iy)
    diffuse = np.array(tile.filter(ImageFilter.GaussianBlur(7*scale)),dtype='float32')
    body = mix(sampled,diffuse,.38*(1-slope))
    body = mix(body,np.array([20,23,27]),.73+.07*cy/height)
    key = np.clip(-.67*nx-.74*ny,0,1)
    bounce = np.clip(.8*nx+.6*ny,0,1)
    # Two separated reflections reveal the outside lip and the inner wall.
    travel = np.exp(-((cx/width+.52-.93*spread)/.22)**2)
    depth_px = depth/scale
    line = np.exp(-((depth_px-1.3)/1.25)**2)
    inner = np.exp(-((depth_px-6.4)/3.0)**2)
    body *= (1-.22*np.exp(-((depth_px-3.8)/2.25)**2)*(1-.65*key))[...,None]
    body = mix(body,np.array([255,255,255]),np.clip(.46*(line*(.15+.8*key+.52*bounce)+inner*(.29*bounce+.17*key)+.23*travel*line),0,.96))
    shadow = np.exp(-((np.maximum(-depth_px,0)-1)/6.7)**2)*np.clip(.09+.12*ny,0,1)
    shaded = src*(1-shadow[...,None]*opacity)
    alpha = np.clip(depth+.5,0,1)
    result = mix(shaded,body,alpha*opacity)
    patch = Image.fromarray(np.uint8(np.clip(result,0,255)))
    lettering = Image.new('RGBA',patch.size)
    draw = ImageDraw.Draw(lettering)
    ty = box[1]+settings['pad_y']-y0
    for line,face,role in lines:
        reveal = smoothstep((elapsed-settings["entrance_seconds"]-.04-(.12 if role == "role" else 0))/.20)*smoothstep(remaining/.16)
        ink_color = (219,219,217) if role == "role" else (249,248,245)
        draw.text((box[0]+inset-x0,ty),line,font=face,anchor='lt',
                  fill=(*ink_color,round(255*reveal)))
        ty += face.getbbox(line,anchor='lt')[3]+settings['line_gap']
    lettering.putalpha(Image.fromarray(np.uint8(np.asarray(lettering.getchannel('A'))*alpha)))
    patch.paste(lettering,(0,0),lettering)
    im.paste(patch,(x0,y0))


def sound_samples(kind, rate, settings):
    duration = .128 if kind == "tap" else .16
    t = np.arange(round(duration*rate)) / rate
    rng = np.random.default_rng(214 if kind == "tap" else 125)
    noise = rng.standard_normal(len(t))
    # Filtered noise gives the motion and contact a soft, continuous texture.
    def lowpass(hz):
        width = max(1, round(rate/hz))
        return np.convolve(noise, np.ones(width)/width, mode="same")
    texture = lowpass(1750) - lowpass(430)
    if kind == "tap":
        body = np.sin(2*np.pi*410*t) + .37*np.sin(2*np.pi*830*t) + .18*np.sin(2*np.pi*1400*t)
        profile = (body+.45*texture)*(1-np.exp(-t/.003))*np.exp(-t/.024)
    else:
        profile = texture*np.sin(np.pi*t/duration)**2
    fade = min(round(.012*rate), len(t))
    profile[-fade:] *= np.linspace(1, 0, fade)
    peak = 10**(settings[f"{kind}_peak_db"]/20)
    return (profile*(peak/max(abs(profile)))).astype(np.float32)


def settings_for(size, placement=None):
    width, height = size
    scale = min(width, height)/1080
    reference = dict(name_size=59, role_size=34, prompt_size=44, line_gap=16,
                     pad_x=43, identity_pad_x=58, pad_y=23, x=84, max_width=830)
    placement = placement or {}
    unknown = set(placement) - {"x", "bottom_margin", "max_width"}
    if unknown:
        raise ValueError(f"Unknown placement keys: {sorted(unknown)}")
    reference.update({k:v for k,v in placement.items() if k != "bottom_margin"})
    pixels = {k:round(v*scale) for k,v in reference.items()}
    pixels["max_width"] = min(pixels["max_width"], width-pixels["x"])
    return dict(pixels, bottom=height-round(placement.get("bottom_margin",58)*scale),
                frame_width=width, frame_height=height, scale=scale, name_weight=800,
                prompt_weight=400, role_weight=400, entrance_seconds=.60, exit_seconds=.19,
                tap_peak_db=-31, brush_peak_db=-34)
