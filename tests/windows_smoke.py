"""Check the running Windows application through its public HTTP routes."""
from io import BytesIO
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen

from PIL import Image

url = os.environ["PIXELDIAL_SMOKE_URL"]
with urlopen(url, timeout=15) as response:
    html = response.read().decode()
assert "PixelDial" in html and '<option value="ai">' in html
token = re.search(r'<meta name="local-token" content="([^"]+)">', html)[1]
sample = Path("sample.png").read_bytes()
request = Request(url + "/process?mode=bicubic&scale=2&format=png", data=sample,
                  headers={"X-PixelDial": token})
with urlopen(request, timeout=30) as response:
    with Image.open(BytesIO(response.read())) as image:
        image.load()
        assert image.size == (64, 64)
with urlopen(url + "/static/example.json", timeout=15) as response:
    assert len(json.load(response)) == 4
print("Windows launcher, engine setup, HTTP editor, PNG export and benchmark assets passed.")
