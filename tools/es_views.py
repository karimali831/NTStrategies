"""Compact optional chart renderer for complete ES sessions."""
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
from es_session_discovery import five_minute_indicators


@lru_cache(None)
def font(size, bold=False):
    for face in (("DejaVuSans-Bold.ttf", "arialbd.ttf") if bold else
                 ("DejaVuSans.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(face, size)
        except OSError:
            pass
    return ImageFont.load_default()


def render(path, title, bars, boundaries, levels, focus):
    ink, muted, grid = "#142f42", "#526c80", "#e2eaf0"
    colors = {"EMA9": "#3268d2", "EMA21": "#cf7b15", "VWAP": "#8353bb"}
    image = Image.new("RGB", (1440, 770), "#f6f9fb")
    draw = ImageDraw.Draw(image)
    indicators = five_minute_indicators(bars)

    def label(x, y, s, size=14, color=ink, bold=False):
        draw.text((x, y), s, font=font(size, bold), fill=color)

    label(32, 20, title, 22, ink, True)
    label(1000, 24, "5 MIN   /   ET    •    " + bars[-1][0].strftime("AS OF %H:%M"), 16, muted, True)
    label(32, 63, "GLOBEX CONTEXT", 13, muted, True)
    for i, (name, color) in enumerate(colors.items()):
        label(785+i*155, 61, f"{name}  {indicators[name][-1][1]:.2f}", 13, color, True)
    label(1255, 61, f"ATR14  {indicators['ATR14'][-1][1]:.2f} pts", 13, muted)

    def panel(start, top, bottom, detail):
        data = bars[start:]
        lo = min(b[2] for t, b in data)
        hi = max(b[1] for t, b in data)
        pad = max(0.5, (hi-lo)*0.05)
        lo, hi = lo-pad, hi+pad
        dx = 1240/len(data)
        width = max(1, int(dx*.31))
        vmax = max(1, max(b[4] for t, b in data))
        draw.rectangle((32, top, 1280, bottom), fill="white")

        def xy(i, p):
            return round(36+(i+0.5)*dx), round(bottom-(p-lo)/(hi-lo)*(bottom-top))

        for i in range(5):
            price = hi-(hi-lo)*i/4
            y = xy(0, price)[1]
            draw.line((32, y, 1280, y), fill=grid)
            label(1290, y-7, f"{price:.2f}", 12, muted)
        for i, (t, (o, h, l, c, v)) in enumerate(data):
            x, y = xy(i, c)
            if t.minute == 0 and (detail or t.hour % 2 == 0):
                draw.line((x, top, x, bottom), fill=grid)
                label(x-16, bottom+(67 if detail else 6), t.strftime("%H:%M"), 12, muted)
            if t in boundaries:
                draw.line((x, top, x, bottom), fill="#95abc0", width=2)
            color = "#00866d" if c >= o else "#cd4857"
            draw.line((x, xy(i, h)[1], x, xy(i, l)[1]), fill=color)
            y0, y1 = sorted([y, xy(i, o)[1]])
            draw.rectangle((x-width, y0, x+width, y1), fill=color)
            if detail:
                draw.rectangle((x-width, bottom+60-int(53*v/vmax), x+width, bottom+60), fill=color)
        for key, color in colors.items():
            points = [xy(i, p) for i, (_, p) in enumerate(indicators[key][start:])
                      if p is not None and lo <= p <= hi]
            if len(points) >= 2:
                draw.line(points, fill=color, width=2 if detail else 1)
        if detail:
            for key, price in levels.items():
                if lo < price < hi:
                    y = xy(0, price)[1]
                    for x in range(32, 1280, 12):
                        draw.line((x, y, x+6, y), fill="#617c95")
            label(1290, bottom+30, "Volume", 12, muted)

    panel(0, 88, 256, False)
    label(32, 299, "SESSION DETAIL", 13, muted, True)
    label(215, 299, "     ".join(f"{k} {v:.2f}" for k, v in levels.items()), 13, muted)
    panel(focus, 326, 649, True)
    image.convert("P", palette=Image.Palette.ADAPTIVE, colors=64).save(path, compress_level=3)
