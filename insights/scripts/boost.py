"""ENGAGEMENT LINE: one soft line at the end of the CAPTION (never inside the image/video, so the brand look is untouched).
The brain tests which line gets more saves / shares / followers and keeps the winner."""
import re

ENGAGE = {
    "none": "",
    "save": "🔖 Save chesuko — repu malli kavali.",
    "share": "📤 Nee friend ki idi kachitanga kavali — share cheyyi.",
    "follow": "➕ Roju oka 'next version' kosam {handle} ni follow cheyyi.",
}


ENGAGE_TE = {   # reels: captions are in Telugu script
    "none": "",
    "save": "🔖 సేవ్ చేసుకోండి — రేపు మళ్ళీ కావాలి.",
    "share": "📤 మీ ఫ్రెండ్‌కి ఇది తప్పకుండా కావాలి — షేర్ చేయండి.",
    "follow": "➕ రోజుకో 'నెక్స్ట్ వెర్షన్' కోసం {handle} ని ఫాలో అవ్వండి.",
}


def add_line(caption, key, handle="", lang="en"):
    table = ENGAGE_TE if lang == "te" else ENGAGE
    line = table.get(key or "none", "").replace("{handle}", handle or "")
    if not line or line in (caption or ""):
        return caption
    lines = (caption or "").rstrip().split("\n")
    for i, l in enumerate(lines):          # put it before the hashtag block
        if re.match(r"\s*#\w", l):
            return "\n".join(lines[:i]).rstrip() + "\n\n" + line + "\n\n" + "\n".join(lines[i:])
    return caption.rstrip() + "\n\n" + line
