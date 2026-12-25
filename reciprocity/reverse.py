from pathlib import Path
from datetime import datetime

import mph
import numpy as np
from jpype import JArray, JDouble, JString

root = Path(__file__).resolve().parent
out = root / 'results'
base = root / 'models/PANDA_reverse.mph'

def log(*a):
 print(datetime.now().isoformat(timespec='seconds'),*a,flush=True)
def extract(j):
 ip=j.result().numerical().create('revextract','Interp')
 ip.set('data','dset1')
 ip.set('expr',JArray(JString)(['ewfd.Ey','ewfd.Ez','ewfd.Hy','ewfd.Hz']))
 x=np.linspace(3,20,171)
 y=np.arange(.1,12,.2)
 z=np.arange(-11.9,12,.2)
 yy,zz=np.meshgrid(y,z,indexing='ij')
 r=np.empty((4,len(x),len(y),len(z)),complex)
 hit=j.param().evaluate('first_hit_x')*1e6
 for i in range(0,len(x),5):
  xx=x[i:i+5]
  pts=np.array([np.repeat(hit-xx,yy.size),np.tile(yy.ravel(),len(xx)),np.tile(zz.ravel(),len(xx))])
  ip.setInterpolationCoordinates(JArray(JDouble,2)(pts*.001))
  f=np.array(ip.getData())[:,0,:]+1j*np.array(ip.getImagData())[:,0,:]
  r[:,i:i+len(xx)]=f.reshape(4,len(xx),len(y),len(z))
  if i%25==0:log('distance',xx[0],'flux',((r[0,i]*r[3,i].conj()-r[1,i]*r[2,i].conj()).real.sum()*.04e-12))
 log('finite',np.isfinite(r).mean())
 np.savez(out/'rev.npz',r=r,x=x,y=y,z=z)

if __name__ == '__main__':
    if not base.is_file():
        raise FileNotFoundError(base)
    out.mkdir(exist_ok=True)
    client = mph.start(version='6.4', cores=8)
    model = client.load(base)
    try:
        client.java.showProgress(str(out / 'reverse_progress.log'))
        log('solve std1')
        model.java.study('std1').run()
        extract(model.java)
        log('done', out / 'rev.npz')
    finally:
        client.remove(model)
