"""Size in the reference screenshot's 588-wide coordinates, then render at delivery size."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageFilter




S=4
# From the outer ranges of both lobes of Photo 2 at each of its 94 scanlines.
def bubble(lines, scale=1080/588.):
    if len(lines) != 2 or any(not line.strip() for line in lines):
        raise ValueError("Supply two nonempty lines for this measured hook preset")
    font=ImageFont.truetype(str(Path(__file__).parent/'fonts'/'Inter.ttf'),128)
    font.set_variation_by_axes([32,850])
    masks=[]
    for text in lines:
        m=Image.new('L',(4000,220));d=ImageDraw.Draw(m);d.text((4,2),text,font=font,fill=255)
        m=m.crop(m.getbbox())
        m=m.resize((round(m.width*.251*S),round(m.height*.254*S)),Image.Resampling.LANCZOS)
        masks.append(m.filter(ImageFilter.GaussianBlur(.45*S)))
    widths=[m.width/S+pad for m,pad in zip(masks,(36,29))]
    # Holding 15px horizontal breathing room on both sides, the upper word run
    # and its padding define the first lobe. The shoulder rolls into the second.
    w=max(widths)+3; h=94
    img=Image.new('RGBA',(round(w*S),h*S))
    # Row edges measured from the short upper corners and rounded inward shoulder.
    for sy in range(img.height):
        y=(sy+.5)/S
        row=y if widths[0]>=widths[1] else h-y
        upper,lower=max(widths),min(widths)
        if row<8: width=upper-2*(8-(max(0,64-(row-8)**2))**.5)
        elif row<49:width=upper
        elif row<57:width=upper-2*(8-(max(0,64-(row-49)**2))**.5)
        elif row<65:width=lower+2*(8-(max(0,64-(row-65)**2))**.5)
        elif row<86:width=lower
        else:width=lower-2*(8-(max(0,64-(row-86)**2))**.5)
        if 49<row<57:width=max(width,lower)
        if 57<=row<65:width=min(width,upper)
        shift=-3*max(0,min(1,(row-49)/16))
        tone=round(237+15*min(1,y/77))
        ImageDraw.Draw(img).line((round(((w-width)/2+shift)*S),sy,round(((w+width)/2+shift)*S)-1,sy),fill=(tone,tone,tone,255))
    for m,y in zip(masks,[16,53]):
        img.paste((5,5,5,255),((img.width-m.width)//2-round(3*S),round(y*S),(img.width-m.width)//2-round(3*S)+m.width,round(y*S)+m.height),m)
    return img.resize((round(img.width/S*scale),round(img.height/S*scale)),Image.Resampling.LANCZOS)
