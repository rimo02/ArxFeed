import urllib.request as u, time, pathlib

ids = "1706.03762 1512.03385 2106.09685 2305.14314 2006.11239 2010.11929 1810.04805 1406.2661 2205.14135 2312.00752 2304.02643 2005.11401 1312.6114 1506.02640 1412.6980 2103.00020 2112.10752 2210.03629 2405.04517 2203.02155 2303.08774 2307.09288 2104.09864 2210.02441 1801.00862 2303.04137 2201.11903 1707.06347 1505.04597 1602.03837 2207.12598 1905.11946 1703.10593 2302.13971 2308.12950 2401.04088".split()
out = pathlib.Path("raw")
out.mkdir(exist_ok=True)
for i in ids:
    if (out / i).exists():
        continue
    try:
        b = u.urlopen("https://arxiv.org/abs/" + i, timeout=15).read()
        print(i, len(b), flush=True)
        (out / i).write_bytes(b)
    except Exception as e:
        print(e, flush=True)
    time.sleep(3.2)
