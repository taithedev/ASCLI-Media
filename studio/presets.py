from itertools import product
RAMPS = [" .:-=+*#%@"," .oO@"," .:;ox%#@"," .░▒▓█"," .+*X#"," .01"," .·•●"," .▁▂▃▄▅▆▇█"]
PALETTES = ["original","mono","amber","ice","green","violet","rose","invert"]
DENSITIES = [1200, 3000, 6000, 12000, 25000, 50000, 150000, None]
STYLES = ["dots", "glyphs", "pixels"]

def preset(index):
    a, b, c = list(product(range(8), repeat=3))[index % 512]
    return dict(name=f"{PALETTES[b]} / ramp {a+1} / {DENSITIES[c] or 'auto'}", ramp=RAMPS[a], palette=PALETTES[b], budget=DENSITIES[c], style="glyphs" if a else "dots")

def self_test():
    assert len({preset(i)["name"] for i in range(512)}) == 512
    assert preset(511)["budget"] is None
    assert preset(512) == preset(0)
    from studio.state import Settings, stamp, clamp
    assert stamp(3661) == "1:01:01"
    assert clamp(-1, 0, 1) == 0
    assert Settings().volume == .8
    print("Studio preset and state tests passed")
