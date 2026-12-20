# Crane-to-ground overlap error on run 8's cloud (server_b787_run9.md). Run on the VM in a sidecar of the app image.
import numpy as np, time, json
from scipy.spatial import cKDTree
t0=time.time()
f="/jobs/1a8493a12d304b4f98e5906ed45f7649/out/cloud.ply"
with open(f,"rb") as fh:
    h=b""
    while not h.endswith(b"end_header\n"): h+=fh.read(1)
dt=np.dtype([("x","<f4"),("y","<f4"),("z","<f4"),("s","<u2")])
a=np.memmap(f,dtype=dt,mode="r",offset=len(h))
s=np.asarray(a["s"]); crane=(s>=1)&(s<=4); ground=(s>=5)&(s<=10)
G=np.stack([a["x"][ground],a["y"][ground],a["z"][ground]],1).astype(np.float64)
V=0.02
key=lambda P: np.floor(P/V).astype(np.int64)
gk=key(G); off=np.array([[i,j,k] for i in (-1,0,1) for j in (-1,0,1) for k in (-1,0,1)])
gset=np.unique((gk[:,None,:]+off[None]).reshape(-1,3),axis=0)
def enc(k): return (k[:,0]+(1<<20))*(1<<42)+(k[:,1]+(1<<20))*(1<<21)+(k[:,2]+(1<<20))
gcode=np.unique(enc(gset))
ci=np.flatnonzero(crane); sel=[]
for s0 in range(0,len(ci),5_000_000):
    j=ci[s0:s0+5_000_000]; P=np.stack([a["x"][j],a["y"][j],a["z"][j]],1)
    sel.append(j[np.isin(enc(key(P.astype(np.float64))),gcode)])
sel=np.concatenate(sel); C=np.stack([a["x"][sel],a["y"][sel],a["z"][sel]],1).astype(np.float64)
tree=cKDTree(C); K=12; R=0.010
d,idx=tree.query(G,k=K,distance_upper_bound=R)
ok=np.isfinite(d).sum(1)>=6
res=[]
for i in np.flatnonzero(ok):
    jj=idx[i][np.isfinite(d[i])]; P=C[jj]; m=P.mean(0); n=np.linalg.svd(P-m,full_matrices=False)[2][2]
    res.append(abs(float((G[i]-m)@n)))
res=np.array(res)*1000
print(json.dumps({"direction":"every ground point -> local plane of crane points","n_ground":int(len(G)),"n_crane_near_ground":int(len(C)),
 "radius_mm":10,"k":12,"min_neighbors":6,"n_overlap":int(len(res)),"overlap_frac_of_ground":float(len(res)/len(G)),
 "point_to_plane_mm":{"mean":float(res.mean()),"median":float(np.median(res)),"rms":float(np.sqrt((res**2).mean())),"p95":float(np.percentile(res,95)),"max":float(res.max())},
 "time_s":round(time.time()-t0,1)},indent=1))
