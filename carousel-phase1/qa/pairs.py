"""Create comparison boards from the original Edge PNGs only."""
from pathlib import Path
from PIL import Image

folder = Path(__file__).resolve().parents[1] / "previews"
for direction in "abc":
    board = Image.new("RGB",(1200,736),"#E4D8B8")
    for slide,x in [(1,16),(4,616)]:
        with Image.open(folder/f"{direction}{slide}.png") as img:
            assert img.size == (1080,1350)
            board.paste(img.convert("RGB").resize((568,710),Image.Resampling.LANCZOS),(x,13))
    board.save(folder/f"{direction}-pair.png")
