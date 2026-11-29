"""Generate fake scanned job applications (PNG). About 1 in 4 has a problem a reviewer should catch:
a missing email, a phone number the OCR misread, or noise characters in the name."""
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

OUT = sys.argv[1] if len(sys.argv) > 1 else "samples"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 20
random.seed(440)

FIRST = ["Maria", "James", "Aisha", "Wei", "Carlos", "Priya", "Daniel", "Fatima", "Liam", "Sofia", "Omar", "Grace"]
LAST = ["Lopez", "Johnson", "Khan", "Chen", "Rivera", "Patel", "Smith", "Ali", "Brown", "Nguyen", "Davis", "Kim"]
JOBS = ["Warehouse Associate (J-1042)", "Delivery Driver (J-2210)", "Cashier (J-0318)", "Line Cook (J-0775)"]
STREETS = ["Main St", "Lake Ave", "Jefferson Rd", "East Ave", "Monroe Ave"]
CITIES = ["Rochester, NY 14623", "Henrietta, NY 14467", "Pittsford, NY 14534"]


def application(i):
    first, last = random.choice(FIRST), random.choice(LAST)
    f = {
        "Name": f"{first} {last}",
        "Email": f"{first.lower()}.{last.lower()}{i}@example.com",
        "Phone": f"585-{random.randint(200, 999)}-{random.randint(1000, 9999)}",
        "Mailing Address": f"{random.randint(10, 999)} {random.choice(STREETS)}, {random.choice(CITIES)}",
        "Position Applied For": random.choice(JOBS),
        "Preferred Location": random.choice(["Rochester", "Henrietta", "Pittsford"]),
        "Availability": random.choice(["Full time, start 12/15", "Part time, start 01/05"]),
        "Work Authorization": "Yes",
    }
    problem = None
    if i % 4 == 3:
        problem = random.choice(["missing email", "misread phone", "noisy name"])
        if problem == "missing email":
            f["Email"] = ""
        elif problem == "misread phone":
            f["Phone"] = "58S-2l9-OO41"
        else:
            f["Name"] = f"{first} |{last}~"
    return f, problem


def render(fields, path):
    img = Image.new("RGB", (1275, 1650), "white")  # 8.5 x 11 in at 150 dpi
    d = ImageDraw.Draw(img)
    title, body = ImageFont.load_default(size=40), ImageFont.load_default(size=28)
    d.text((80, 70), "EMPLOYMENT APPLICATION", fill="black", font=title)
    y = 180
    for k, v in fields.items():  # one "Label: value" line per field, the layout ReadForm expects
        d.text((80, y), f"{k}: {v}", fill="black", font=body)
        d.line((80, y + 38, 1195, y + 38), fill="lightgray")
        y += 75
    meta = PngImagePlugin.PngInfo()
    meta.add_text("ocr_text", "\n".join(f"{k}: {v}" for k, v in fields.items()))
    img.save(path, pnginfo=meta)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for i in range(N):
        fields, problem = application(i)
        render(fields, os.path.join(OUT, f"application_{i + 1:03d}.png"))
    print(f"wrote {N} sample applications to {OUT}/")
