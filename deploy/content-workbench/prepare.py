#!/usr/bin/env python3
"""Read an XLSX's cells into a private browser-editing baseline; never execute formulas."""
import argparse, json, re, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
M='{'+NS['m']+'}'
REQUIRED={'Items','Monsters','Spells','Room Placements','Drop Rules','New Items','New Monsters','New Spells','Spell Locations','Spell Sources'}
NUMERIC={'Native ID','Spell ID','Monster ID','Room ID','Gold value','Weight','Armor bonus','Adjustment','Dice count','Dice sides','Dice bonus','Max uses','Current uses','Magic power','Special code','Quest number','Level','HP','MP','AC','THAC0','XP','Gold','Pack max','Strength','Dexterity','Constitution','Intelligence','Piety','Class code','Race code','Alignment','Carry slot 1 raw','MP cost','Duration sec','Drop chance'}
PROTECTED={'Catalog key','Native ID','Spell ID','Origin','Source URL','Damage min','Damage max','Damage avg'}
READONLY={'Room Placements','Drop Rules','Spell Sources','Start Here','Field Guide'}

def col(ref):
    n=0
    for c in re.match(r'[A-Z]+',ref).group(): n=n*26+ord(c)-64
    return n-1

def extract(path):
    with zipfile.ZipFile(path) as z:
        if len(z.infolist())>1000 or sum(x.file_size for x in z.infolist())>120_000_000:
            raise ValueError('Workbook exceeds decompression limit')
        if any('vbaProject' in n or 'externalLinks/' in n for n in z.namelist()):
            raise ValueError('Macros/external links are not accepted')
        strings=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',NS):
                strings.append(''.join(t.text or '' for t in si.iter(M+'t')))
        rels={e.attrib['Id']:e.attrib['Target'] for e in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
        sheets={}
        for s in ET.fromstring(z.read('xl/workbook.xml')).findall('m:sheets/m:sheet',NS):
            name=s.attrib['name']; target=rels[s.attrib['{'+NS['r']+'}id']]
            target=target.lstrip('/') if target.startswith('/') else 'xl/'+target
            root=ET.fromstring(z.read(target))
            raw={}; formulas=set()
            for row in root.findall('m:sheetData/m:row',NS):
                rid=int(row.attrib['r']); values={}
                for c in row.findall('m:c',NS):
                    j=col(c.attrib['r']); v=c.findtext('m:v',None,NS); typ=c.attrib.get('t')
                    if c.find('m:f',NS) is not None: formulas.add(j)
                    if typ=='s' and v is not None: v=strings[int(v)]
                    elif typ=='inlineStr': v=''.join(t.text or '' for t in c.iter(M+'t'))
                    elif typ not in ('str','e','b') and v is not None:
                        try: v=int(v)
                        except ValueError:
                            try: v=float(v)
                            except ValueError: pass
                    values[j]=v
                raw[rid]=values
            hdr=raw.get(4,{})
            if not hdr: continue
            width=max(hdr)+1
            headers=[str(hdr.get(j) or f'Column {j+1}') for j in range(width)]
            # Raw source facts stay intact. New draft tabs permit proposed IDs/keys.
            editable=[]
            for j,h in enumerate(headers):
                allowed=name not in READONLY and j not in formulas and h not in PROTECTED
                if name.startswith('New '): allowed=j not in formulas and h not in {'Origin','Source URL'}
                if name=='Spell Locations': allowed=h in {'Review status','Proposed location / NPC','Edit notes'}
                editable.append(allowed)
            rows=[]
            for rid,values in sorted(raw.items()):
                if rid>4 and (any(v not in (None,'') for v in values.values()) or name.startswith('New ')):
                    rows.append({'id':rid,'cells':[values.get(j) for j in range(width)]})
            sheets[name]={'headers':headers,'editable':editable,'numeric':[h in NUMERIC for h in headers],'rows':rows}
        if not REQUIRED<=set(sheets): raise ValueError('Missing required sheets: '+str(sorted(REQUIRED-set(sheets))))
        return {'schema':1,'sheets':sheets}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('xlsx',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    a.output.write_text(json.dumps(extract(a.xlsx),ensure_ascii=False,separators=(',',':')),encoding='utf8')
