"""Collect stationary live frames without blocking the sensor callback."""
from threading import Thread
from concurrent.futures import Future
import numpy as np
from .auto_plane import recommend
from .reflection import Filter


class Survey:
    def __init__(self, accepted=None, mode='raw'):
        self.accepted=accepted
        self.mode=mode if accepted else 'raw'
        self.engine=Filter(**accepted,mode=self.mode) if accepted else None
        self.scan()

    def scan(self):
        if getattr(self,'job',None) and not self.job.done():
            raise ValueError('Scan in progress.')
        self.frames=[]
        self.previous=None
        self.job=None
        self.proposal=None
        self.phase='Scanning'
        self.tries=0

    def reset(self):
        if self.engine:
            self.engine.mode=self.mode
            self.engine.reset()

    def choose(self, proposal):
        self.accepted=proposal
        self.engine=Filter(**proposal,mode=self.mode)

    def observe(self,data,t,enabled):
        if not enabled:
            self.frames=[]
            self.proposal=None
            self.phase='Check source or mount'
            return
        if self.phase=='Check source or mount' and (not self.job or self.job.done()):
            self.scan()
        if self.job and self.job.done():
            result=self.job.result()
            self.job=None
            if self.phase=='Checking':
                self.proposal=result
                self.phase='Suggested' if result else ('Scanning' if self.tries<3 else 'No reliable plane')
        if self.phase!='Scanning':
            return
        if self.previous is not None and not 0<t-self.previous<.55:
            self.frames.clear()
        self.previous=t
        if not 700*16<=len(data)<=60000*16:
            self.frames.clear()
            return
        self.frames.append(np.frombuffer(data,'<f4').reshape(-1,4).copy())
        if len(self.frames)<15:
            return
        self.phase='Checking'
        self.tries+=1
        frames,self.frames=self.frames,[]
        future=self.job=Future()
        def work():
            try:
                future.set_result(recommend(frames))
            except Exception:
                future.set_result(None)
        Thread(target=work,daemon=True).start()

    def apply(self,data,stamp,offsets,enabled):
        self.observe(data,stamp,enabled)
        if self.engine:
            out,t,info=self.engine.apply(data,stamp,offsets,enabled)
        else:
            out,t,info=data,offsets,dict(mode='raw',active='raw',raw=len(data)//16,removed=0,high=0)
        info.update(plane=self.accepted,proposal=self.proposal,phase=self.phase,progress=len(self.frames))
        return out,t,info
