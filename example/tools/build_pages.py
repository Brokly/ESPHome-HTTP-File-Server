from pathlib import Path
import argparse, subprocess, sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from localization import generate
parser=argparse.ArgumentParser();parser.add_argument('--offline',action='store_true');args=parser.parse_args()
if args.offline:
    js=(root/'web'/'httpfs.js').read_text(encoding='utf-8')
    compact=subprocess.check_output(['node',str(root/'tools'/'offline.cjs')],input=js,text=True,encoding='utf-8')
    (root/'web'/'httpfs.min.js').write_text(compact,encoding='utf-8')
print('\n'.join(generate()))
