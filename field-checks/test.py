import tempfile
from pathlib import Path
from check import run, metrics
from example import write

with tempfile.TemporaryDirectory() as d:
    folder = Path(d)/'test'
    write(folder)
    rows = list(run(folder))
    assert len(rows) == 50
    assert rows[9][2] == 0 and rows[10][2] == 77 and rows[20][2] == 0
    assert rows[24][3] == 0 and rows[25][3] > 0
    assert rows[0][4] == 100 and rows[10][4] < 100
    assert rows[0][5] == 2.5
    assert rows[35][6] == 600 and rows[34][6] == 200
    assert rows[34][8] == 6.8 and rows[35][8] == 0
    manifest = folder/'frames.csv'
    content = manifest.read_text()
    for value in ('0.0','nan','-1'):
        manifest.write_text(content.replace('001.pcd,0.2','001.pcd,'+value))
        try:
            list(run(folder))
        except ValueError:
            continue
        raise AssertionError(value)
    manifest.write_text(content)
    (folder/'000.pcd').write_bytes(b'broken')
    try:
        list(run(folder))
    except ValueError:
        pass
    else:
        raise AssertionError('truncated PCD')
    print('PASS six metrics, timestamp errors and truncated PCD')
