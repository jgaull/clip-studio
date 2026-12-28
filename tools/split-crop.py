# split.py <timeline.otio> <recording> '<json {seg(1-based): [[t_end|null, x0, x1],...]}>' : several crop moves inside one shot; audio untouched
import sys,json,copy,subprocess,opentimelineio as otio
p,src,spec=sys.argv[1],sys.argv[2],json.loads(sys.argv[3]); RT=otio.opentime.RationalTime
tl=otio.adapters.read_from_file(p); V=[t for t in tl.tracks if t.name=="V1"][0]
for seg in sorted(map(int,spec),reverse=True):
    c=V[seg-1]; sr=c.source_range; n=round(sr.duration.value); s0=sr.start_time.value/sr.start_time.rate
    o=subprocess.run(["ffprobe","-v","error","-select_streams","v:0","-read_intervals",f"{s0-2}%{s0+n/29.9+2}","-show_entries","packet=pts_time","-of","csv=p=0",src],capture_output=True,text=True).stdout
    F=sorted(float(x.strip(",")) for x in o.split()); i0=min(range(len(F)),key=lambda i:abs(F[i]-s0)); assert abs(F[i0]-s0)<.002,(seg,F[i0],s0)
    f=0; new=[]; P=spec[str(seg)]
    for i,(t,a,b) in enumerate(P):
        e=n if t is None else next(j for j in range(n) if F[i0+j]>=t); k=e-f; assert k>0,(seg,i)
        d=copy.deepcopy(c); d.name=f"{c.name}-{i+1}"; d.source_range=otio.opentime.TimeRange(RT(F[i0+f]*30,30),RT(k,30))
        m=d.metadata["bike_curious"]; m["crop"]={"x":[[0.0,a],[k/30,b]]}
        if "pan_span" in m: m["pan_span"]=k/30
        new.append(d); f=e
    del V[seg-1]
    for i,d in enumerate(new): V.insert(seg-1+i,d)
otio.adapters.write_to_file(tl,p); print("ok",len(V),"shots")
