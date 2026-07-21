import os
from PIL import Image, ImageDraw

def generate_gradient_icon(size):
    # Create an image with transparent background
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    # Define gradient start and end colors
    c1 = (125, 211, 252)  # #7dd3fc
    c2 = (224, 169, 109)  # #e0a96d
    
    # Draw linear gradient inside a rounded rectangle
    # We will create a mask for the rounded rectangle first
    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    
    # Corner radius is 25% of size (like rx=8 on a 32x32 rect)
    radius = int(size * 0.25)
    mask_draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    
    # Fill the gradient color
    for y in range(size):
        for x in range(size):
            # Calculate distance factor along diagonal
            factor = (x + y) / (2.0 * size)
            r = int(c1[0] + (c2[0] - c1[0]) * factor)
            g = int(c1[1] + (c2[1] - c1[1]) * factor)
            b = int(c1[2] + (c2[2] - c1[2]) * factor)
            img.putpixel((x, y), (r, g, b, 255))
            
    # Apply the rounded rectangle mask
    img.putalpha(mask)
    
    # Draw the white checkmark
    draw_fg = ImageDraw.Draw(img)
    # The SVG points are: M9 16L14 21L23 10
    # In a 32x32 grid:
    p1 = (int(9 / 32 * size), int(16 / 32 * size))
    p2 = (int(14 / 32 * size), int(21 / 32 * size))
    p3 = (int(23 / 32 * size), int(10 / 32 * size))
    
    stroke_width = max(3, int(3 / 32 * size))
    
    # Draw line segments
    # Draw circles on joints and endpoints for round caps and joins
    draw_fg.line([p1, p2, p3], fill=(255, 255, 255, 255), width=stroke_width, joint="round")
    
    # Draw round endpoints to make it look smooth like SVG stroke-linecap="round"
    half = stroke_width // 2
    for p in [p1, p3]:
        draw_fg.ellipse([p[0] - half, p[1] - half, p[0] + half, p[1] + half], fill=(255, 255, 255, 255))
        
    return img

def main():
    icons_dir = "frontend/icons"
    os.makedirs(icons_dir, exist_ok=True)
    
    for size in [192, 512]:
        img = generate_gradient_icon(size)
        path = os.path.join(icons_dir, f"icon-{size}.png")
        img.save(path, "PNG")
        print(f"Generated {path}")

if __name__ == "__main__":
    main()
