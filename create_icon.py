"""
create_icon.py - Generates multi-resolution Windows .ico icon file.
"""

from PIL import Image, ImageDraw

def generate_app_icon(output_path="app_icon.ico"):
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    images = []

    for size in sizes:
        w, h = size
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Base chip styling scaled
        margin = max(2, int(w * 0.12))
        radius = max(2, int(w * 0.12))
        border_w = max(1, int(w * 0.04))

        # Colors
        chip_bg = (24, 28, 38, 255)
        border_color = (0, 168, 255, 255)       # Electric cyan / blue
        accent_color = (0, 230, 118, 255)       # Vibrant green
        pin_color = (180, 195, 215, 255)

        # Draw rounded chip base
        draw.rounded_rectangle(
            [margin, margin, w - margin, h - margin],
            radius=radius,
            fill=chip_bg,
            outline=border_color,
            width=border_w
        )

        # Pins on sides
        pin_count = 4
        pin_h = max(1, int(h * 0.04))
        for i in range(pin_count):
            y = int(margin + (i + 1) * (h - 2 * margin) / (pin_count + 1))
            draw.line([1, y, margin, y], fill=pin_color, width=pin_h)
            draw.line([w - margin, y, w - 2, y], fill=pin_color, width=pin_h)

        # RAM memory cells inside
        inner_m = margin + max(2, int(w * 0.1))
        inner_w = (w - 2 * inner_m)
        inner_h = (h - 2 * inner_m)

        if inner_w > 4 and inner_h > 4:
            # Memory gauge bar
            bar_w = int(inner_w * 0.75)
            draw.rounded_rectangle(
                [inner_m, inner_m, inner_m + bar_w, inner_m + inner_h],
                radius=max(1, radius // 2),
                fill=accent_color
            )

        images.append(img)

    # Save multi-size Windows icon
    images[0].save(
        output_path,
        format="ICO",
        sizes=[(s[0], s[1]) for s in sizes]
    )
    print(f"Generated {output_path} with resolutions: {[s[0] for s in sizes]}")

if __name__ == "__main__":
    generate_app_icon()
