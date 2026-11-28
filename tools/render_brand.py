"""Regenerate the PNG brand assets used by the Tk UI (needs Pillow; dev-only).

    python tools/render_brand.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets' / 'beatly'
FONTS = ROOT / 'assets' / 'fonts'

NOCHE, AZUL, VIOLETA, LILA, WHITE = '#15123A', '#5B4CF0', '#8B7CFF', '#B3A9FF', '#FFFFFF'
SS = 4  # supersampling factor

# Bars of the icon on a 256 grid: (x, y, height); width 22, fully rounded.
BARS = [(41, 96, 64), (79, 68, 120), (117, 43, 170), (155, 68, 120), (193, 96, 64)]


def icon(size, background, bars, center):
    scale = size * SS / 256
    image = Image.new('RGBA', (size * SS, size * SS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, size * SS - 1, size * SS - 1), radius=60 * scale, fill=background)
    for index, (x, y, h) in enumerate(BARS):
        box = (x * scale, y * scale, (x + 22) * scale, (y + h) * scale)
        draw.rounded_rectangle(box, radius=11 * scale, fill=center if index == 2 else bars)
    return image.resize((size, size), Image.LANCZOS)


def wordmark(height, beat_color, ly_color, icon_image=None, gap=14):
    """Icon + 'beat' (bold) + 'ly' (light), like the brand sheet."""
    font_size = int(height * 0.92 * SS)
    bold = ImageFont.truetype(str(FONTS / 'SpaceGrotesk-Bold.ttf'), font_size)
    light = ImageFont.truetype(str(FONTS / 'SpaceGrotesk-Light.ttf'), font_size)
    beat_w = bold.getlength('beat')
    ly_w = light.getlength('ly')
    ascent, descent = bold.getmetrics()
    icon_w = (icon_image.width * SS + gap * SS) if icon_image else 0
    width = int(icon_w + beat_w + ly_w + 4 * SS)
    canvas_h = max(ascent + descent, icon_image.height * SS if icon_image else 0)
    image = Image.new('RGBA', (width, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    if icon_image:
        big = icon_image.resize((icon_image.width * SS, icon_image.height * SS), Image.LANCZOS)
        image.alpha_composite(big, (0, (canvas_h - big.height) // 2))
    # Baseline so the x-height sits centred on the icon.
    text_y = (canvas_h - ascent) // 2 + int(font_size * 0.06)
    draw.text((icon_w, text_y), 'beat', font=bold, fill=beat_color)
    draw.text((icon_w + beat_w, text_y), 'ly', font=light, fill=ly_color)
    return image.resize((width // SS, canvas_h // SS), Image.LANCZOS)


def rounded(width, height, radius, fill, border=None, border_width=0):
    """Antialiased rounded rectangle on a transparent canvas."""
    image = Image.new('RGBA', (width * SS, height * SS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    box = (0, 0, width * SS - 1, height * SS - 1)
    if border and border_width:
        draw.rounded_rectangle(box, radius=radius * SS, fill=border)
        inset = border_width * SS
        box = (inset, inset, width * SS - 1 - inset, height * SS - 1 - inset)
        draw.rounded_rectangle(box, radius=max(1, (radius - border_width) * SS), fill=fill)
    else:
        draw.rounded_rectangle(box, radius=radius * SS, fill=fill)
    return image.resize((width, height), Image.LANCZOS)


def checkbox(fill, border, checked, mark='#FFFFFF'):
    """20x20 rounded box plus 8px transparent gap on the right (space before the label)."""
    image = Image.new('RGBA', (28 * SS, 20 * SS), (0, 0, 0, 0))
    box = rounded(20 * 1, 20, 6, fill, border, 0 if checked else 1).resize((20 * SS, 20 * SS), Image.LANCZOS)
    image.alpha_composite(box, (0, 0))
    if checked:
        draw = ImageDraw.Draw(image)
        draw.line([(5 * SS, 10.5 * SS), (8.5 * SS, 14 * SS), (15 * SS, 6.5 * SS)], fill=mark, width=int(2.2 * SS),
                  joint='curve')
    return image.resize((28, 20), Image.LANCZOS)


# UI tones (must match descargador/gui.py)
UI = dict(PANEL=NOCHE, RAISED='#221D5A', RAISED_HOVER='#2E2780', PRESSED='#2A2468', FIELD='#0C0A24',
          BORDER='#2A2468', DISABLED='#1A1645', PRIMARY_PRESSED='#4A3CD6')


def render_ui():
    out = ASSETS / 'ui'
    out.mkdir(exist_ok=True)
    u = UI
    for name, color in [('btn', u['RAISED']), ('btn_hover', u['RAISED_HOVER']), ('btn_pressed', u['PRESSED']),
                        ('btn_disabled', u['DISABLED']), ('primary', AZUL), ('primary_hover', VIOLETA),
                        ('primary_pressed', u['PRIMARY_PRESSED']), ('primary_disabled', u['DISABLED'])]:
        rounded(40, 40, 11, color).save(out / f'{name}.png')
    rounded(40, 40, 11, u['FIELD'], u['BORDER'], 1).save(out / 'field.png')
    rounded(40, 40, 11, u['FIELD'], VIOLETA, 2).save(out / 'field_focus.png')
    rounded(40, 40, 11, u['DISABLED'], u['DISABLED'], 1).save(out / 'field_disabled.png')
    rounded(48, 48, 23, u['FIELD'], u['BORDER'], 1).save(out / 'pill.png')
    rounded(48, 48, 23, u['FIELD'], VIOLETA, 2).save(out / 'pill_focus.png')
    rounded(48, 48, 23, u['DISABLED'], u['DISABLED'], 1).save(out / 'pill_disabled.png')
    rounded(56, 56, 20, u['PANEL'], u['BORDER'], 1).save(out / 'card.png')
    rounded(40, 40, 13, u['RAISED']).save(out / 'badge.png')
    rounded(8, 40, 4, u['RAISED_HOVER']).save(out / 'thumb.png')
    rounded(8, 40, 4, VIOLETA).save(out / 'thumb_hover.png')
    rounded(24, 8, 4, u['RAISED']).save(out / 'track.png')
    rounded(24, 8, 4, VIOLETA).save(out / 'bar.png')
    checkbox(u['FIELD'], u['BORDER'], False).save(out / 'check_off.png')
    checkbox(u['RAISED'], u['RAISED_HOVER'], False).save(out / 'check_hover.png')
    checkbox(AZUL, AZUL, True).save(out / 'check_on.png')
    checkbox(u['DISABLED'], u['DISABLED'], False).save(out / 'check_off_disabled.png')
    checkbox(u['DISABLED'], u['DISABLED'], True, '#5D5794').save(out / 'check_on_disabled.png')


def main():
    render_ui()
    icon(256, NOCHE, VIOLETA, LILA).save(ASSETS / 'beatly.png')
    dark_icon = icon(44, AZUL, WHITE, WHITE)
    wordmark(40, WHITE, LILA, dark_icon).save(ASSETS / 'beatly_header.png')
    icon(48, AZUL, WHITE, WHITE).save(ASSETS / 'beatly_icon_dark.png')
    sizes = [16, 24, 32, 48, 64, 128, 256]
    icon(256, NOCHE, VIOLETA, LILA).save(ASSETS / 'Beatly.ico', sizes=[(s, s) for s in sizes])
    print('Assets regenerated in', ASSETS)


if __name__ == '__main__':
    main()
