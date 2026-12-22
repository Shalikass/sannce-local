"""Small, in-memory detector. Coordinates are percentages of the source frame."""
from io import BytesIO
from PIL import Image, ImageChops, ImageDraw, ImageFilter

def rectangle(size, zone):
    width, height = size
    l, t, r, b = zone
    box = (round(width*l/100), round(height*t/100),
           round(width*r/100), round(height*b/100))
    if not (0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height):
        raise ValueError("Invalid zone")
    return box

def compare(data, zone, previous):
    with Image.open(BytesIO(data)) as im:
        frame = im.crop(rectangle(im.size, zone)).convert("L").resize(
            (160, 90), Image.Resampling.BOX).filter(ImageFilter.GaussianBlur(1))
    if previous is None:
        return frame, None
    diff = ImageChops.difference(frame, previous)
    changed = sum(diff.histogram()[30:]) / 144
    return frame, changed

def photo(data, zone=None):
    with Image.open(BytesIO(data)) as im:
        rgb = im.convert("RGB")
    if zone:
        x,y,r,b = rectangle(rgb.size, zone)
        draw = ImageDraw.Draw(rgb)
        draw.rectangle((x,y,r-1,b-1), outline="#00ebad", width=4)
    out = BytesIO()
    rgb.save(out, "JPEG", quality=94)
    return out.getvalue()
