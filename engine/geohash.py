"""
Geohash encoding (own implementation, no extra package) for blocking in module (g).

Standard base-32 geohash: bits alternate longitude, latitude, starting with longitude.
Precision 7 = 35 bits = 18 longitude bits + 17 latitude bits, so a cell is
360 / 2^18 = 0.001373 degrees of longitude by 180 / 2^17 = 0.001373 degrees of latitude,
about 152 m x 153 m near Colombo (latitude 6.9).
"""
BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"


def encode(lat, lon, precision=7):
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("coordinate out of range")
    latLo, latHi, lonLo, lonHi = -90.0, 90.0, -180.0, 180.0
    out, bits, ch, even = [], 0, 0, True
    while len(out) < precision:
        if even:
            mid = (lonLo + lonHi) / 2
            if lon >= mid:
                ch, lonLo = ch * 2 + 1, mid
            else:
                ch, lonHi = ch * 2, mid
        else:
            mid = (latLo + latHi) / 2
            if lat >= mid:
                ch, latLo = ch * 2 + 1, mid
            else:
                ch, latHi = ch * 2, mid
        even = not even
        bits += 1
        if bits == 5:
            out.append(BASE32[ch])
            bits, ch = 0, 0
    return "".join(out)


def bbox(code):
    """(latMin, latMax, lonMin, lonMax) of a geohash cell."""
    latLo, latHi, lonLo, lonHi = -90.0, 90.0, -180.0, 180.0
    even = True
    for c in code:
        v = BASE32.index(c)
        for shift in range(4, -1, -1):
            bit = (v >> shift) & 1
            if even:
                mid = (lonLo + lonHi) / 2
                lonLo, lonHi = (mid, lonHi) if bit else (lonLo, mid)
            else:
                mid = (latLo + latHi) / 2
                latLo, latHi = (mid, latHi) if bit else (latLo, mid)
            even = not even
    return latLo, latHi, lonLo, lonHi


def neighbours(code):
    """The cell itself and its 8 neighbours (9 codes). Not meant for the poles or the 180th meridian."""
    latLo, latHi, lonLo, lonHi = bbox(code)
    dLat, dLon = latHi - latLo, lonHi - lonLo
    cLat, cLon = (latLo + latHi) / 2, (lonLo + lonHi) / 2
    return {encode(cLat + i * dLat, cLon + j * dLon, len(code)) for i in (-1, 0, 1) for j in (-1, 0, 1)}
