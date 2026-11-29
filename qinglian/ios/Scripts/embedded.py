#!/usr/bin/env python3
"""Use private bootstrap assets locally; never stage generated embedded.json."""
import json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
p=Path(sys.argv[1]);config=json.loads((p/'profile.json').read_text())
if 'caAsset' in config:config['caPem']=(p/config.pop('caAsset')).read_text()
assert set(config)<=set(['url','clientToken','caPem','cdnUrl'])
(root/'Resources/embedded.json').write_text(json.dumps({'schema':1,'kind':'qinglian-server','name':'轻连内置面板','profile':config}))
print('Embedded app bootstrap prepared; no administrator/signing credentials included')
