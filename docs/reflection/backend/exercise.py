import numpy as np
from reflection import Filter
from test_filter import scene

def exercise():
    for velocity in [.25,.32,.5,.8,1.2,1.6]:
        e=Filter([0,1,0],1,'smart')
        retained=[]
        for i in range(25):
            x=-1.7+i*velocity*.2
            target=np.array([[x,y,z,11] for y in np.linspace(-.89,-.51,9) for z in np.linspace(-.14,.71,7)],'<f4')
            mirror=target.copy()
            mirror[:,1]=2-target[:,1]
            mirror[:,3]=12
            other=target.copy()
            other[:,0]=-x
            other[:,1]+=6
            other[:,3]=13
            base=scene()[:1900]
            base[:,3]=0
            frame=np.vstack([base,target,mirror,other])
            data,_,info=e.apply(frame.tobytes(),i*.2)
            labels=np.frombuffer(data,'<f4').reshape(-1,4)[:,3]
            assert (labels==11).sum()==63 and (labels==13).sum()==63
            if i>=2:retained.append(int((labels==12).sum()))
        print(velocity,'m/s',sum(retained),'residual mirror points of',63*23)
        if velocity<=.5:assert sum(retained)<.1*63*23
if __name__=='__main__':exercise()
