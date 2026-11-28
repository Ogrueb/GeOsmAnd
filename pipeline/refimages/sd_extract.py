# strike-dip squares from the inspector OSM -> JSON records
import re,sys,json
nodes={};cur=None;nds=[];out=[]
tagre=re.compile(r"<tag k='([^']*)' v='(.*)' ?/>")
for line in open(sys.argv[1],encoding='utf-8',errors='replace'):
    s=line.strip()
    if s.startswith('<node'):
        m=re.search(r"id = '(-?\d+)'.*lat='([^']*)' lon='([^']*)'",s); nodes[m.group(1)]=(float(m.group(2)),float(m.group(3)));continue
    if s.startswith('<way'): cur={};nds=[];continue
    if s.startswith('<nd'): nds.append(re.search(r"ref\s*=\s*'(-?\d+)'",s).group(1));continue
    if s.startswith('<tag') and cur is not None:
        m=tagre.match(s)
        if m: cur[m.group(1)]=m.group(2)
        continue
    if s.startswith('</way'):
        if cur.get('geology')=='orientation':
            pts=[nodes[n] for n in nds if n in nodes]
            d=cur.get('description','').replace('?','°')
            strikes=[int(x) for x in (cur.get('geology:strike') or '').split(';') if x.strip().lstrip('-').isdigit()]
            kinds=(cur.get('geology:orientation') or '').split(';')
            dips=[int(x) for x in re.findall(r"dip (\d+)",d)]; dds=[int(x) for x in re.findall(r"toward (\d+)",d)]
            src=d.split('; from ',1)[1] if '; from ' in d else ''
            quad=re.search(r"from (.+?) quad",d)
            unit=re.search(r"; in (.+?); from",d)
            n=max(len(strikes),1)
            for i in range(n):
                out.append(dict(lat=sum(p[0] for p in pts)/len(pts),lon=sum(p[1] for p in pts)/len(pts),
                    kind=kinds[min(i,len(kinds)-1)],strike=strikes[i] if i<len(strikes) else None,
                    dip=dips[i] if i<len(dips) else None, dipdir=dds[i] if i<len(dds) else None,
                    quad=quad.group(1) if quad else None, unit=unit.group(1) if unit else None, source=src))
        cur=None
json.dump(out,open(sys.argv[2],'w'))
print(len(out))
