"""Suggest a single reflection boundary. Never changes the input file."""
import argparse
import json
import numpy as np
from auto_plane import recommend

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('recording',nargs='?',help='Ordered NPZ with 15 XYZ or XYZI arrays in metres')
    args=cli.parse_args()
    if not args.recording:
        from test_auto import sample
        frames=sample(angle=35,h=.8)
    else:
        with np.load(args.recording,allow_pickle=False) as source:
            if len(source.files)<15:
                cli.error('Provide 15 consecutive frames in acquisition order.')
            frames=[source[k] for k in source.files[:15]]
    r=recommend(frames)
    print(json.dumps(dict(source='file' if args.recording else 'synthetic',
                          status='review' if r else 'keep_raw',candidate=r),indent=2))

if __name__=='__main__':main()
